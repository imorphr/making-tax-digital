from datetime import date
from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase, patch
from frappe.utils import add_to_date, get_datetime, now_datetime

from making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_general_settings import get_obligation_sync_settings
from making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync import (
    get_date_range_for_obligation_sync,
    get_obligation_status_from_hmrc_status,
    should_sync_obligations,
    sync_obligations_for_all_companies
)

class TestObligationSyncForAllCompanies(FrappeTestCase):
    def create_mtd_general_setting(self, obligation_last_sync, obligation_sync_lookback_years, show_sync_warning_after_days):
        frappe.db.set_single_value("MTD General Settings", "obligation_last_sync", obligation_last_sync)
        frappe.db.set_single_value("MTD General Settings", "obligation_sync_lookback_years", obligation_sync_lookback_years)
        frappe.db.set_single_value("MTD General Settings", "show_sync_warning_after_days", show_sync_warning_after_days)
        return get_obligation_sync_settings()
    
    def create_company_and_setting(self, company_name, mtd_connection):
        self.create_mtd_general_setting(None, None, None)

        # Insert Company directly via SQL to avoid side effects
        frappe.db.sql("""
            INSERT INTO `tabCompany` (name, company_name, default_currency, country, creation, modified)
            VALUES (%s, %s, %s, %s, NOW(), NOW())
        """, (company_name, company_name, "GBP", "United Kingdom"))

        # Create Connected App if needed
        connection_id = frappe.get_doc({
            "doctype": "Connected App",
            "provider_name": mtd_connection,
            "base_url": "https://test.uk",
            "grant_type": "authorization_code",
            "client_id": "client-id",
            "client_secret": "client-secret"
        }).insert(ignore_permissions=True)

        # Insert Company MTD Setting
        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company_name,
            "mtd_connection": connection_id
        }).insert(ignore_permissions=True)

    def test_should_sync_obligations_when_last_sync_is_none_should_return_true(self):
        self.create_mtd_general_setting(None, 2, 1)
        self.assertTrue(should_sync_obligations().get("should_sync"))

    def test_should_sync_obligations_when_last_sync_and_current_time_difference_exceeds_or_equals_warning_days_should_return_true(self):
        self.create_mtd_general_setting(add_to_date(now_datetime(), days=-3), 2, 2) # Sync happened 3 days ago but warning setting is 2 days
        should_sync_result_1 = should_sync_obligations().get("should_sync")
        self.assertTrue(should_sync_result_1)                                       # True - should sync

        self.create_mtd_general_setting(add_to_date(now_datetime(), days=-2), 2, 2) # Sync happened 2 days ago and warning setting is 2 days
        should_sync_result_2 = should_sync_obligations().get("should_sync")
        self.assertTrue(should_sync_result_2)                                       # True - should sync

    def test_should_sync_obligations_when_last_sync_and_current_time_difference_less_than_warning_days_should_return_false(self):
        self.create_mtd_general_setting(add_to_date(now_datetime(), days=-3), 2, 5) # Sync happened 3 days ago but warning setting is 5 days
        self.assertFalse(should_sync_obligations().get("should_sync"))               # False - should not sync

    def test_get_date_range_when_setting_is_passed_should_return_correct_range(self):
        today = now_datetime().date()
        setting = self.create_mtd_general_setting(None, 3,None)
        result = get_date_range_for_obligation_sync(setting)

        expected_from = date(today.year - 3, 1, 1)
        self.assertEqual(result["from_date"], expected_from)
        self.assertEqual(result["to_date"], today)

    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_f_should_return_fulfilled(self):
        doc = SimpleNamespace(status="Return Prepared")
        result = get_obligation_status_from_hmrc_status(doc, "F")
        self.assertEqual(result, "Fulfilled")

    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_o_and_doc_status_is_return_prepared_should_return_return_prepared(self):
        doc = SimpleNamespace(status="Return Prepared")
        result = get_obligation_status_from_hmrc_status(doc, "O")
        self.assertEqual(result, "Return Prepared")

    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_o_and_doc_status_is_sent_to_hmrc_should_return_sent_to_hmrc(self):
        doc = SimpleNamespace(status="Sent To HMRC")
        result = get_obligation_status_from_hmrc_status(doc, "O")
        self.assertEqual(result, "Sent To HMRC")

    def test_get_obligation_status_from_hmrc_status_when_hmrc_status_is_o_and_doc_status_is_none_should_return_open(self):
        doc = SimpleNamespace(status=None)
        result = get_obligation_status_from_hmrc_status(doc, "O")
        self.assertEqual(result, "Open")

    def test_get_obligation_status_from_hmrc_status_when_doc_is_none_and_hmrc_status_is_o_should_return_open(self):
        result = get_obligation_status_from_hmrc_status(None, "O")
        self.assertEqual(result, "Open")

    def test_get_obligation_status_from_hmrc_status_when_doc_is_none_and_hmrc_status_is_f_should_return_fulfilled(self):
        result = get_obligation_status_from_hmrc_status(None, "F")
        self.assertEqual(result, "Fulfilled")

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligations_for_company")
    def test_sync_obligations_for_all_companies_when_multiple_companies_should_call_child_method_for_each_company(self, mock_sync_fn):
        company_names = ["Company AA 1a984c96", "Company BB 1a984c96", "Company CC 1a984c96"]
        for name in company_names:
            self.create_company_and_setting(name, f"Conn {name}")

        sync_obligations_for_all_companies()

        # It should be called for all companies which has company mtd setting
        called_args = [call.args[0] for call in mock_sync_fn.call_args_list]
        for name in company_names:
            self.assertIn(name, called_args)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligations_for_company")
    def test_sync_obligations_for_all_companies_when_no_company_mtd_settings_should_not_call_sync(self, mock_sync_fn):
        # Ensure no Company MTD Setting records exist
        frappe.db.delete("Company MTD Setting")
        frappe.db.delete("Connected App")

        sync_obligations_for_all_companies()

        # Ensure the sync function was NOT called
        mock_sync_fn.assert_not_called()

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligations_for_company")
    def test_sync_obligations_for_all_companies_when_called_successfully_should_update_last_obligation_sync_timestamp(self, mock_sync_fn):
        company_names = ["Company DD 1a984c96"]
        for name in company_names:
            self.create_company_and_setting(name, f"Conn {name}")

        # Record time before sync
        before_sync = now_datetime()

        sync_obligations_for_all_companies()

        # Fetch updated setting
        updated_setting = get_obligation_sync_settings()

        self.assertIsNotNone(updated_setting["obligation_last_sync"])
        self.assertGreaterEqual(get_datetime(updated_setting["obligation_last_sync"]), before_sync)