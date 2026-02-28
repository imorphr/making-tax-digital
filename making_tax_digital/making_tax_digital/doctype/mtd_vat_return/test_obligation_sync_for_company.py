from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase, patch
from frappe.utils import getdate

from making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync import sync_obligations_for_company


class TestObligationSyncForCompany(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.company = "Test HMRC Company 1a984c96-02b9-478c-aaf8-3d04bcf26d5d"
        self.connection_name = "Test HMRC App 1a984c96-02b9-478c-aaf8-3d04bcf26d5d"

        # Clean up old test data
        frappe.db.delete("MTD VAT Return", {"company": self.company})
        frappe.db.delete("Company MTD Setting", {"company": self.company})
        frappe.db.delete("Connected App", {"provider_name": self.connection_name})
        frappe.db.delete("Company", {"name": self.company})

        # Insert Company directly via SQL to avoid side effects
        frappe.db.sql("""
            INSERT INTO `tabCompany` (name, company_name, default_currency, country, creation, modified)
            VALUES (%s, %s, %s, %s, NOW(), NOW())
        """, (self.company, self.company, "GBP", "United Kingdom"))

        # Create Connected App
        self.connection_id = frappe.get_doc({
            "doctype": "Connected App",
            "provider_name": self.connection_name,
            "base_url": "https://test-api.service.hmrc.gov.uk",
            "grant_type": "authorization_code",
            "client_id": "dummy-client-id",
            "client_secret": "dummy-client-secret"
        }).insert(ignore_permissions=True)

        # Create Company MTD Setting
        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": self.company,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": self.connection_id,
            "obligation_sync_frequency_in_days": 1,
            "obligation_sync_lookback_years": 2
        }).insert(ignore_permissions=True)


    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_should_insert_new_obligation(self, MockClient):
        period_key = "25B1"
        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [{
                "periodKey": period_key,
                "start": "2025-01-01",
                "end": "2025-12-01",
                "due": "2026-01-15",
                "status": "O"
            }]
        }

        docname = f"{self.company}-{period_key}"
        exists_before = frappe.db.exists("MTD VAT Return", docname)
        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))
        
        doc = frappe.get_doc("MTD VAT Return", docname)
        self.assertFalse(exists_before)
        self.assertEqual(doc.status, "Open")
        self.assertEqual(doc.period_key, period_key)
        self.assertTrue(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_existing_status_open_and_fetched_status_fulfilled_should_result_in_update(self, MockClient):
        period_key = "26B2"
        # HMRC Obligation
        obligation_item = {
                "periodKey": period_key,
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "received": "2026-12-10",
                "status": "F"
            }
        
        # Insert initial obligation with status "Open"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Open",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(obligation_item)
        }).insert(ignore_permissions=True)

        # HMRC now returns updated status "F"
        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item]
        }
        docname = f"{self.company}-{period_key}"
        status_before = frappe.get_doc("MTD VAT Return", docname).status
        self.assertEqual(status_before, "Open")

        changed = sync_obligations_for_company(self.company, date(2026, 1, 1), date(2026, 12, 31))
        
        doc = frappe.get_doc("MTD VAT Return", docname)
        self.assertEqual(doc.status, "Fulfilled")
        self.assertEqual(doc.received, date(2026, 12, 10))
        self.assertEqual(doc.due, date(2027, 1, 15))
        self.assertIn('"status": "F"', doc.source_json)
        self.assertTrue(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_existing_obligation_has_same_status_should_result_in_no_update(self, MockClient):
        period_key = "25B3"
        # HMRC Obligation
        obligation_item = {
                "periodKey": period_key,
                "start": "2025-01-01",
                "end": "2025-12-01",
                "due": "2026-01-15",
                "status": "O"
            }
        # Insert initial obligation with status "Open"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Open",
            "start": "2025-01-01",
            "end": "2025-12-01",
            "due": "2026-01-15",
            "source_json": frappe.as_json(obligation_item)
        }).insert(ignore_permissions=True)

        # HMRC returns the same status
        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item]
        }

        docname = f"{self.company}-{period_key}"
        before = frappe.get_doc("MTD VAT Return", docname)
        before_modified = before.modified

        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        after = frappe.get_doc("MTD VAT Return", docname)
        after_modified = after.modified

        # Should remain unchanged
        self.assertEqual(after.status, "Open")
        self.assertEqual(after_modified, before_modified)
        self.assertFalse(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_status_is_return_prepared_should_not_override_it_with_hmrc_status_open(self, MockClient):
        period_key = "26B4"
        #HMRC Obligation
        obligation_item = {
                "periodKey": period_key,
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "O"
            }
        # Insert initial obligation with status "Return Prepared"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Return Prepared",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(obligation_item)
        }).insert(ignore_permissions=True)

        # HMRC returns the "Open" status
        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item]
        }

        docname = f"{self.company}-{period_key}"
        before = frappe.get_doc("MTD VAT Return", docname)
        before_modified = before.modified

        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        after = frappe.get_doc("MTD VAT Return", docname)
        after_modified = after.modified

        # Should remain unchanged
        self.assertEqual(after.status, "Return Prepared")
        self.assertEqual(after_modified, before_modified)
        self.assertFalse(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_status_is_sent_to_hmrc_should_not_override_it_with_hmrc_status_open(self, MockClient):
        period_key = "26B5"
        #HMRC Obligation
        obligation_item = {
                "periodKey": period_key,
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "O"
            }
        # Insert initial obligation with status "Sent To HMRC"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Sent To HMRC",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(obligation_item)
        }).insert(ignore_permissions=True)

        # HMRC returns the "Open" status
        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item]
        }

        docname = f"{self.company}-{period_key}"
        before = frappe.get_doc("MTD VAT Return", docname)
        before_modified = before.modified

        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        after = frappe.get_doc("MTD VAT Return", docname)
        after_modified = after.modified

        # Should remain unchanged
        self.assertEqual(after.status, "Sent To HMRC")
        self.assertEqual(after_modified, before_modified)
        self.assertFalse(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_status_is_return_prepared_should_override_it_with_hmrc_status_fulfilled(self, MockClient):
        period_key = "26B6"
        #HMRC Obligation
        obligation_item = {
                "periodKey": period_key,
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "F"
            }
        
        # Insert initial obligation with status "Return Prepared"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Return Prepared",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(obligation_item)
        }).insert(ignore_permissions=True)

        # HMRC returns the "Fulfilled" status
        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item]
        }

        docname = f"{self.company}-{period_key}"
        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        after = frappe.get_doc("MTD VAT Return", docname)

        # Should change status to Fulfilled
        self.assertEqual(after.status, "Fulfilled")
        self.assertTrue(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_status_is_sent_to_hmrc_should_override_it_with_hmrc_status_fulfilled(self, MockClient):
        period_key = "26B7"
        #HMRC Obligation
        obligation_item = {
                "periodKey": period_key,
                "start": "2026-01-01",
                "end": "2026-12-01",
                "due": "2027-01-15",
                "status": "F"
            }

        # Insert initial obligation with status "Sent To HMRC"
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Sent To HMRC",
            "start": "2026-01-01",
            "end": "2026-12-01",
            "due": "2027-01-15",
            "source_json": frappe.as_json(obligation_item)
        }).insert(ignore_permissions=True)

        # HMRC returns the "Fulfilled" status
        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item]
        }

        docname = f"{self.company}-{period_key}"
        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        after = frappe.get_doc("MTD VAT Return", docname)

        # Should change status to Fulfilled
        self.assertEqual(after.status, "Fulfilled")
        self.assertTrue(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_multiple_obligations_with_mixed_states_should_process_each_correctly(self, MockClient):
        # HMRC Obligations
        obligation_p1 = {
                    "periodKey": "P1",
                    "start": "2025-01-01",
                    "end": "2025-03-31",
                    "due": "2025-05-07",
                    "status": "O"
                }
        obligation_p2 = {
                    "periodKey": "P2",
                    "start": "2025-04-01",
                    "end": "2025-06-30",
                    "due": "2025-08-07",
                    "received": "2025-07-01",
                    "status": "F"
                }
        obligation_p3 = {
                    "periodKey": "P3",
                    "start": "2025-07-01",
                    "end": "2025-09-30",
                    "due": "2025-11-07",
                    "status": "O"
                }
        # Existing obligation with same status — should be skipped
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": "P1",
            "status": "Open",
            "start": "2025-01-01",
            "end": "2025-03-31",
            "due": "2025-05-07",
            "source_json": frappe.as_json(obligation_p1)
        }).insert(ignore_permissions=True)

        # Existing obligation with different status — should be updated
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": "P2",
            "status": "Sent To HMRC",
            "start": "2025-04-01",
            "end": "2025-06-30",
            "due": "2025-08-07",
            "source_json": frappe.as_json(obligation_p2)
        }).insert(ignore_permissions=True)

        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [
                obligation_p1,      # Will be skipped
                obligation_p2,      # Will be updated
                obligation_p3       # Will be inserted
                
            ]
        }

        p1_modified_before = frappe.get_doc("MTD VAT Return", f"{self.company}-P1").modified

        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        # Assertions
        doc_p1 = frappe.get_doc("MTD VAT Return", f"{self.company}-P1")
        doc_p2 = frappe.get_doc("MTD VAT Return", f"{self.company}-P2")
        doc_p3 = frappe.get_doc("MTD VAT Return", f"{self.company}-P3")

        # P1 should remain unchanged
        self.assertEqual(doc_p1.status, "Open")
        self.assertEqual(doc_p1.modified, p1_modified_before)

        # P2 should be updated to Fulfilled
        self.assertEqual(doc_p2.status, "Fulfilled")
        self.assertEqual(doc_p2.received, date(2025, 7, 1))

        # P3 should be inserted as new
        self.assertEqual(doc_p3.status, "Open")
        self.assertEqual(doc_p3.period_key, "P3")

        self.assertTrue(changed)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_due_date_changes_even_if_status_same_should_update_db_vat_return_record(self, MockClient):
        period_key = "25B8"
        # Initial obligation
        original_due_date = "2026-01-15"
        updated_due_date = "2026-01-20"  # changed due date

        obligation_item_initial = {
            "periodKey": period_key,
            "start": "2025-01-01",
            "end": "2025-12-31",
            "due": original_due_date,
            "status": "O"
        }

        # Insert initial obligation with status "Open" and original due date
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Open",
            "start": "2025-01-01",
            "end": "2025-12-31",
            "due": original_due_date,
            "source_json": frappe.as_json(obligation_item_initial)
        }).insert(ignore_permissions=True)

        docname = f"{self.company}-{period_key}"
        before = frappe.get_doc("MTD VAT Return", docname)
        before_modified = before.modified

        # HMRC returns same status but different due date
        obligation_item_updated = obligation_item_initial.copy()
        obligation_item_updated["due"] = updated_due_date

        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item_updated]
        }

        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        after = frappe.get_doc("MTD VAT Return", docname)
        
        self.assertEqual(after.due, getdate(updated_due_date))      # Should have updated due date
        self.assertNotEqual(after.modified, before_modified)        # Should have different modified timestamp
        self.assertEqual(before.status, after.status)               # Status is same
        self.assertTrue(changed)                                    # Should report that something changed
        self.assertEqual(after.source_json, frappe.as_json(obligation_item_updated))

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.HMRCVATClient")
    def test_sync_obligations_for_company_when_received_date_changes_even_if_status_same_should_update_db_vat_return_record(self, MockClient):
        period_key = "25B9"
        # Initial obligation
        updated_received_date = "2026-01-20"

        obligation_item_initial_without_received_date = {
            "periodKey": period_key,
            "start": "2025-01-01",
            "end": "2025-12-31",
            "due": "2026-01-31",
            "status": "F"
        }

        # Insert initial obligation with status "Open" and without received date
        frappe.get_doc({
            "doctype": "MTD VAT Return",
            "company": self.company,
            "period_key": period_key,
            "status": "Fulfilled",
            "start": "2025-01-01",
            "end": "2025-12-31",
            "due": "2026-01-31",
            "source_json": frappe.as_json(obligation_item_initial_without_received_date)
        }).insert(ignore_permissions=True)

        docname = f"{self.company}-{period_key}"
        before = frappe.get_doc("MTD VAT Return", docname)
        before_modified = before.modified

        # HMRC returns same status but different received date
        obligation_item_updated = obligation_item_initial_without_received_date.copy()
        obligation_item_updated["received"] = updated_received_date

        mock_client = MockClient.return_value
        mock_client.fetch_obligations.return_value = {
            "obligations": [obligation_item_updated]
        }

        changed = sync_obligations_for_company(self.company, date(2025, 1, 1), date(2025, 12, 31))

        after = frappe.get_doc("MTD VAT Return", docname)
        
        self.assertIsNone(before.received)                                  # Before received date was not present
        self.assertEqual(after.received, getdate(updated_received_date))    # Should have updated received date
        self.assertNotEqual(after.modified, before_modified)                # Should have different modified timestamp
        self.assertEqual(before.status, after.status)                       # Status is same
        self.assertTrue(changed)                                            # Should report that something changed
        self.assertEqual(after.source_json, frappe.as_json(obligation_item_updated))
