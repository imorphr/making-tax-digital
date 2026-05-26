import frappe
from frappe import _

#TODO: Not adding try catch to any method after testing will add it
#TODO: Test that guest should not be allowed to access these apis
@frappe.whitelist()
def initiate_mtd_oauth_flow(company_name: str, success_uri: str):
    if not company_name:
        frappe.throw(_("Company name is required."))

    if not success_uri:
        frappe.throw(_("Success URI is required."))

    connected_app = get_mtd_connected_app(company_name)
    authorization_url = connected_app.initiate_web_application_flow(
        user = frappe.session.user, 
        success_uri = success_uri
    )
    
    # Return the authorization URL
    return {"authorization_url": authorization_url}

@frappe.whitelist()
def has_alive_mtd_auth_token(company_name: str):
    auth_token = get_mtd_app_auth_token(company_name)
    is_alive = True if auth_token else False
    return {"has_token": bool(is_alive)}

def get_mtd_connected_app(company_name):
    # Fetch the Company document
    company_mtd_setting = frappe.get_doc("Company MTD Setting", company_name)
    if not company_mtd_setting:
        frappe.throw(f"MTD setting not found for company: {company_name}")
    
    # Get the MTD Connection field from the Company document
    connected_app_name = company_mtd_setting.mtd_connection
    if not connected_app_name:
        frappe.throw(f"MTD Connection is not set for the company: {company_mtd_setting.name}")
    
    # Fetch the Connected App document
    connected_app = frappe.get_doc("Connected App", connected_app_name)
    return connected_app

#Important: Never expose this method as a public API endpoint otherwise it will be a security risk
def get_mtd_app_auth_token(company_name):
    connected_app = get_mtd_connected_app(company_name)
    token_cache = connected_app.get_active_token()   # Get the active token from the Token Cache
    token = token_cache.get_password("access_token") if token_cache else None
    is_alive = is_auth_token_alive(token, None)
    return token if is_alive else None
    

#TODO: Implement this method to check if the token is alive or not
def is_auth_token_alive(token, expiry_time):
    return True