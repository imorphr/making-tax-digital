# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

from enum import Enum
from typing import Dict

import frappe
from frappe import _
from frappe.model.document import Document

from frappe.utils import getdate
from making_tax_digital.api.mtd.hmrc_contracts import HMRCObligation, VATReturnSubmissionReceipt
from making_tax_digital.api.mtd.utils import ProgressPublisher
from making_tax_digital.api.mtd.vat import HMRCVATClient
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    BoxKey,
    BoxKeyEnum,
    get_box_label_with_box_number,
    get_box_keys_of_type_fetch,
    render_settings_with_template
)
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.company_mtd_setting import CompanyMTDSetting
from making_tax_digital.making_tax_digital.doctype.mtd_vat_return_entry.mtd_vat_return_entry import MTDVATReturnEntry
from making_tax_digital.report_utils.vat.amount_calculator import (
    get_box_and_account_level_amounts,
    get_total_vat_due_box3_amount,
    get_net_vat_due_box5_amount
)
from making_tax_digital.report_utils.vat.vat_report_data_helper import get_data_using_box_setting_filter


class VATReturnStatus(str, Enum):
    OPEN = "Open"
    RETURN_PREPARED = "Return Prepared"
    SENT_TO_HMRC = "Sent To HMRC"
    FULFILLED = "Fulfilled"


