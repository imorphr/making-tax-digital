# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

# import frappe


from making_tax_digital.making_tax_digital.report.tax_ledger.vat_report_utils import get_columns_for_box_setting_report, get_data, get_summary, get_vat_return_data


def execute(filters=None):
	columns = get_columns_for_box_setting_report(filters)
	report_data_and_summary = get_vat_return_data(filters)
	data = report_data_and_summary.get("data", [])
	summary = report_data_and_summary.get("summary", [])
	return columns, data, None, None, summary
