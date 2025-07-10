# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

# import frappe

from frappe.utils import flt
from frappe import _
from making_tax_digital.making_tax_digital.report.tax_ledger.vat_report_utils import (
    get_columns_for_box_setting_report,
    get_data, get_summary
)

def execute(filters=None):
    box = filters.get("box_key")
    columns = get_columns_for_box_setting_report(filters)
    data = get_data(box, filters)
    summary = [get_summary(box, data)]
    return columns, data, None, None, summary