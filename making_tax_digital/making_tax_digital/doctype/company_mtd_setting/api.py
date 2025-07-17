from typing import Any, Dict, Union
import frappe
from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    BoxKey,
    get_required_box_values
)
    
@frappe.whitelist()
def get_required_boxes():
    return get_required_box_values()

@frappe.whitelist()
def save_box_filters(company, box_key: BoxKey, new_filter: Union[str, Dict[str, Any]]):
    if not company:
        frappe.throw("Company is required.")
    if not box_key:
        frappe.throw("Box is required.")

    doc = frappe.get_doc("Company MTD Setting", company)
    doc.update_filter_without_company_date_box_keys(box_key, new_filter)
    doc.save(ignore_permissions=True)
    return_val = doc.box_settings_json[box_key]["filter"]
    return {"updated": True, "data": return_val}