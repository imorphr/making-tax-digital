# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

from making_tax_digital.making_tax_digital.report.tax_ledger.vat_report_utils import get_columns_for_vat_return_report, get_vat_return_data_and_summary

def execute(filters=None):
    columns = get_columns_for_vat_return_report(filters)
    data_and_summary = get_vat_return_data_and_summary(filters)
    data = data_and_summary.get("data", [])
    summary = data_and_summary.get("summary", {})

    # data_list = []
    # for key in sorted(data):
    # 	data_list.extend(data[key])

    summary_list = []
    for key in sorted(summary):
        summary_list.append(summary[key])
        
    return columns, data, None, None, summary_list