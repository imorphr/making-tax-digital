import frappe
import secrets

def after_install():
    initialize_multi_factor_header_reference_salt()
    initialize_obligation_sync_settings()

def initialize_multi_factor_header_reference_salt():
    salt = secrets.token_hex(32)                        # Generate a secure random 64-char hex string
    doc = frappe.get_single("MTD General Settings")     # Load the Single Doctype
    doc.multi_factor_header_reference_salt = salt
    doc.save(ignore_permissions=True)

def initialize_obligation_sync_settings():
    doc = frappe.get_single("MTD General Settings")     # Load the Single Doctype
    doc.show_sync_warning_after_days = 1
    doc.obligation_sync_lookback_years = 2
    doc.save(ignore_permissions=True)