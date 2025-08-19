from typing import Dict
import frappe
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    BoxKey,
    get_all_box_keys_order_by_box_number,
    get_box_label_with_box_number
)
from making_tax_digital.report_utils.vat.amount_calculator import AmountTotals

def get_summary(box_key: BoxKey, box_amounts: Dict[str, AmountTotals]):
    total = box_amounts.get(box_key) if box_key else None
    total_amount = total.amount if total else 0
    box_label = get_box_label_with_box_number(box_key) if box_key else None
    return [
        {
            "label": f"{box_label}",
            "value": total_amount,
            "datatype": "Currency",
             "currency": "GBP"
        }
    ]

def get_summary_for_mtd_vat_return(mtd_vat_return: str, summary_for_box_key: BoxKey) -> list:
    box_wise_summary = {}
    boxes = get_all_box_keys_order_by_box_number()
    doc = frappe.get_doc("MTD VAT Return", mtd_vat_return)
    for box_key in boxes:
        label = get_box_label_with_box_number(box_key)
        if box_key == "vatDueSales":
            value = doc.vat_due_sales
        elif box_key == "vatDueAcquisitions":
            value = doc.vat_due_acquisitions
        elif box_key == "totalVatDue":
            value = doc.total_vat_due
        elif box_key == "vatReclaimedCurrPeriod":
            value = doc.vat_reclaimed_curr_period
        elif box_key == "netVatDue":
            value = doc.net_vat_due
        elif box_key == "totalValueSalesExVAT":
            value = doc.total_value_sales_ex_vat
        elif box_key == "totalValuePurchasesExVAT":
            value = doc.total_value_purchases_ex_vat
        elif box_key == "totalValueGoodsSuppliedExVAT":
            value = doc.total_value_goods_supplied_ex_vat
        elif box_key == "totalAcquisitionsExVAT":
            value = doc.total_acquisitions_ex_vat

        box_wise_summary[box_key] = {
            "label": f"{label}",
            "value": value,
            "datatype": "Currency",
            "currency": "GBP"
        }

    if summary_for_box_key is not None:
        return [box_wise_summary.get(summary_for_box_key)]
    
    return list(box_wise_summary.values())