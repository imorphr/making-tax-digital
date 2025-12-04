import frappe


def get_logger():
    return frappe.logger("mtd_app", allow_site=True)