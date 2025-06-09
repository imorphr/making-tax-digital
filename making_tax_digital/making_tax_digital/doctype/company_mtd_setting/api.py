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