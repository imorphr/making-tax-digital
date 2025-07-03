# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.api import get_required_box_values

class CompanyMTDSetting(Document):
    def before_validate(self):
        # Populate only if not set and the document is new
        if self.is_new() and not self.box_settings:
            self.populate_default_box_settings()
            
    def validate(self):
        self.ensure_single_settings_per_company()
        self.ensure_unique_mtd_connection()
        self.ensure_box_settings_exists()

    def ensure_single_settings_per_company(self):
        # Check if another settings document exists for this company
        if self.company:
            existing = frappe.db.exists(
                            "Company MTD Setting",
                            {"company": self.company, "name": ["!=", self.name]}
                        )
        if existing:
            frappe.throw(
                ("Settings for company '{0}' already exist. Only one settings document is allowed per company.").format(self.company)
            )

    def ensure_unique_mtd_connection(self):
        # Check if the same mtd_connection is used in another company
        if self.mtd_connection:
            existing = frappe.db.exists(
                "Company MTD Setting",
                {"mtd_connection": self.mtd_connection, "name": ["!=", self.name]}
            )
            if existing:
                frappe.throw(
                    ("The MTD Connection '{0}' is already assigned to another company. Each MTD Connection must be unique per company.").format(self.mtd_connection)
                )

    def ensure_box_settings_exists(self):
        required_boxes = set(get_required_box_values())
        present_boxes = {row.box for row in self.box_settings}
        missing = required_boxes - present_boxes

        if missing:
            frappe.throw(
                f"Missing VAT Box Filters for box numbers: {', '.join(sorted(missing))}"
            )

    def ensure_filter_exists_for_each_box(self):
        for row in self.box_settings:
            if not row.box:
                frappe.throw("Box number is required for each box setting.")
            if not row.filter:
                frappe.throw(f"Filter is required for box number {row.box}.")


    def get_box_settings_as_dictionary(self):
        setting_list = self.box_settings if self.box_settings else []
        result = {item.box: item for item in setting_list}
        return result
    
    def get_box_setting(self, box):
        return self.get_box_settings_as_dictionary().get(box)
    
    def populate_default_box_settings(self):
        self.box_settings = []
        for box in get_required_box_values():
            self.append("box_settings", {"box": box})

    
