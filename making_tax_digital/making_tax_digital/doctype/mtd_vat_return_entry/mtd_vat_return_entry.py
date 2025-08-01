# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import uuid
import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime


class MTDVATReturnEntry(Document):
    @classmethod
    def insert_return_entries(cls, parent_mtd_vat_return, entries):
        if not entries:
            return

        fields = cls.get_fields()
        rows_to_insert = []
        current_time = now_datetime()
        row_index = 0

        for row in entries:
            row_index += 1
            name = f"{parent_mtd_vat_return}-{row.get('box_number')}-{row_index}"
            rows_to_insert.append(
                (
                    name,
                    current_time,
                    current_time,
                    frappe.session.user,
                    frappe.session.user,
                    parent_mtd_vat_return,
                    1,                  # docstatus 1 - submitted
                    row.get("box_key"),
                    row.get("box_number"),
                    row.get("box_description"),
                    row.get("gl_entry"),
                    row.get("posting_date"),
                    row.get("account_type"),
                    row.get("root_type"),
                    row.get("account"),
                    row.get("debit") or 0,
                    row.get("credit") or 0,
                    row.get("gl_entry_amount") or 0,
                    row.get("company"),
                    row.get("voucher_type"),
                    row.get("voucher_subtype"),
                    row.get("voucher_no"),
                    row.get("taxes_and_charges_template_type"),
                    row.get("taxes_and_charges"),
                    row.get("tax_category"),
                    row.get("item_code"),
                    row.get("item_name"),
                    row.get("qty") or 0,
                    row.get("rate") or 0,
                    row.get("amount") or 0,
                    row.get("item_tax_template"),
                    row.get("invoice_level_tax_rate") or 0,
                    row.get("item_level_tax_rate") or 0,
                    row.get("tax_rate") or 0,
                    row.get("tax_amount") or 0
                )
            )

        if len(rows_to_insert) > 0:
            frappe.db.bulk_insert(
                "MTD VAT Return Entry", fields=fields, values=rows_to_insert)

    @classmethod
    def delete_return_entries(cls, parent_mtd_vat_return):
        # Delete existing MTD VAT Return Entries for this return
        frappe.db.delete("MTD VAT Return Entry", {
                         "mtd_vat_return": parent_mtd_vat_return})

    # TODO: Figure out, how to make sure that field names being returned from here are consistent with
    # the fields defined in the MTD VAT Return Entry DocType.
    @classmethod
    def get_fields(cls):
        return [
            "name",
            "creation",
            "modified",
            "modified_by",
            "owner",
            "mtd_vat_return",
            "docstatus",
            "box_key",
            "box_number",
            "box_description",
            "gl_entry",
            "posting_date",
            "account_type",
            "root_type",
            "account",
            "debit",
            "credit",
            "gl_entry_amount",
            "company",
            "voucher_type",
            "voucher_subtype",
            "voucher_no",
            "taxes_and_charges_template_type",
            "taxes_and_charges",
            "tax_category",
            "item_code",
            "item_name",
            "qty",
            "rate",
            "amount",
            "item_tax_template",
            "invoice_level_tax_rate",
            "item_level_tax_rate",
            "tax_rate",
            "tax_amount"
        ]
