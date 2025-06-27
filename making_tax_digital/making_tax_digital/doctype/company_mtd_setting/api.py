import json
import frappe

@frappe.whitelist()
def get_required_boxes():
	boxes = {"Box 1", "Box 2", "Box 4", "Box 6", "Box 7", "Box 8", "Box 9"}
	return sorted(boxes)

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
   