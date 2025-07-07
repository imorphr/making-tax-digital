from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase, patch
from frappe.utils import now_datetime, add_days, add_to_date

from making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync import (
    sync_obligations_for_all_companies,
    should_sync_obligations,
    get_date_range_for_obligation_sync,
    get_status_from_hmrc_status_code
)

class TestObligationSyncForAllCompanies(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.base_url = "https://test-api.service.hmrc.gov.uk"
        self.obligation_sync_lookback_years = 5
        
    def create_company_and_setting(self, company_name, mtd_connection, last_sync):
        # Create company
        frappe.get_doc({
            "doctype": "Company",
            "company_name": company_name,
            "default_currency": "GBP",
            "country": "United Kingdom"
        }).insert(ignore_permissions=True)

        # Create Connected App if needed
        connection_id = frappe.get_doc({
            "doctype": "Connected App",
            "provider_name": mtd_connection,
            "base_url": self.base_url,
            "grant_type": "authorization_code",
            "client_id": "client-id",
            "client_secret": "client-secret"
        }).insert(ignore_permissions=True)

        # Insert Company MTD Setting
        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company_name,
            "mtd_connection": connection_id,
            "last_obligation_sync": last_sync,
            "obligation_sync_lookback_years": self.obligation_sync_lookback_years
        }).insert(ignore_permissions=True)

    def create_in_memory_mtd_setting_instance(self, last_obligation_sync, obligation_sync_lookback_years=None):
        return frappe._dict({
            "last_obligation_sync": last_obligation_sync,
            "obligation_sync_lookback_years": obligation_sync_lookback_years
        })
    
    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.sync_obligations_for_company")
    def test_sync_obligations_for_all_companies_when_multiple_companies_with_varied_conditions_should_trigger_correct_calls(self, mock_sync_fn):
        self.create_company_and_setting("Company A", "Connection A", add_to_date(now_datetime(), minutes=-10))  # Should be skipped as last sync happened less than 1 hour ago and sync frequency is 1 hour
        self.create_company_and_setting("Company B", "Connection B", last_sync=now_datetime())  # Should be skipped (recent sync)
        self.create_company_and_setting("Company C", "Connection C", last_sync=add_to_date(now_datetime(), minutes=-65))  # Should sync as last sync happened 1 hour ago which is more than the sync frequency of 1 hour

        # Run the function
        sync_obligations_for_all_companies()

        # It should be called only for Company C
        called_args = [call.args[0] for call in mock_sync_fn.call_args_list]
        self.assertIn("Company C", called_args)
        self.assertNotIn("Company A", called_args)
        self.assertNotIn("Company B", called_args)

        #from_date and to_date should be calculated from obligation_sync_lookback_years which is 5 in case of Company C
        colled_args_company_c = next(call.args for call in mock_sync_fn.call_args_list if call.args[0] == "Company C")
        from_date_company_c = colled_args_company_c[1]
        to_date_company_c = colled_args_company_c[2]
        self.assertEqual(colled_args_company_c[0], "Company C")
        self.assertEqual(from_date_company_c, date(now_datetime().year - self.obligation_sync_lookback_years, 1, 1))
        self.assertEqual(to_date_company_c, now_datetime().date())

    def test_should_sync_obligations_when_last_sync_is_none_should_return_true(self):
        setting = self.create_in_memory_mtd_setting_instance(None)
        self.assertTrue(should_sync_obligations(setting))

    def test_should_sync_obligations_when_last_sync_less_than_1hour_should_return_false(self):
        setting = self.create_in_memory_mtd_setting_instance(add_to_date(now_datetime(), minutes=-55), 5)
        self.assertFalse(should_sync_obligations(setting))

    def test_should_sync_obligations_when_last_sync_exceeds_1hour_should_return_true(self):
        setting = self.create_in_memory_mtd_setting_instance(add_to_date(now_datetime(), hours=-2), 5)
        self.assertTrue(should_sync_obligations(setting))

    def test_should_sync_obligations_when_last_sync_at_exactly_1hour_should_return_true(self):
        setting = self.create_in_memory_mtd_setting_instance(add_to_date(now_datetime(), hours=-1), 5)
        self.assertTrue(should_sync_obligations(setting))

    def test_get_date_range_when_setting_is_passed_should_return_correct_range(self):
        today = now_datetime().date()
        setting = self.create_in_memory_mtd_setting_instance(None, 3)
        result = get_date_range_for_obligation_sync("Dummy Co", setting)

        expected_from = date(today.year - 3, 1, 1)
        self.assertEqual(result["from_date"], expected_from)
        self.assertEqual(result["to_date"], today)

    def test_get_date_range_when_years_is_none_should_default_to_two(self):
        today = now_datetime().date()
        setting = self.create_in_memory_mtd_setting_instance(None, None)
        result = get_date_range_for_obligation_sync("Dummy Co", setting)

        expected_from = date(today.year - 2, 1, 1)
        self.assertEqual(result["from_date"], expected_from)
        self.assertEqual(result["to_date"], today)

    def test_get_date_range_when_years_is_zero_should_default_to_two(self):
        today = now_datetime().date()
        setting = self.create_in_memory_mtd_setting_instance(None, 0)
        result = get_date_range_for_obligation_sync("Dummy Co", setting)

        expected_from = date(today.year - 2, 1, 1)
        self.assertEqual(result["from_date"], expected_from)
        self.assertEqual(result["to_date"], today)

    @patch("making_tax_digital.making_tax_digital.doctype.mtd_vat_return.obligation_sync.frappe.get_doc")
    def test_get_date_range_when_setting_is_not_passed_should_fetch_from_db(self, mock_get_doc):
        today = now_datetime().date()
        mock_get_doc.return_value = frappe._dict({"obligation_sync_lookback_years": 4})

        result = get_date_range_for_obligation_sync("Dummy Co")

        expected_from = date(today.year - 4, 1, 1)
        self.assertEqual(result["from_date"], expected_from)
        self.assertEqual(result["to_date"], today)
        mock_get_doc.assert_called_once_with("Company MTD Setting", "Dummy Co")

    def test_get_status_from_hmrc_status_code_when_status_is_F_should_return_fulfilled(self):
        result = get_status_from_hmrc_status_code("F")
        self.assertEqual(result, "Fulfilled")

    def test_get_status_from_hmrc_status_code_when_status_is_O_should_return_open(self):
        result = get_status_from_hmrc_status_code("O")
        self.assertEqual(result, "Open")

    def test_get_status_from_hmrc_status_code_when_status_is_unknown_should_return_open(self):
        result = get_status_from_hmrc_status_code("X")
        self.assertEqual(result, "Open")

    def test_get_status_from_hmrc_status_code_when_status_is_empty_should_return_open(self):
        result = get_status_from_hmrc_status_code("")
        self.assertEqual(result, "Open")

    def test_get_status_from_hmrc_status_code_when_status_is_none_should_return_open(self):
        result = get_status_from_hmrc_status_code(None)
        self.assertEqual(result, "Open")