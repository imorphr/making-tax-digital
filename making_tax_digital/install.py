import frappe
import secrets
from making_tax_digital.hmrc_config import HMRCConfigFactory

def after_install():
    create_mtd_connected_app()
    initialize_multi_factor_header_reference_salt()
    initialize_obligation_sync_settings()

def create_mtd_connected_app():
    provider_name = "MTD"

    # Check if app already exists
    if not frappe.db.exists("Connected App", {"provider_name": provider_name}):
        hmrc_config = HMRCConfigFactory().get_config()
        connected_app = frappe.get_doc({
            "doctype": "Connected App",
            "provider_name": provider_name,
            "authorization_uri": hmrc_config.get_authorization_uri(),
            "token_uri": hmrc_config.get_token_uri()
        })

        # Add scopes as child table entries
        scopes_list = hmrc_config.get_scopes()
        for scope in scopes_list:
            connected_app.append("scopes", {
                "scope": scope
            })

        connected_app.insert(ignore_permissions=True)
        frappe.db.commit()

def initialize_multi_factor_header_reference_salt():
    salt = secrets.token_hex(32)                        # Generate a secure random 64-char hex string
    doc = frappe.get_single("MTD General Settings")     # Load the Single Doctype
    doc.multi_factor_header_reference_salt = salt
    doc.save(ignore_permissions=True)
    frappe.db.commit()

def initialize_obligation_sync_settings():
    doc = frappe.get_single("MTD General Settings")     # Load the Single Doctype
    doc.show_sync_warning_after_days = 1
    doc.obligation_sync_lookback_years = 2
    doc.save(ignore_permissions=True)
    frappe.db.commit()