# Copyright (c) 2025, Vimal Patel and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import getdate
from making_tax_digital.api.mtd.hmrc_contracts import HMRCObligation
from making_tax_digital.making_tax_digital.doctype.mtd_vat_return.mtd_vat_return import MTDVATReturn, VATReturnStatus


class TestMTDVATReturn(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.company = "Test Company One 3d04bcf26d5d"
        
        # Clean up old test data
        frappe.db.delete("Company", {"name": self.company})

        # Insert Company directly via SQL to avoid side effects
        frappe.db.sql("""
            INSERT INTO `tabCompany` (name, company_name, default_currency, country, creation, modified)
            VALUES (%s, %s, %s, %s, NOW(), NOW())
        """, (self.company, self.company, "GBP", "United Kingdom"))

    def compare_vat_return_and_hmrc_obligation_without_status_field(self, vat_return, hmrc_obligation: HMRCObligation):
        self.assertEqual(vat_return.period_key, hmrc_obligation["periodKey"])
        self.assertEqual(vat_return.start, getdate(hmrc_obligation["start"]))
        self.assertEqual(vat_return.end, getdate(hmrc_obligation["end"]))
        self.assertTrue((vat_return.due is None and hmrc_obligation.get("due") is None) or (vat_return.due == getdate(hmrc_obligation.get("due"))))
        self.assertTrue((vat_return.received is None and hmrc_obligation.get("received") is None) or (vat_return.received == getdate(hmrc_obligation.get("received"))))
        self.assertEqual(vat_return.source_json, frappe.as_json(hmrc_obligation))
        
    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_f_should_return_fulfilled(self):
        doc_which_was_open = frappe.new_doc("MTD VAT Return")
        self.assertEqual(doc_which_was_open.status, "Open")
        new_status_for_doc_which_was_open = doc_which_was_open.get_obligation_status_from_hmrc_status("F")
        self.assertEqual(new_status_for_doc_which_was_open, "Fulfilled")

        doc_which_was_return_prepared = frappe.new_doc("MTD VAT Return")
        doc_which_was_return_prepared.status = "Return Prepared"
        new_status_for_doc_which_was_return_prepared = doc_which_was_return_prepared.get_obligation_status_from_hmrc_status("F")
        self.assertEqual(new_status_for_doc_which_was_return_prepared, "Fulfilled")

        doc_which_was_return_sent = frappe.new_doc("MTD VAT Return")
        doc_which_was_return_sent.status = "Sent To HMRC"
        new_status_for_doc_which_was_return_sent = doc_which_was_return_sent.get_obligation_status_from_hmrc_status("F")
        self.assertEqual(new_status_for_doc_which_was_return_sent, "Fulfilled")

    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_o_and_doc_status_is_return_prepared_should_not_change_doc_status(self):
        doc = frappe.new_doc("MTD VAT Return")
        doc.status = "Return Prepared"
        new_status = doc.get_obligation_status_from_hmrc_status("O")
        self.assertEqual(new_status, "Return Prepared")

    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_o_and_doc_status_is_sent_to_hmrc_should_return_sent_to_hmrc(self):
        doc = frappe.new_doc("MTD VAT Return")
        doc.status = "Sent To HMRC"
        new_status = doc.get_obligation_status_from_hmrc_status("O")
        self.assertEqual(new_status, "Sent To HMRC")

    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_o_and_doc_status_is_none_should_return_open(self):
        doc = frappe.new_doc("MTD VAT Return")
        doc.status = None
        new_status = doc.get_obligation_status_from_hmrc_status("O")
        self.assertEqual(new_status, "Open")

    def test_sync_from_hmrc_obligation_when_given_new_obligation_should_insert_new_record(self):
        hmrc_obligation = {
                "periodKey": "25A1",
                "start": "2025-01-01",
                "end": "2025-12-01",
                "due": "2026-01-15",
                "status": "O"
            }
        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        exists_before = frappe.db.exists("MTD VAT Return", docname)
        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        
        doc = frappe.get_doc("MTD VAT Return", docname)
        self.assertFalse(exists_before)
        self.assertEqual(doc.status, "Open")
        self.assertTrue(changed)
        self.compare_vat_return_and_hmrc_obligation_without_status_field(doc, hmrc_obligation)
    
    def test_sync_from_hmrc_obligation_when_existing_status_open_and_hmrc_status_fulfilled_should_result_in_update(self):
        # HMRC Obligation
        hmrc_obligation = {
                "periodKey": "26A2",
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "O"
            }
        
        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        
        # Insert initial obligation with status "Open"
        MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        before = frappe.get_doc("MTD VAT Return", docname)

        # Obligation with status "F"
        hmrc_obligation_fulfilled = hmrc_obligation.copy()
        hmrc_obligation_fulfilled["status"] = "F"
        hmrc_obligation_fulfilled["received"] = "2026-12-10"
        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation_fulfilled)
        after = frappe.get_doc("MTD VAT Return", docname)

        self.assertEqual(before.status, VATReturnStatus.OPEN.value)
        self.assertEqual(after.status, VATReturnStatus.FULFILLED.value)
        self.assertTrue(changed)
        self.compare_vat_return_and_hmrc_obligation_without_status_field(after, hmrc_obligation_fulfilled)

    def test_sync_from_hmrc_obligation_when_same_obligation_given_again_should_not_update(self):
        # HMRC Obligation
        hmrc_obligation = {
                "periodKey": "26A3",
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "O"
            }
        
        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        
        # Insert initial obligation with status "Open"
        MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        before = frappe.get_doc("MTD VAT Return", docname)

        # Same obligation again
        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        after = frappe.get_doc("MTD VAT Return", docname)

        # Should remain unchanged
        self.assertEqual(before.modified, after.modified)
        self.assertFalse(changed)

    def test_sync_from_hmrc_obligation_when_status_is_return_prepared_should_not_override_it_with_hmrc_status_open(self):
        #HMRC Obligation with status Open
        hmrc_obligation = {
                "periodKey": "26A4",
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "O"
            }
        
        # Insert initial obligation with status "Return Prepared"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": hmrc_obligation["periodKey"],
            "status": "Return Prepared",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(hmrc_obligation)
        }).insert(ignore_permissions=True)
      
        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        before = frappe.get_doc("MTD VAT Return", docname)

        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        after = frappe.get_doc("MTD VAT Return", docname)

        # Should remain unchanged
        self.assertEqual(before.modified, after.modified)
        self.assertFalse(changed)

    def test_sync_from_hmrc_obligation_when_status_is_sent_to_hmrc_should_not_override_it_with_hmrc_status_open(self):
        #HMRC Obligation with status Open
        hmrc_obligation = {
                "periodKey": "26A5",
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "O"
            }
        
        # Insert initial obligation with status "Sent To HMRC"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": hmrc_obligation["periodKey"],
            "status": "Sent To HMRC",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(hmrc_obligation)
        }).insert(ignore_permissions=True)
      
        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        before = frappe.get_doc("MTD VAT Return", docname)

        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        after = frappe.get_doc("MTD VAT Return", docname)

        # Should remain unchanged
        self.assertEqual(before.modified, after.modified)
        self.assertFalse(changed)


    def test_sync_from_hmrc_obligation_when_status_is_return_prepared_should_override_it_with_hmrc_status_fulfilled(self):
        #HMRC Obligation with status Fulfilled
        hmrc_obligation = {
                "periodKey": "26A6",
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "received": "2026-12-10",
                "status": "F"
            }
      
        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        
        # Insert initial obligation with status "Return Prepared"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": hmrc_obligation["periodKey"],
            "status": "Return Prepared",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(hmrc_obligation)
        }).insert(ignore_permissions=True)
        before = frappe.get_doc("MTD VAT Return", docname)

        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        after = frappe.get_doc("MTD VAT Return", docname)

        self.assertEqual(before.status, VATReturnStatus.RETURN_PREPARED.value)
        self.assertEqual(after.status, VATReturnStatus.FULFILLED.value)
        self.assertTrue(changed)
        self.compare_vat_return_and_hmrc_obligation_without_status_field(after, hmrc_obligation)

    def test_sync_from_hmrc_obligation_when_status_is_sent_to_hmrc_should_override_it_with_hmrc_status_fulfilled(self):
        #HMRC Obligation with status Fulfilled
        hmrc_obligation = {
                "periodKey": "26A7",
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "F"
            }
      
        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        
        # Insert initial obligation with status "Return Prepared"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": hmrc_obligation["periodKey"],
            "status": "Sent To HMRC",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(hmrc_obligation)
        }).insert(ignore_permissions=True)
        before = frappe.get_doc("MTD VAT Return", docname)

        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        after = frappe.get_doc("MTD VAT Return", docname)

        self.assertEqual(before.status, VATReturnStatus.SENT_TO_HMRC.value)
        self.assertEqual(after.status, VATReturnStatus.FULFILLED.value)
        self.assertTrue(changed)
        self.compare_vat_return_and_hmrc_obligation_without_status_field(after, hmrc_obligation)

    def test_sync_from_hmrc_obligation_when_due_date_changes_even_if_status_same_should_update_record(self):
        # Initial obligation
        original_due_date = "2026-01-15"
        updated_due_date = "2026-01-20"  # changed due date

        hmrc_obligation = {
            "periodKey": "26A8",
            "start": "2025-01-01",
            "end": "2025-12-31",
            "due": original_due_date,
            "status": "O"
        }

        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        
        # Insert initial obligation with status "Open" and original due date
        MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        before = frappe.get_doc("MTD VAT Return", docname)

        # HMRC returns same status but different due date
        hmrc_obligation_updated_due_date = hmrc_obligation.copy()
        hmrc_obligation_updated_due_date["due"] = updated_due_date

        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation_updated_due_date)
        after = frappe.get_doc("MTD VAT Return", docname)
        
        self.assertEqual(after.due, getdate(updated_due_date))      # Should have updated due date
        self.assertNotEqual(after.modified, before.modified)        # Should have different modified timestamp
        self.assertEqual(before.status, after.status)               # Status is same
        self.assertTrue(changed)                                    # Should report that something changed
        self.compare_vat_return_and_hmrc_obligation_without_status_field(after, hmrc_obligation_updated_due_date)

    def test_sync_from_hmrc_obligation_when_received_date_changes_even_if_status_same_should_update_record(self):
        # Initial obligation
        updated_received_date = "2026-01-20"  # changed received date

        hmrc_obligation = {
            "periodKey": "26A9",
            "start": "2025-01-01",
            "end": "2025-12-31",
            "due": "2026-12-31",
            "status": "O"
        }

        docname = MTDVATReturn.get_name_from_company_and_period_key(self.company, hmrc_obligation["periodKey"])
        
        # Insert initial obligation with status "Open" and original due date
        MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation)
        before = frappe.get_doc("MTD VAT Return", docname)

        # HMRC returns same status but different due date
        hmrc_obligation_updated_received_date = hmrc_obligation.copy()
        hmrc_obligation_updated_received_date["received"] = updated_received_date

        changed = MTDVATReturn.sync_from_hmrc_obligation(self.company, hmrc_obligation_updated_received_date)
        after = frappe.get_doc("MTD VAT Return", docname)
        
        self.assertEqual(after.received, getdate(updated_received_date))      # Should have updated due date
        self.assertNotEqual(after.modified, before.modified)        # Should have different modified timestamp
        self.assertEqual(before.status, after.status)               # Status is same
        self.assertTrue(changed)                                    # Should report that something changed
        self.compare_vat_return_and_hmrc_obligation_without_status_field(after, hmrc_obligation_updated_received_date)