class MTDVATReturn(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        amended_from: DF.Link | None
        box_settings_html: DF.TextEditor | None
        box_settings_json: DF.JSON | None
        charge_ref_number: DF.Data | None
        company: DF.Link
        correlation_id: DF.Data | None
        due: DF.Date | None
        end: DF.Date
        form_bundle_number: DF.Data | None
        net_vat_due: DF.Currency
        payment_indicator: DF.Data | None
        period_key: DF.Data | None
        processing_date: DF.Data | None
        receipt_id: DF.Data | None
        receipt_timestamp: DF.Data | None
        received: DF.Date | None
        source_json: DF.JSON | None
        start: DF.Date
        status: DF.Literal["Open", "Return Prepared", "Sent To HMRC", "Fulfilled"]
        submission_receipt_json: DF.JSON | None
        total_acquisitions_ex_vat: DF.Currency
        total_value_goods_supplied_ex_vat: DF.Currency
        total_value_purchases_ex_vat: DF.Currency
        total_value_sales_ex_vat: DF.Currency
        total_vat_due: DF.Currency
        vat_due_acquisitions: DF.Currency
        vat_due_sales: DF.Currency
        vat_reclaimed_curr_period: DF.Currency
    # end: auto-generated types
    @classmethod
    def sync_from_hmrc_obligation(cls, company: str, hmrc_obligation: HMRCObligation) -> bool:
        """
        Create or update an MTD VAT Return record from HMRC obligation data.
        Returns True if the record was newly created or updated.
        """
        name = cls.get_name_from_company_and_period_key(
            company, hmrc_obligation["periodKey"])
        if frappe.db.exists("MTD VAT Return", name):
            doc = frappe.get_doc("MTD VAT Return", name)
        else:
            doc = frappe.new_doc("MTD VAT Return")

        changed = doc.update_from_hmrc_obligation(company, hmrc_obligation)
        if changed:
            doc.save(ignore_permissions=True)

        return changed

    @classmethod
    def get_name_from_company_and_period_key(cls, company, period_key) -> str:
        return f"{company}-{period_key}"

    def update_from_hmrc_obligation(self, company: str, hmrc_obligation: HMRCObligation) -> bool:
        is_new_doc = True if (self.is_new() or not self.period_key) else False
        status_to_be_updated = self.get_obligation_status_from_hmrc_status(
            hmrc_obligation["status"])
        hmrc_obligation_json = frappe.as_json(hmrc_obligation)
        status_changed = self.status != status_to_be_updated
        obligation_data_changed = self.source_json != hmrc_obligation_json
        changed = False

        if is_new_doc:
            self.company = company
            self.period_key = hmrc_obligation["periodKey"]
            changed = True

        if is_new_doc or status_changed or obligation_data_changed:
            self.status = status_to_be_updated
            self.start = getdate(hmrc_obligation["start"])
            self.end = getdate(hmrc_obligation["end"])
            self.due = getdate(hmrc_obligation.get(
                "due")) if hmrc_obligation.get("due") else None
            self.received = getdate(hmrc_obligation.get(
                "received")) if hmrc_obligation.get("received") else None
            self.source_json = hmrc_obligation_json
            changed = True

        return changed

    def before_save(self):
        # Make box settings HTML field in sync with box settings json
        self.sync_box_settings_html_from_json()

    def before_submit(self):
        if self.status != VATReturnStatus.SENT_TO_HMRC.value:
            frappe.throw(
                _("While submitting return it should be sent to HMRC too. Use send_vat_return_to_hmrc api to send the return to HMRC and submit it."))

    def get_obligation_status_from_hmrc_status(self, hmrc_obligation_status: str) -> str:
        """
        Maps the HMRC obligation status to the local MTD VAT Return status.

        HMRC provides only two statuses:
            - 'F' → Fulfilled
            - 'O' → Open

        Local system supports additional internal statuses:
            - Open
            - Return Prepared
            - Sent To HMRC
            - Fulfilled

        Logic:
        - If HMRC reports 'F', always set status to 'Fulfilled'.
        - If HMRC reports 'O':
            - For existing obligations, retain the current local status (e.g., 'Return Prepared', 'Sent To HMRC').
            - For new obligations (no doc), default to 'Open'.

        This ensures that local progress like 'Return Prepared' or 'Sent To HMRC' is not accidentally overwritten by HMRC's broader 'Open' status.
        """
        status_derived_from_hmrc = {"F": VATReturnStatus.FULFILLED.value,
                                    "O": VATReturnStatus.OPEN.value}.get(hmrc_obligation_status)
        if status_derived_from_hmrc == VATReturnStatus.FULFILLED.value:
            return status_derived_from_hmrc
        return self.status if self.status else VATReturnStatus.OPEN.value

    def prepare_return(self):
        if self.status == VATReturnStatus.SENT_TO_HMRC.value or self.status == VATReturnStatus.FULFILLED.value:
            frappe.throw(
                _(f"Return can not be generated once the document is in {self.status} state."))
        if not self.start or not self.end:
            frappe.throw(
                _("Start and End dates must be present to prepare the return."))

        boxes = get_box_keys_of_type_fetch()
        box_settings = CompanyMTDSetting.get_box_filter_settings(self.company)
        box_wise_amount: Dict[BoxKey, float] = {}
        progress_publisher = ProgressPublisher(
            len(boxes) + 2, title='Preparing VAT Return')

        # Delete existing MTD VAT Return Entries for this return
        progress_publisher.start_step("Initializing")
        MTDVATReturnEntry.delete_return_entries(self.name)
        progress_publisher.end_step()

        for box_key in boxes:
            progress_publisher.start_step(
                f"Processing data for {get_box_label_with_box_number(box_key)}")
            data = get_data_using_box_setting_filter(
                self.company, box_key, self.start, self.end)
            box_level_amount = get_box_and_account_level_amounts(
                data).box_amounts.get(box_key)
            MTDVATReturnEntry.insert_return_entries(self.name, data)
            box_wise_amount[box_key] = box_level_amount.amount if box_level_amount else 0
            progress_publisher.end_step()

        progress_publisher.start_step("Finalizing")
        box_wise_amount[BoxKeyEnum.TOTAL_VAT_DUE.value] = get_total_vat_due_box3_amount(
            box_wise_amount)
        box_wise_amount[BoxKeyEnum.NET_VAT_DUE.value] = get_net_vat_due_box5_amount(
            box_wise_amount)
        self.update_box_values(box_wise_amount)
        progress_publisher.complete()
        self.status = VATReturnStatus.RETURN_PREPARED.value
        self.box_settings_json = box_settings
        self.save(ignore_permissions=True)

    def sync_box_settings_html_from_json(self):
        """
        Regenerate 'box_settings_html' field's HTML value with the current
        'box_settings_json' value.

        This ensures that the visual representation in 'box_settings_html'
        is always in sync with the source of truth in 'box_settings_json'.
        """
        if not self.box_settings_json:
            return

        self.box_settings_html = render_settings_with_template(
            self.box_settings_json, read_only=True)

    def update_box_values(self, box_wise_amount: Dict[BoxKey, float]):
        self.vat_due_sales = box_wise_amount[BoxKeyEnum.VAT_DUE_SALES.value] or 0
        self.vat_due_acquisitions = box_wise_amount[BoxKeyEnum.VAT_DUE_ACQUISITIONS.value] or 0
        self.total_vat_due = box_wise_amount[BoxKeyEnum.TOTAL_VAT_DUE.value] or 0
        self.vat_reclaimed_curr_period = box_wise_amount[BoxKeyEnum.VAT_RECLAIMED_CURR_PERIOD.value] or 0
        self.net_vat_due = box_wise_amount[BoxKeyEnum.NET_VAT_DUE.value] or 0
        self.total_value_sales_ex_vat = box_wise_amount[BoxKeyEnum.TOTAL_VALUE_SALES_EX_VAT.value] or 0
        self.total_value_purchases_ex_vat = box_wise_amount[
            BoxKeyEnum.TOTAL_VALUE_PURCHASES_EX_VAT.value] or 0
        self.total_value_goods_supplied_ex_vat = box_wise_amount[
            BoxKeyEnum.TOTAL_VALUE_GOODS_SUPPLIED_EX_VAT.value] or 0
        self.total_acquisitions_ex_vat = box_wise_amount[BoxKeyEnum.TOTAL_ACQUISITIONS_EX_VAT.value] or 0

    def send_vat_return_to_hmrc(self):
        if self.status != VATReturnStatus.RETURN_PREPARED.value:
            frappe.throw(
                _("Return can only be sent to HMRC once it is prepared."))
        data = {
            "periodKey": self.period_key,
            "vatDueSales": self.vat_due_sales,
            "vatDueAcquisitions": self.vat_due_acquisitions,
            "totalVatDue": self.total_vat_due,
            "vatReclaimedCurrPeriod": self.vat_reclaimed_curr_period,
            "netVatDue": self.net_vat_due,
            "totalValueSalesExVAT": self.total_value_sales_ex_vat,
            "totalValuePurchasesExVAT": self.total_value_purchases_ex_vat,
            "totalValueGoodsSuppliedExVAT": self.total_value_goods_supplied_ex_vat,
            "totalAcquisitionsExVAT": self.total_acquisitions_ex_vat,
            "finalised": True
        }

        submission_receipt = HMRCVATClient(
            self.company).submit_tax_return(data)
        self._update_submission_receipt(submission_receipt)
        self.status = VATReturnStatus.SENT_TO_HMRC.value
        self.submit()

    def _update_submission_receipt(self, submission_receipt: VATReturnSubmissionReceipt):
        self.submission_receipt_json = submission_receipt["receipt_json"]
        self.correlation_id = submission_receipt["correlation_id"]
        self.receipt_id = submission_receipt["receipt_id"]
        self.receipt_timestamp = submission_receipt["receipt_timestamp"]
        self.processing_date = submission_receipt["processing_date"]
        self.form_bundle_number = submission_receipt["form_bundle_number"]
        self.payment_indicator = submission_receipt["payment_indicator"]
        self.charge_ref_number = submission_receipt["charge_ref_number"]
