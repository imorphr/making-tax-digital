import frappe
import json

@frappe.whitelist()
def get_saved_tax_settings(company, box_id):
	doc = frappe.get_doc("Company", company)
	val = doc.get("custom_box_1_filter")
	return json.loads(val) if val else None

@frappe.whitelist()
def save_tax_settings(company, box_id, filters):
	doc = frappe.get_doc("Company", company)
	doc.custom_box_1_filter = filters
	doc.save(ignore_permissions=True)
	return "ok"
