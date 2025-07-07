import json
from enum import Enum
import frappe

class VATBoxes(str, Enum):
    BOX_1 = "Box 1"
    BOX_2 = "Box 2"
    BOX_3 = "Box 3"
    BOX_4 = "Box 4"
    BOX_5 = "Box 5"
    BOX_6 = "Box 6"
    BOX_7 = "Box 7"
    BOX_8 = "Box 8"
    BOX_9 = "Box 9"
    
@frappe.whitelist()
def get_required_boxes():
    return get_required_box_values()

@frappe.whitelist()
def save_box_filters(company, box, serialized_filter_json):
    if not company:
        frappe.throw("Company is required.")
    if not box:
        frappe.throw("Box is required.")

    # Remove from_date and to_date from the serialized_filter_json because dates are not going to be the same as they were at the time of saving the filters
    serialized_filter_json = remove_date_filters_before_saving(serialized_filter_json)

    doc = frappe.get_doc("Company MTD Setting", {"company": company})
    found = False
    for row in doc.box_settings:
        if row.box == box:
            row.filter = serialized_filter_json
            found = True
            break

    if not found:
        frappe.throw(f"Box number {box} not found in Company MTD Setting for {company}.")

    doc.save(ignore_permissions=True)
    frappe.db.commit()
    return {"status": "success"}

def get_required_box_values():
    boxes = {VATBoxes.BOX_1.value, VATBoxes.BOX_2.value, VATBoxes.BOX_4.value, VATBoxes.BOX_6.value, VATBoxes.BOX_7.value, VATBoxes.BOX_8.value, VATBoxes.BOX_9.value}
    return sorted(boxes)

def remove_date_filters_before_saving(serialized_filter_json: str) -> str:
    return remove_keys_from_json_string(serialized_filter_json, ["from_date", "to_date"])

def remove_keys_from_json_string(json_str: str, keys_to_remove: list) -> str:
    """
    Removes specified keys from a JSON string and returns the updated JSON string.

    :param json_str: The input JSON as a string.
    :param keys_to_remove: List of keys to remove (top-level only).
    :return: JSON string with specified keys removed.
    """
    data = json.loads(json_str)
    cleaned_data = {k: v for k, v in data.items() if k not in keys_to_remove}
    return json.dumps(cleaned_data)