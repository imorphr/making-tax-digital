import json
from typing import Any, Dict
import frappe
from frappe import _

from making_tax_digital.api.mtd.hmrc_contracts import HMRCObligationResponse, VATReturnSubmissionReceipt
from making_tax_digital.api.mtd.http_client import HTTPClient
from making_tax_digital.api.mtd.utils import to_bool
from making_tax_digital.hmrc_config import HMRCConfigFactory

# Whitelisted wrappers
@frappe.whitelist()
def say_hello_to_hmrc(company_name: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).say_hello()

@frappe.whitelist()
def lookup_number(company_name: str, target_vat_number: str | None = None, requester_vat_numer: str | None = None, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).lookup(target_vat_number, requester_vat_numer)

# from_date and to_date should be in the format of yyyy-MM-DD
@frappe.whitelist()
def fetch_obligations(company_name: str, from_date: str | None = None, to_date: str | None = None, status: str | None = None, run_in_hmrc_sandbox: bool = False) -> HMRCObligationResponse:
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).fetch_obligations(from_date, to_date, status)

@frappe.whitelist()
def submit_return(company_name: str, return_data: Dict[str, Any], run_in_hmrc_sandbox: bool = False):
    # data = frappe.local.form_dict
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).submit_tax_return(return_data)

@frappe.whitelist()
def fetch_return(company_name: str, period_key: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).fetch_tax_return(period_key)

# from_date and to_date should be in the format of yyyy-MM-DD
@frappe.whitelist()
def fetch_liabilities(company_name: str, from_date: str, to_date: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).fetch_liabilities(from_date, to_date)

# from_date and to_date should be in the format of yyyy-MM-DD
@frappe.whitelist()
def fetch_payments(company_name: str, from_date: str, to_date: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).fetch_payments(from_date, to_date)

@frappe.whitelist()
def fetch_penalties(company_name: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).fetch_penalties()

@frappe.whitelist()
def fetch_penalty_financial_details(company_name: str, penalty_charge_reference: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).fetch_penalty_financial_details(penalty_charge_reference)

@frappe.whitelist()
def fetch_customer_information(company_name: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).fetch_customer_information()

@frappe.whitelist()
def get_fraud_prevention_header_feedback(company_name: str, run_in_hmrc_sandbox: bool = False):
    return HMRCVATClient(company_name, run_in_hmrc_sandbox).get_fraud_prevention_header_feedback()

