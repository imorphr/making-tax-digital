# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

# import frappe

from frappe.utils import flt
from frappe import _

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import get_box_label_with_box_number
from making_tax_digital.making_tax_digital.report.mtd_box_setting_report.vat_report_utils import (
    get_columns_for_box_setting_report,
    get_data, get_summary
)

def execute(filters=None):
    box_key = filters.get("box_key")
    columns = get_columns_for_box_setting_report(filters)
    data = get_data(box_key, filters)
    summary = [get_summary(box_key, data)]
    box_label = get_box_label_with_box_number(box_key) if box_key else None
    return columns, data, box_label, None, summary