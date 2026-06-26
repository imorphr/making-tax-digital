import frappe
import secrets

DEFAULT_MTD_CONNECTOR_URL = "https://mtd.imorphr.com"


def after_install():
    initialize_multi_factor_header_reference_salt()
    initialize_obligation_sync_settings()
    initialize_mtd_connector_url()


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


def initialize_mtd_connector_url():
    doc = frappe.get_single("MTD General Settings")
    if (doc.mtd_connector_url or "").strip():
        return

    doc.mtd_connector_url = DEFAULT_MTD_CONNECTOR_URL
    doc.save(ignore_permissions=True)