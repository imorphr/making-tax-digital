# Copyright (c) 2025, Vimal Patel and Contributors
# See license.txt

import uuid

import frappe
from frappe.tests.utils import FrappeTestCase, patch

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    BoxKeyEnum,
    init_box_settings,
)
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.api import (
    save_box_filters,
)
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.company_mtd_setting import (
    CompanyMTDSetting,
)


class TestCompanyMTDSetting(FrappeTestCase):
    def create_company_and_mtd_connection(self):
        unique_id = str(uuid.uuid4())
        company = f"Test Company MTD Setting {unique_id}"
        connection_name = f"Test MTD Connection {unique_id}"

        frappe.db.sql("""
            INSERT INTO `tabCompany` (name, company_name, default_currency, country, creation, modified)
            VALUES (%s, %s, %s, %s, NOW(), NOW())
        """, (company, company, "GBP", "United Kingdom"))

        connection_doc = frappe.get_doc({
            "doctype": "Connected App",
            "provider_name": connection_name,
            "base_url": "https://test.uk",
            "grant_type": "authorization_code",
            "client_id": "client-id",
            "client_secret": "client-secret"
        }).insert(ignore_permissions=True)

        return company, connection_doc.name

    def test_when_new_doc_is_saved_and_box_settings_are_empty_then_default_box_settings_are_populated(self):
        company, connection_name = self.create_company_and_mtd_connection()

        doc = frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company,
            "mtd_connection": connection_name,
            "vat_scheme": "Annual Accounting",
            "box_settings_json": None
        })

        doc.insert(ignore_permissions=True)

        saved_doc = frappe.get_doc("Company MTD Setting", company)
        self.assertEqual(frappe.parse_json(saved_doc.box_settings_json), init_box_settings())

    def test_when_existing_doc_is_saved_and_box_settings_already_exist_then_they_are_not_overwritten(self):
        company, connection_name = self.create_company_and_mtd_connection()
        existing_settings = init_box_settings()
        existing_settings[BoxKeyEnum.VAT_DUE_SALES.value]["filter"] = {
            "account_type": "Tax"
        }

        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": existing_settings
        }).insert(ignore_permissions=True)

        doc = frappe.get_doc("Company MTD Setting", company)
        doc.vat_scheme = "Retail"

        doc.save(ignore_permissions=True)

        self.assertEqual(frappe.parse_json(doc.box_settings_json), existing_settings)

    def test_when_saving_with_mtd_connection_used_by_another_company_then_validation_error_is_raised(self):
        company_1, connection_name = self.create_company_and_mtd_connection()
        company_2, _ = self.create_company_and_mtd_connection()

        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company_1,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": init_box_settings()
        }).insert(ignore_permissions=True)

        doc = frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company_2,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": init_box_settings()
        })

        with self.assertRaises(frappe.ValidationError) as context:
            doc.save()

        self.assertIn(f"The MTD Connection '{connection_name}' is already assigned to another company. Each MTD Connection must be unique per company.", str(context.exception))

    def test_when_saving_with_box_settings_missing_required_keys_then_validation_error_is_raised(self):
        company, connection_name = self.create_company_and_mtd_connection()
        invalid_settings = init_box_settings()
        invalid_settings.pop(BoxKeyEnum.VAT_DUE_SALES.value)

        doc = frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": invalid_settings
        })

        with self.assertRaises(frappe.ValidationError) as context:
            doc.save()

        self.assertIn("Missing box settings for keys: vatDueSales", str(context.exception))

    def test_when_document_is_saved_then_box_settings_html_is_synced_from_json(self):
        company, connection_name = self.create_company_and_mtd_connection()
        settings = init_box_settings()
        settings[BoxKeyEnum.VAT_DUE_SALES.value]["filter"] = {
            "account_type": "Tax"
        }

        doc = frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": settings
        })
        doc.save(ignore_permissions=True)

        saved_doc = frappe.get_doc("Company MTD Setting", company)
        self.assertTrue(bool(saved_doc.box_settings_html))
        self.assertIn("Account Type", saved_doc.box_settings_html)
        self.assertIn("Tax", saved_doc.box_settings_html)

    def test_when_mtd_connection_is_blank_then_database_is_not_queried_for_uniqueness(self):
        doc = frappe.new_doc("Company MTD Setting")
        doc.mtd_connection = None

        with patch("making_tax_digital.making_tax_digital.doctype.company_mtd_setting.company_mtd_setting.frappe.db.exists") as mock_exists:
            doc.ensure_unique_mtd_connection()

        mock_exists.assert_not_called()

    def test_when_fetching_box_filter_settings_for_valid_company_then_saved_box_settings_are_returned(self):
        company, connection_name = self.create_company_and_mtd_connection()
        expected_settings = init_box_settings()
        expected_settings[BoxKeyEnum.VAT_DUE_SALES.value]["filter"] = {"account_type": "Tax"}
        expected_settings[BoxKeyEnum.VAT_RECLAIMED_CURR_PERIOD.value]["filter"] = {"account_type": "Tax"}
        expected_settings[BoxKeyEnum.TOTAL_VALUE_SALES_EX_VAT.value]["filter"] = {"account_type": "Income"}
        expected_settings[BoxKeyEnum.TOTAL_VALUE_PURCHASES_EX_VAT.value]["filter"] = {"account_type": "Expense"}

        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": expected_settings
        }).insert(ignore_permissions=True)

        result = CompanyMTDSetting.get_box_filter_settings(company)

        self.assertEqual(result, expected_settings)

    def test_when_fetching_box_filter_settings_without_company_then_validation_error_is_raised(self):
        with self.assertRaises(frappe.ValidationError) as context:
            CompanyMTDSetting.get_box_filter_settings("")
        
        self.assertIn("Company must be specified to get box settings.", str(context.exception))

    def test_when_fetching_box_filter_settings_for_missing_company_then_does_not_exist_error_is_raised(self):
        with self.assertRaises(frappe.DoesNotExistError) as context:
            CompanyMTDSetting.get_box_filter_settings("_Missing Company Settings_")

        self.assertIn("Company MTD Setting _Missing Company Settings_ not found", str(context.exception))

    def test_when_saving_box_filters_then_runtime_and_unknown_keys_are_not_saved(self):
        company, connection_name = self.create_company_and_mtd_connection()
        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": init_box_settings()
        }).insert(ignore_permissions=True)

        save_box_filters(
            company,
            BoxKeyEnum.VAT_DUE_SALES.value,
            {
                "account_type": "Tax",
                "company": company,             # Company filter will not be saved as company is always known at the point of using filter
                "from_date": "2025-01-01",      # from_date filter will not be saved as date will be taken according to tax period
                "to_date": "2025-01-31",        # to_date filter will not be saved as date will be taken according to tax period
                "unexpected_key": "should not be saved"  #Unknown filter keys which are not whitelisted, will not be saved
            }
        )

        saved_doc = frappe.get_doc("Company MTD Setting", company)
        saved_settings = frappe.parse_json(saved_doc.box_settings_json)
        self.assertEqual(
            saved_settings[BoxKeyEnum.VAT_DUE_SALES.value]["filter"],
            {"account_type": "Tax"} # Filter after removing company, date and unknown keys
        )

    def test_sync_box_settings_html_from_json_when_box_settings_exist_should_render_html(self):
        doc = frappe.new_doc("Company MTD Setting")
        settings = init_box_settings()
        settings[BoxKeyEnum.VAT_DUE_SALES.value]["filter"] = {
            "account_type": "Tax"
        }
        doc.box_settings_json = settings

        doc.sync_box_settings_html_from_json()

        self.assertTrue(bool(doc.box_settings_html))
        self.assertIn("VAT Due Sales", doc.box_settings_html)
        self.assertIn("Account Type", doc.box_settings_html)
        self.assertIn("Tax", doc.box_settings_html)

    def test_sync_box_settings_html_from_json_when_box_settings_are_empty_should_not_render_html(self):
        doc = frappe.new_doc("Company MTD Setting")
        doc.box_settings_json = None

        doc.sync_box_settings_html_from_json()

        self.assertFalse(doc.box_settings_html)
