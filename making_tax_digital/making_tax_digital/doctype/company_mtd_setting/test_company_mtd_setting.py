# Copyright (c) 2025, Vimal Patel and Contributors
# See license.txt

import uuid

import frappe
from frappe.tests.utils import FrappeTestCase, patch

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    BoxKeyEnum,
    init_box_settings,
)
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.company_mtd_setting import (
    CompanyMTDSetting,
)


class TestCompanyMTDSetting(FrappeTestCase):
    def create_company_and_connection(self):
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

    def test_before_validate_when_doc_is_new_and_box_settings_are_empty_should_populate_default_box_settings(self):
        doc = frappe.new_doc("Company MTD Setting")
        doc.company = "_Test Company"
        doc.mtd_connection = "_Test Connection"
        doc.vat_scheme = "Annual Accounting"
        doc.box_settings_json = None

        doc.before_validate()

        self.assertEqual(doc.box_settings_json, init_box_settings())

    def test_before_validate_when_box_settings_already_exist_should_not_overwrite_them(self):
        company, connection_name = self.create_company_and_connection()
        existing_settings = init_box_settings()
        existing_settings[BoxKeyEnum.VAT_DUE_SALES.value]["filter"] = {
            "account_type": "Tax"
        }

        # Persist the document first so we exercise before_validate on an existing record.
        frappe.get_doc({
            "doctype": "Company MTD Setting",
            "company": company,
            "vat_scheme": "Annual Accounting",
            "mtd_connection": connection_name,
            "box_settings_json": existing_settings
        }).insert(ignore_permissions=True)

        # Reload from DB so the document is no longer treated as newly created.
        doc = frappe.get_doc("Company MTD Setting", company)

        doc.before_validate()

        self.assertEqual(frappe.parse_json(doc.box_settings_json), existing_settings)

    def test_validate_when_mtd_connection_is_used_by_another_company_should_raise_validation_error(self):
        company_1, connection_name = self.create_company_and_connection()
        company_2, _ = self.create_company_and_connection()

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

    def test_validate_when_box_settings_are_missing_required_keys_should_raise_validation_error(self):
        company, connection_name = self.create_company_and_connection()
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

    def test_before_save_when_document_is_saved_should_sync_box_settings_html_from_json(self):
        company, connection_name = self.create_company_and_connection()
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

    def test_ensure_unique_mtd_connection_when_connection_is_blank_should_not_query_database(self):
        doc = frappe.new_doc("Company MTD Setting")
        doc.mtd_connection = None

        with patch("making_tax_digital.making_tax_digital.doctype.company_mtd_setting.company_mtd_setting.frappe.db.exists") as mock_exists:
            doc.ensure_unique_mtd_connection()

        mock_exists.assert_not_called()

    def test_get_box_filter_settings_when_company_is_valid_should_validate_and_return_box_settings(self):
        company, connection_name = self.create_company_and_connection()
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

    def test_get_box_filter_settings_when_company_is_missing_should_raise_validation_error(self):
        with self.assertRaises(frappe.ValidationError) as context:
            CompanyMTDSetting.get_box_filter_settings("")
        
        self.assertIn("Company must be specified to get box settings.", str(context.exception))

    def test_get_box_filter_settings_when_doc_is_not_found_should_raise_does_not_exist_error(self):
        with self.assertRaises(frappe.DoesNotExistError) as context:
            CompanyMTDSetting.get_box_filter_settings("_Missing Company Settings_")

        self.assertIn("Company MTD Setting _Missing Company Settings_ not found", str(context.exception))

    def test_update_filter_without_company_date_box_keys_when_called_should_update_box_settings_json(self):
        doc = frappe.new_doc("Company MTD Setting")
        original_settings = init_box_settings()
        doc.box_settings_json = original_settings

        # Include runtime-only and unexpected keys to verify they are not persisted.
        doc.update_filter_without_company_date_box_keys(
            BoxKeyEnum.VAT_DUE_SALES.value,
            {
                "account_type": "Tax",
                "company": "_Test Company",
                "from_date": "2025-01-01",
                "to_date": "2025-01-31",
                "unexpected_key": "should not be saved"
            }
        )

        # Only whitelisted filter keys should remain in saved settings.
        self.assertEqual(
            doc.box_settings_json[BoxKeyEnum.VAT_DUE_SALES.value]["filter"],
            {"account_type": "Tax"}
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