#TODO: date arguments are taken as string ideally they should be taken as date objects but 
# need to think this, also need to see how frappe is passing dates from client to server
class HMRCVATClient:
    # API Endpoints as class-level constants
    END_POINT_HELLO = "/hello/user"
    END_POINT_FETCH_OBLIGATIONS = "/organisations/vat/{vrn}/obligations"
    END_POINT_SUBMIT_VAT_RETURN = "/organisations/vat/{vrn}/returns"
    END_POINT_FETCH_VAT_RETURN = "/organisations/vat/{vrn}/returns/{period_key}"
    END_POINT_FETCH_LIABILITIES = "/organisations/vat/{vrn}/liabilities"
    END_POINT_FETCH_PAYMENTS = "/organisations/vat/{vrn}/payments"
    END_POINT_FETCH_PENALTIES = "/organisations/vat/{vrn}/penalties"
    END_POINT_FETCH_PENALTY_DETAILS = "/organisations/vat/{vrn}/financial-details/{penalty_charge_reference}"
    END_POINT_FETCH_VAT_CUSTOMER_INFORMATION = "/organisations/vat/{vrn}/information"
    END_POINT_VAT_LOOKUP = "/organisations/vat/check-vat-number/lookup/{target_vrn}"
    END_POINT_VAT_LOOKUP_WITH_REQUESTER = "/organisations/vat/check-vat-number/lookup/{target_vrn}/{requester_vrn}"
    END_POINT_SANDBOX_HEADER_FEEDBACK = "/test/fraud-prevention-headers/vat-mtd/validation-feedback"

    def __init__(self, company_name, run_in_hmrc_sandbox=False):
        self.company = self.get_company(company_name)
        if not self.company:
            frappe.throw(_("Company not found: {0}").format(company_name))
        
        if not self.company.tax_id:
            frappe.throw(f"Company {company_name} does not have a valid tax ID (VRN). Please set it in the Company document.")
        
        self.company_name = company_name
        self.vrn = self.company.tax_id
        self.run_in_hmrc_sandbox = to_bool(run_in_hmrc_sandbox)
        self.http_client = HTTPClient(company_name)
        self.init_hmrc_config()
        

    def init_hmrc_config(self):
        if self.run_in_hmrc_sandbox:
            self.hmrc_config = HMRCConfigFactory().get_test_config()
        else:
            self.hmrc_config = HMRCConfigFactory().get_config()

    def get_base_uri(self):
        return self.hmrc_config.get_base_api_uri()
    
    def get_endpoint_uri(self, endpoint):
        if not endpoint.startswith("/"):
            endpoint = "/" + endpoint
        return f"{self.get_base_uri()}{endpoint}"

    def get_company(self, company_name):
        if not company_name:
            frappe.throw(_("Company name is required."))
        company = frappe.get_doc("Company", company_name)
        if not company:
            frappe.throw(_("Company not found: {0}").format(company_name))
        return company
    
    def ensure_running_in_hmrc_sandbox(self):
        if not self.run_in_hmrc_sandbox:
            frappe.throw(_("This operation is only allowed in HMRC sandbox environment. Please set run_in_hmrc_sandbox to True."))

    def say_hello(self):
        self.ensure_running_in_hmrc_sandbox()
        url = self.get_endpoint_uri(self.END_POINT_HELLO)
        return self.http_client.get(url)

    def lookup(self, target_vat_number=None, requester_vat_numer=None):
        if not target_vat_number:
            target_vat_number = self.vrn
        if requester_vat_numer:
            url = self.get_endpoint_uri(self.END_POINT_VAT_LOOKUP_WITH_REQUESTER.format(target_vrn=target_vat_number, requester_vrn=requester_vat_numer))
        else:
            url = self.get_endpoint_uri(self.END_POINT_VAT_LOOKUP.format(target_vrn=target_vat_number))
        return self.http_client.get(url, version="2.0")

    def fetch_obligations(self, from_date=None, to_date=None, status=None) -> HMRCObligationResponse:
        if status:
            status = status.upper()
            if status not in ("O", "F"):
                raise ValueError("Invalid status value. Allowed values are 'O' (Open) or 'F' (Fulfilled).")
        
        if (not status or status != "O") and (not from_date or not to_date):
            raise ValueError("Both from_date and to_date are required unless status is 'O'.")
    
        url = self.get_endpoint_uri(self.END_POINT_FETCH_OBLIGATIONS.format(vrn=self.vrn))
        extra = {"status": status} if status else None
        query_params = self.build_date_query_params(from_date, to_date, extra)
        return self.http_client.get(url, params=query_params)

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

        url = self.get_endpoint_uri(self.END_POINT_SUBMIT_VAT_RETURN.format(vrn=self.vrn))
        return_receipt_raw = self.http_client.post(url, return_data, return_full_response=True)
        return self.parse_submit_vat_return_receipt(return_receipt_raw)

    def parse_submit_vat_return_receipt(self, return_receipt_raw: Dict[str, Any]) -> VATReturnSubmissionReceipt:
        headers = return_receipt_raw.get("headers", {})
        body = return_receipt_raw.get("body", {})

        receipt_json = {
            "headers": {
                "X-CorrelationId": headers.get("X-CorrelationId") or headers.get("X-CorrelationID") or headers.get("X-Correlationid"), 
                "Receipt-Id": headers.get("Receipt-ID") or headers.get("Receipt-Id") or headers.get("Receipt-id"), 
                "Receipt-Timestamp": headers.get("Receipt-Timestamp")
            },
            "body": body
        }

        receipt: VATReturnSubmissionReceipt = {
            "receipt_json": frappe.as_json(receipt_json),
            "correlation_id": receipt_json.get("headers").get("X-CorrelationId"),
            "receipt_id": receipt_json.get("headers").get("Receipt-Id"),
            "receipt_timestamp": receipt_json.get("headers").get("Receipt-Timestamp"),
            "processing_date": body.get("processingDate"),
            "form_bundle_number": body.get("formBundleNumber"),
            "payment_indicator": body.get("paymentIndicator"),
            "charge_ref_number": body.get("chargeRefNumber")
        }
    
        return receipt

    def fetch_tax_return(self, period_key):
        if not period_key:
            raise ValueError("Period key is required to fetch the VAT return.")
        url = self.get_endpoint_uri(self.END_POINT_FETCH_VAT_RETURN.format(vrn=self.vrn, period_key=period_key))
        return self.http_client.get(url)

    def fetch_liabilities(self, from_date, to_date):
        if not from_date or not to_date:
            raise ValueError("Both from_date and to_date are required.")
        
        url = self.get_endpoint_uri(self.END_POINT_FETCH_LIABILITIES.format(vrn=self.vrn))
        query_params = self.build_date_query_params(from_date, to_date)
        return self.http_client.get(url, params=query_params)

    def fetch_payments(self, from_date, to_date):
        if not from_date or not to_date:
            raise ValueError("Both from_date and to_date are required.")
        
        url = self.get_endpoint_uri(self.END_POINT_FETCH_PAYMENTS.format(vrn=self.vrn))
        query_params = self.build_date_query_params(from_date, to_date)
        return self.http_client.get(url, params=query_params)

    def fetch_penalties(self):
        url = self.get_endpoint_uri(self.END_POINT_FETCH_PENALTIES.format(vrn=self.vrn))
        return self.http_client.get(url)

    def fetch_penalty_financial_details(self, penalty_charge_reference):
        if not penalty_charge_reference:
            raise ValueError("Penalty charge reference is required to fetch penalty financial details.")
        url = self.get_endpoint_uri(self.END_POINT_FETCH_PENALTY_DETAILS.format(vrn=self.vrn, penalty_charge_reference=penalty_charge_reference))
        return self.http_client.get(url)
    
    def fetch_customer_information(self):
        url = self.get_endpoint_uri(self.END_POINT_FETCH_VAT_CUSTOMER_INFORMATION.format(vrn=self.vrn))
        return self.http_client.get(url)
    
    def get_fraud_prevention_header_feedback(self):
        self.ensure_running_in_hmrc_sandbox()
        url = self.get_endpoint_uri(self.END_POINT_SANDBOX_HEADER_FEEDBACK)
        return self.http_client.get(url, include_fraud_prevention_headers=False)
    
    def build_date_query_params(self, from_date=None, to_date=None, extra_params=None):
        params = {}
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        if extra_params:
            for k, v in extra_params.items():
                if v is not None:
                    params[k] = v
        return params



