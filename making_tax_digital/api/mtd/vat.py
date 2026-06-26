from typing import Any, Dict
import frappe
from frappe import _

from making_tax_digital.api.mtd.hmrc_contracts import HMRCObligationResponse, VATReturnSubmissionReceipt

TAXPAYER_DECLARATION_HEADER = "Declaration for Business"
TAXPAYER_DECLARATION_BODY = '''When you submit this VAT information you are making a legal declaration that the 
information is true and complete. A false declaration can result in prosecution.'''

AGENT_DECLARATION_HEADER = "Declaration for Agent"
AGENT_DECLARATION_BODY = '''I confirm that my client has received a copy of the information contained in this 
return and approved the information as being correct and complete to the best of 
their knowledge and belief.'''


# Whitelisted wrappers
@frappe.whitelist()
def lookup_number(company_name: str, target_vat_number: str | None = None, requester_vat_numer: str | None = None):
    return HMRCVATClient(company_name).lookup(target_vat_number, requester_vat_numer)

# from_date and to_date should be in the format of yyyy-MM-DD
@frappe.whitelist()
def fetch_obligations(company_name: str, from_date: str | None = None, to_date: str | None = None, status: str | None = None) -> HMRCObligationResponse:
    return HMRCVATClient(company_name).fetch_obligations(from_date, to_date, status)

@frappe.whitelist()
def submit_return(company_name: str, return_data: Dict[str, Any]):
    return HMRCVATClient(company_name).submit_tax_return(return_data)

@frappe.whitelist()
def get_fraud_prevention_header_feedback(company_name: str):
    return HMRCVATClient(company_name).get_fraud_prevention_header_feedback()

@frappe.whitelist()
def get_hmrc_connection_status(company: str | None = None):
    return HMRCVATClient.get_connection_status(company)

@frappe.whitelist()
def start_hmrc_oauth(company: str | None = None):
    return HMRCVATClient(company).start_oauth()

@frappe.whitelist()
def get_declaration_text(company: str) -> dict:
    return {
        "business": {
            "header": TAXPAYER_DECLARATION_HEADER,
            "body": TAXPAYER_DECLARATION_BODY,
        },
        "agent": {
            "header": AGENT_DECLARATION_HEADER,
            "body": AGENT_DECLARATION_BODY,
        },
    }

#TODO: date arguments are taken as string ideally they should be taken as date objects but
# need to think this, also need to see how frappe is passing dates from client to server
class HMRCVATClient:
    def __init__(self, company_name):
        company = self.get_company(company_name)

        if not company.tax_id:
            frappe.throw(f"Company {company_name} does not have a valid tax ID (VRN). Please set it in the Company document.")

        self.company_name = company_name
        self.vrn = company.tax_id

    def get_company(self, company_name):
        if not company_name:
            frappe.throw(_("Company name is required."))
        company = frappe.get_doc("Company", company_name)
        if not company:
            frappe.throw(_("Company not found: {0}").format(company_name))
        return company

    def lookup(self, target_vat_number=None, requester_vat_numer=None):
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            check_hmrc_vrn,
        )

        target_vrn = target_vat_number or self.vrn
        kwargs = {"requester_vrn": requester_vat_numer} if requester_vat_numer else {}

        return check_hmrc_vrn(self.company_name, target_vrn, **kwargs)

    def fetch_obligations(self, from_date=None, to_date=None, status=None) -> HMRCObligationResponse:
        if status:
            status = status.upper()
            if status not in ("O", "F"):
                raise ValueError("Invalid status value. Allowed values are 'O' (Open) or 'F' (Fulfilled).")

        if (not status or status != "O") and (not from_date or not to_date):
            raise ValueError("Both from_date and to_date are required unless status is 'O'.")

        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            fetch_hmrc_obligations,
        )

        return fetch_hmrc_obligations(
            self.company_name,
            from_date,
            to_date,
            status=status,
        )

    # TODO: HMRC needs that money values should have at most 2 decimal points. So how can we ensure that?
    # TODO: Handle case for 2 zeroed decimal places too for keys like totalValueSalesExVAT, totalValuePurchasesExVAT
    def submit_tax_return(self, return_data) -> VATReturnSubmissionReceipt:
        required_keys = {
            "periodKey": str,
            "vatDueSales": (int, float),
            "vatDueAcquisitions": (int, float),
            "totalVatDue": (int, float),
            "vatReclaimedCurrPeriod": (int, float),
            "netVatDue": (int, float),
            "totalValueSalesExVAT": (int, float),
            "totalValuePurchasesExVAT": (int, float),
            "totalValueGoodsSuppliedExVAT": (int, float),
            "totalAcquisitionsExVAT": (int, float),
            "finalised": bool
        }

        missing_keys = [k for k in required_keys if k not in return_data]
        if missing_keys:
            raise ValueError(f"Missing required keys: {', '.join(missing_keys)}")

        # Check for invalid types
        for key, expected_type in required_keys.items():
            value = return_data[key]
            if not isinstance(value, expected_type):
                raise TypeError(f"Invalid type for '{key}': expected {expected_type}, got {type(value)}")

        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            submit_hmrc_vat_return,
        )

        response = submit_hmrc_vat_return(self.company_name, return_data)
        return self.parse_submit_vat_return_receipt(response)

    def parse_submit_vat_return_receipt(self, connector_response: Dict[str, Any]) -> VATReturnSubmissionReceipt:
        receipt_fields = connector_response.get("receiptFieldsFromHmrcResponseHeaders") or {}

        receipt: VATReturnSubmissionReceipt = {
            "receipt_json": frappe.as_json(connector_response),
            "correlation_id": receipt_fields.get("correlationId", ""),
            "receipt_id": receipt_fields.get("receiptId", ""),
            "receipt_timestamp": receipt_fields.get("receiptTimestamp", ""),
            "processing_date": connector_response.get("processingDate"),
            "form_bundle_number": connector_response.get("formBundleNumber"),
            "payment_indicator": connector_response.get("paymentIndicator"),
            "charge_ref_number": connector_response.get("chargeRefNumber"),
        }

        return receipt

    def get_fraud_prevention_header_feedback(self):
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            fetch_hmrc_fraud_prevention_header_feedback,
        )

        return fetch_hmrc_fraud_prevention_header_feedback(self.company_name)

    @classmethod
    def get_connection_status(cls, company_name: str | None) -> dict[str, Any]:
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            _assert_has_company_mtd_setting_permission,
            _get_company_vrn,
            _get_settings,
            _incomplete_connector_config_message,
            _is_connector_config_complete,
            _missing_vrn_warning_message,
            fetch_hmrc_connection_status,
        )

        _assert_has_company_mtd_setting_permission(company_name, "read")
        vrn = _get_company_vrn(company_name)
        if not vrn:
            return {
                "vrn": None,
                "status": "unknown",
                "warning_message": _missing_vrn_warning_message(company_name),
            }

        if not _is_connector_config_complete(_get_settings()):
            return {
                "vrn": vrn,
                "status": "unknown",
                "warning_message": _incomplete_connector_config_message(),
            }

        return fetch_hmrc_connection_status(company_name)

    def start_oauth(self) -> dict[str, Any]:
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            _assert_has_company_mtd_setting_permission,
            start_hmrc_oauth_for_company,
        )

        _assert_has_company_mtd_setting_permission(self.company_name, "write")
        return start_hmrc_oauth_for_company(self.company_name)
