from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase, patch
from frappe import ValidationError
from frappe.utils import add_to_date, get_datetime, now_datetime

from making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_general_settings import get_obligation_sync_settings
from making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync import (
    get_date_range_for_obligation_sync,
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
        connection_doc = frappe.get_doc({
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
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_doc.name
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

    def test_sync_obligations_for_all_companies_when_no_company_mtd_settings_then_throw_error(self):
        # Ensure no Company MTD Setting records exist
        frappe.db.delete("Company MTD Setting")
        frappe.db.delete("Connected App")

        with self.assertRaises(ValidationError) as context:
            sync_obligations_for_all_companies()

        self.assertIn("Could not find MTD settings for any company.", str(context.exception))
        self.assertIn("Company MTD Setting", str(context.exception))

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

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligations_for_company")
    def test_sync_obligations_for_all_companies_when_some_companies_missing_mtd_settings_then_return_those_companies_in_response(self, mock_sync_fn):
        configured_company = "Company EE 1a984c96"
        missing_company = "Company FF 1a984c96"
        self.create_company_and_setting(configured_company, f"Conn {configured_company}")

        frappe.db.sql("""
            INSERT INTO `tabCompany` (name, company_name, default_currency, country, creation, modified)
            VALUES (%s, %s, %s, %s, NOW(), NOW())
        """, (missing_company, missing_company, "GBP", "United Kingdom"))

        result = sync_obligations_for_all_companies()

        self.assertEqual(result["message"], "Sync completed successfully.")
        self.assertIn("company_without_mtd_setting", result)
        self.assertIn(missing_company, result["company_without_mtd_setting"])
        self.assertNotIn(configured_company, result["company_without_mtd_setting"])
