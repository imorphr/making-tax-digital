# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

from enum import Enum

import frappe
from frappe.model.document import Document

from frappe.utils import getdate
from making_tax_digital.api.mtd.hmrc_contracts import HMRCObligation

class VATReturnStatus(str, Enum):
    OPEN = "Open"
    RETURN_PREPARED = "Return Prepared"
    SENT_TO_HMRC = "Sent To HMRC"
    FULFILLED = "Fulfilled"

class MTDVATReturn(Document):
    @classmethod
    def sync_from_hmrc_obligation(cls, company: str, hmrc_obligation: HMRCObligation) -> bool:
        """
        Create or update an MTD VAT Return record from HMRC obligation data.
        Returns True if the record was newly created or updated.
        """
        name = cls.get_name_from_company_and_period_key(company, hmrc_obligation["periodKey"])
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
        status_to_be_updated = self.get_obligation_status_from_hmrc_status(hmrc_obligation["status"])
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
            self.due = getdate(hmrc_obligation.get("due")) if hmrc_obligation.get("due") else None
            self.received = getdate(hmrc_obligation.get("received")) if hmrc_obligation.get("received") else None
            self.source_json = hmrc_obligation_json
            changed = True

        return changed
    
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
        status_derived_from_hmrc = {"F": VATReturnStatus.FULFILLED.value, "O": VATReturnStatus.OPEN.value}.get(hmrc_obligation_status)
        if status_derived_from_hmrc == VATReturnStatus.FULFILLED.value:
            return status_derived_from_hmrc
        return self.status if self.status else VATReturnStatus.OPEN.value