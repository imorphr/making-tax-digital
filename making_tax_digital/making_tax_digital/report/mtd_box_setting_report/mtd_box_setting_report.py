# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

# import frappe

from frappe import _

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import get_box_label_with_box_number
from making_tax_digital.report_utils.vat.amount_calculator import get_box_and_account_level_amounts
from making_tax_digital.report_utils.vat.vat_report_data_helper import get_data, get_vat_report_columns
from making_tax_digital.report_utils.vat.vat_group_helper import group_data_hierarchically
from making_tax_digital.report_utils.vat.vat_report_summary_helper import get_summary

def execute(filters=None):
    box_key = filters.get("box_key")
    columns = get_vat_report_columns(filters)
    data = get_data(box_key, filters)
    box_and_account_level_amounts = get_box_and_account_level_amounts(data)
    grouped_data = group_data_hierarchically(data, box_and_account_level_amounts, filters.get("show_line_items"), 0, None)
    summary = get_summary(box_key, box_and_account_level_amounts.box_amounts)
    message = get_box_label_with_box_number(box_key) if box_key else None
    return columns, grouped_data, message, None, summary