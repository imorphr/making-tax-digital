import frappe
import secrets

def after_install():
    create_mtd_connected_app()
    initialize_multi_factor_header_reference_salt()

def create_mtd_connected_app():
    provider_name = "MTD"

    # Check if app already exists
    if not frappe.db.exists("Connected App", {"provider_name": provider_name}):
        mtd_config = MTDConfig()
        connected_app = frappe.get_doc({
            "doctype": "Connected App",
            "provider_name": provider_name,
            "authorization_uri": mtd_config.get_authorization_uri(),
            "token_uri": mtd_config.get_token_uri()
        })

        # Add scopes as child table entries
        scopes_list = mtd_config.get_scopes()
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


class MTDConfig:
    """Class to encapsulate MTD configuration logic."""

    @staticmethod
    def get_environment():
        """Get the current environment (default: development)."""
        return frappe.conf.get("environment", "development")

    @classmethod
    def get_authorization_uri(cls):
        """Get the authorization URI based on the environment."""
        if cls.get_environment() == "production":
            return "https://www.tax.service.gov.uk/oauth/authorize"
        else:
            return "https://test-www.tax.service.gov.uk/oauth/authorize"

    @classmethod
    def get_token_uri(cls):
        """Get the token URI based on the environment."""
        if cls.get_environment() == "production":
            return "https://api.service.hmrc.gov.uk/oauth/token"
        else:
            return "https://test-api.service.hmrc.gov.uk/oauth/token"
        
    @classmethod
    def get_base_api_uri(cls):
        """Get the token URI based on the environment."""
        if cls.get_environment() == "production":
            return "https://api.service.hmrc.gov.uk"
        else:
            return "https://test-api.service.hmrc.gov.uk"
        
    @classmethod
    def get_scopes(cls):
        """Get the scopes for the MTD application."""
        scopes = ["read:vat", "write:vat"]
        if cls.get_environment() != "production":
            scopes.append("hello")
        return scopes