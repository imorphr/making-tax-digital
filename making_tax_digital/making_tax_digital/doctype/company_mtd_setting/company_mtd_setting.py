# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

from typing import Any, Dict, Union
import frappe
from frappe.model.document import Document
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    BoxKey,
    clone_box_settings,
    ensure_all_box_settings_exist,
    ensure_filter_exists_for_each_box,
    get_box_setting,
    init_box_settings,
    render_settings_with_template,
    update_filter_without_company_date_box_keys
)


class CompanyMTDSetting(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        box_settings_html: DF.TextEditor | None
        box_settings_json: DF.JSON | None
        company: DF.Link
        mtd_connection: DF.Link
    # end: auto-generated types
    @classmethod
    def get_box_filter_settings(cls, company: str) -> Dict[str, Any]:
        """
        Returns the box filter settings for the given company.
        If no settings exist, returns an empty dictionary.
        """
        if not company:
            frappe.throw("Company must be specified to get box settings.")

        doc = frappe.get_doc("Company MTD Setting", company)
        if not doc:
            frappe.throw(f"No MTD settings found for company '{company}'.")

        doc.validate()
        doc.ensure_filter_exists_for_each_box()
        return doc.get_box_settings_as_dictionary()

    def before_validate(self):
        # Populate only if not set and the document is new
        if self.is_new() and not self.box_settings_json:
            self.populate_default_box_settings()

    def validate(self):
        # self.ensure_single_settings_per_company()
        self.ensure_unique_mtd_connection()
        self.ensure_box_settings_exists()

    def before_save(self):
        # Make box settings HTML field in sync with box settings json
        self.sync_box_settings_html_from_json()

    # def ensure_single_settings_per_company(self):
    #     # Check if another settings document exists for this company
    #     if self.company:
    #         existing = frappe.db.exists(
    #             "Company MTD Setting",
    #             {"company": self.company,
    #              "name": ["!=", self.name]}
    #         )
    #     if existing:
    #         frappe.throw(
    #             ("Settings for company '{0}' already exist. Only one settings document is allowed per company.").format(
    #                 self.company)
    #         )

    def ensure_unique_mtd_connection(self):
        # Check if the same mtd_connection is used in another company
        if self.mtd_connection:
            existing = frappe.db.exists(
                "Company MTD Setting",
                {"mtd_connection": self.mtd_connection,
                    "name": ["!=", self.name]}
            )
            if existing:
                frappe.throw(
                    ("The MTD Connection '{0}' is already assigned to another company. Each MTD Connection must be unique per company.").format(
                        self.mtd_connection)
                )

    def ensure_box_settings_exists(self):
        ensure_all_box_settings_exist(self.box_settings_json)

    def ensure_filter_exists_for_each_box(self):
        ensure_filter_exists_for_each_box(self.box_settings_json)

    def get_box_settings_as_dictionary(self):
        return clone_box_settings(self.box_settings_json)

    def get_box_setting(self, key: BoxKey):
        return get_box_setting(self.box_settings_json, key)

    def populate_default_box_settings(self):
        self.box_settings_json = init_box_settings()

    def update_filter_without_company_date_box_keys(self, key: BoxKey, new_filter: Union[str, Dict[str, Any]]):
        updated_settings = update_filter_without_company_date_box_keys(
            self.box_settings_json, key, new_filter)
        self.box_settings_json = updated_settings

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
            self.box_settings_json)
