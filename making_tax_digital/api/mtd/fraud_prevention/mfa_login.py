import hashlib
import frappe
from frappe.twofactor import should_run_2fa
from frappe.utils import now_datetime
from urllib.parse import quote
import pytz

def update_latest_mfa_login(user: str):
    if user != 'Guest' and should_run_2fa(user):
        method = frappe.db.get_single_value("System Settings", "two_factor_method")
        upsert_latest_mfa_login(user, method)

def upsert_latest_mfa_login(user: str, method: str):
    """
    Insert or update the 2FA login time and method for a user. This keeps only the latest login information.
    So there will be at most one record per user in the `Latest 2FA User Login` doctype.
    """
    doc_name = user  # since name/primary key is same as user
    login_time = now_datetime()

    existing = frappe.db.exists("Latest 2FA User Login", doc_name)
    if existing:
        # Update the existing document
        frappe.db.set_value(
            "Latest 2FA User Login",
            doc_name,
            {
                "method": method,
                "latest_2fa_login_time": login_time
            }
        )
    else:
        # Insert new document
        doc = frappe.get_doc({
            "doctype": "Latest 2FA User Login",
            "name": doc_name,
            "user": user,
            "method": method,
            "latest_2fa_login_time": login_time
        })
        doc.insert(ignore_permissions=True)

    frappe.db.commit()

def get_gov_client_multi_factor_header_value(user: str) -> str:
    login_info = frappe.get_value(
        "Latest 2FA User Login",
        user,
        ["method", "latest_2fa_login_time"],
        as_dict=True
    )

    if not login_info:
        return ""
    
    method = get_method_to_use_in_multi_factor_header(login_info.method)
    utc_timestamp_str = get_utc_str_from_local_time(login_info.latest_2fa_login_time) 
    salt = get_reference_salt()

    reference_str = f"{user}|{method}|{salt}"
    unique_reference_hash = hashlib.sha256(reference_str.encode("utf-8")).hexdigest()
    return f"type={quote(method)}&timestamp={quote(utc_timestamp_str)}&unique-reference={quote(unique_reference_hash)}"

def get_method_to_use_in_multi_factor_header(method: str) -> str:
    mtd_method = "OTHER"
    if method == "OTP App":
        mtd_method = "TOTP"
    elif method in ("Email", "SMS"):
        mtd_method = "AUTH_CODE"
    return mtd_method

def get_reference_salt():
    settings = frappe.get_single("MTD General Settings")
    salt = settings.get_password("multi_factor_header_reference_salt")
    return salt

def get_utc_str_from_local_time(local_timestamp):
    timezone = pytz.timezone(frappe.utils.data.get_system_timezone())
    utc_timestamp = convert_timezone_to_utc(local_timestamp, timezone)
    utc_timestamp_str = get_utc_timestamp_str(utc_timestamp)
    return utc_timestamp_str

def convert_timezone_to_utc(local_timestamp, time_zone):
    """
    Convert a local timestamp to UTC. If the timestamp is naive (no timezone info),
    it will assume the provided time_zone.
    """
    if local_timestamp.tzinfo is None:
        local_timestamp = time_zone.localize(local_timestamp)
    return local_timestamp.astimezone(pytz.UTC)

def get_utc_timestamp_str(utc_timestamp):
    return utc_timestamp.strftime("%Y-%m-%dT%H:%MZ")

