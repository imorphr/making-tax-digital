# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import frappe

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import get_box_key_from_box_number
from making_tax_digital.report_utils.vat.amount_calculator import get_box_and_account_level_amounts
from making_tax_digital.report_utils.vat.vat_group_helper import group_data_hierarchically
from making_tax_digital.report_utils.vat.vat_report_data_helper import get_vat_report_columns
from making_tax_digital.report_utils.vat.vat_report_summary_helper import get_summary_for_mtd_vat_return


def execute(filters=None):
    if not filters or not filters.get("mtd_vat_return"):
        return None
    message = None
    columns = get_vat_report_columns(filters)
    data = get_data(filters)
    box_and_account_level_amounts = get_box_and_account_level_amounts(data)
    show_missing_box_groups = filters.get("box_number") == "All"
    doc = frappe.get_doc("MTD VAT Return", filters.get("mtd_vat_return"))
    grouped_data = group_data_hierarchically(data, box_and_account_level_amounts, filters.get("show_line_items"), show_missing_box_groups, {
                                             "totalVatDue": doc.total_vat_due, "netVatDue": doc.net_vat_due})
    summary = get_summary(filters)
    return columns, grouped_data, message, None, summary


def get_data(filters):
    # IMPORTANT:
    # The ORDER BY sequence is critical when rendering data using the DataTable tree view.
    # DataTable does NOT understand parent–child relationships based on data fields.
    # Instead, the tree structure is inferred purely from:
    #   1) the order of records, and
    #   2) the indent value (which is assigned later).
    #
    # For the tree to render correctly, child records MUST immediately follow
    # their corresponding parent records in the result set.
    #
    # Therefore, records must be ordered in the same sequence as the intended
    # tree hierarchy. In this report, the hierarchy is:
    #   Box → Account → GL Entry → Item
    #
    # The ORDER BY clause below must follow this exact hierarchy so that
    # parent and child rows appear together and the DataTable tree behaves correctly.

    query = f"""
        SELECT
            box_key,
            box_number,
            box_description,
            gl_entry,
            posting_date,
            account_type,
            root_type,
            account,
            debit,
            credit,
            amount,
            company,
            voucher_type,
            voucher_subtype,
            voucher_no,
            taxes_and_charges,
            taxes_and_charges_template_type,
            tax_category,
            item_code,
            item_name,
            qty,
            rate,
            item_amount,
            item_tax_template,
            invoice_level_tax_rate,
            item_level_tax_rate,
            tax_rate,
            tax_amount
        FROM `tabMTD VAT Return Entry`
        WHERE 
            docstatus = 1 and mtd_vat_return = %(mtd_vat_return)s {get_conditions(filters)} 
        ORDER BY
            box_number,
            account,
            gl_entry,
            item_code
        """

    data = frappe.db.sql(query, filters, as_dict=True)
    return data


def get_conditions(filters):
    conditions = []

    if filters.get("box_number") and filters.get("box_number") != "All":
        conditions.append("box_number = %(box_number)s")

    conditionStr = "and {}".format(
        " and ".join(conditions)) if conditions else ""
    return conditionStr


def get_summary(filters):
    mtd_vat_return = filters.get("mtd_vat_return")
    box_number = filters.get("box_number")
    box_key = get_box_key_from_box_number(
        box_number) if box_number != "All" else None
    box_wise_summary = get_summary_for_mtd_vat_return(mtd_vat_return, box_key)
    return box_wise_summary
