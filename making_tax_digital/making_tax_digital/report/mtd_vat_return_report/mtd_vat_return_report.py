# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import frappe

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import get_box_label_with_box_number, get_box_number, get_all_box_keys
from making_tax_digital.making_tax_digital.report.mtd_box_setting_report.vat_report_utils import get_columns_for_vat_return_report


def execute(filters=None):
    if not filters or not filters.get("mtd_vat_return"):
        return None
    message = None
    columns = get_columns_for_vat_return_report(filters)
    data = get_data(filters)
    summary = get_summary(filters)
    return columns, data, message, None, summary


def get_data(filters):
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
            gl_entry_amount,
            company,
            voucher_type,
            voucher_subtype,
            voucher_no,
            taxes_and_charges,
            tax_category,
            item_code,
            item_name,
            qty,
            rate,
            amount,
            item_tax_template,
            invoice_level_tax_rate,
            item_level_tax_rate,
            tax_rate,
            tax_amount
        FROM `tabMTD VAT Return Entry`
        WHERE docstatus = 1 and mtd_vat_return = %(mtd_vat_return)s {get_conditions(filters)} 
        ORDER BY box_number, gl_entry, item_code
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
    doc = frappe.get_doc("MTD VAT Return", mtd_vat_return)
    box_wise_summary = _prepare_box_wise_summary(doc)
    if filters.get("box_number") != "All":
        return [box_wise_summary.get(filters.get("box_number"))]
    return list(box_wise_summary.values())


def _prepare_box_wise_summary(mtd_vat_return):
    box_wise_summary = {}
    boxes = get_all_box_keys()
    for box_key in boxes:
        label = get_box_label_with_box_number(box_key)
        box_number = get_box_number(box_key)
        if box_key == "vatDueSales":
            value = mtd_vat_return.vat_due_sales
        elif box_key == "vatDueAcquisitions":
            value = mtd_vat_return.vat_due_acquisitions
        elif box_key == "totalVatDue":
            value = mtd_vat_return.total_vat_due
        elif box_key == "vatReclaimedCurrPeriod":
            value = mtd_vat_return.vat_reclaimed_curr_period
        elif box_key == "netVatDue":
            value = mtd_vat_return.net_vat_due
        elif box_key == "totalValueSalesExVAT":
            value = mtd_vat_return.total_value_sales_ex_vat
        elif box_key == "totalValuePurchasesExVAT":
            value = mtd_vat_return.total_value_purchases_ex_vat
        elif box_key == "totalValueGoodsSuppliedExVAT":
            value = mtd_vat_return.total_value_goods_supplied_ex_vat
        elif box_key == "totalAcquisitionsExVAT":
            value = mtd_vat_return.total_acquisitions_ex_vat

        box_wise_summary[box_number] = {
            "label": f"{label}",
            "value": value,
            "datatype": "Currency",
            "currency": "GBP"
        }
    return box_wise_summary
