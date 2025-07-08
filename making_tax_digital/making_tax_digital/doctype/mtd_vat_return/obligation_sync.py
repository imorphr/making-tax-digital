
from datetime import date
import frappe
from frappe.utils import now_datetime, get_datetime
from making_tax_digital.api.mtd.utils import to_bool
from making_tax_digital.api.mtd.vat import HMRCVATClient

@frappe.whitelist()
def sync_obligation_action_handler(forcefully=False):
    forcefully = to_bool(forcefully)
    sync_obligations_for_all_companies(forcefully)

def sync_obligations_for_all_companies(forcefully=False):
    company_mtd_settings = frappe.get_all("Company MTD Setting", fields=["name", "company", "mtd_connection", "last_obligation_sync", "obligation_sync_lookback_years"])
    failed_sync_companies = []
    success_sync_companies = []
    for setting in company_mtd_settings:
        get_logger().info(f"Starting obligation sync for company {setting.company}")
        if not forcefully and not should_sync_obligations(setting):
            get_logger().error(f"Skipping company {setting.company} because it is synced recently. Last sync was at {setting.last_obligation_sync}")
            continue

        try:
            sync_range = get_date_range_for_obligation_sync(setting.company, setting)
            get_logger().info(f"obligations will be fetched from {sync_range['from_date']} to {sync_range['to_date']} for company {setting.company}")
            sync_obligations_for_company(setting.company, sync_range["from_date"], sync_range["to_date"])
            success_sync_companies.append(setting.company)
        except Exception as e:
            failed_sync_companies.append(setting.company)
            get_logger().exception(f"An error occurred while syncing obligations for company {setting.company}")

    if len(failed_sync_companies) > 0:
        if len(success_sync_companies) > 0:
            frappe.db.commit()	# Commit records for successful fetched companies, if we do not commit frappe.throw will rollback records
        frappe.throw(f"Sync failed for company {', '.join(failed_sync_companies)}")

def sync_obligations_for_company(company, from_date, to_date):
    # #TODO: HMRC test api works for particular date range only. So folloeing hard coding is done for testing
    # from_date = date(2017, 1, 25)
    # to_date = date(2018, 1, 1)
    hmrc_client = HMRCVATClient(company)
    from_date = from_date.strftime("%Y-%m-%d")	#TODO: better if hmrc_client.fetch_obligations take date objects
    to_date = to_date.strftime("%Y-%m-%d")
    response = hmrc_client.fetch_obligations(from_date, to_date)
    obligations = response.get("obligations") if response else []
    for ob in obligations:
        name =  f"{company}-{ob['periodKey']}"
        obligation_exists = frappe.db.exists("MTD VAT Return", name)
        if obligation_exists:
            get_logger().info(f"Obligation {name} already exists. Will update only if the status has changed.")
            doc = frappe.get_doc("MTD VAT Return", name)
            if doc.status == get_status_from_hmrc_status_code(ob["status"]):
                get_logger().debug(f"No change in status for obligation {name}. Skipping update.")
                continue

            doc.status = get_status_from_hmrc_status_code(ob["status"])
            doc.start = ob["start"]
            doc.end = ob["end"]
            doc.due = ob.get("due")
            doc.received = ob.get("received")
            doc.source_json = frappe.as_json(ob)
            doc.save(ignore_permissions=True)
            get_logger().info(f"Status for obligation {name} has changed. Updating the record.")
        else:
            frappe.get_doc({
                "doctype": "MTD VAT Return",
                "company": company,
                "period_key": ob["periodKey"],
                "status": get_status_from_hmrc_status_code(ob["status"]),
                "start": ob["start"],
                "end": ob["end"],
                "due": ob.get("due"),
                "received": ob.get("received"),
                "source_json": frappe.as_json(ob)
            }).insert(ignore_permissions=True)
            get_logger().info(f"Obligation {name} not found. Inserting a new record.")

    frappe.db.set_value("Company MTD Setting", {"name": company}, "last_obligation_sync", now_datetime())
        
def should_sync_obligations(mtd_setting) -> bool:
    """
    Return True if previous sync happened before the defined sync interval in minutes.
    """
    current_time = now_datetime()
    last_sync = mtd_setting.last_obligation_sync
    sync_minutes = 60	# Let us sync again if sync did not happen in last 60 minutes

    if not last_sync:
        return True  # First-time sync

    last_sync_dt = get_datetime(last_sync)
    delta_minutes = (current_time - last_sync_dt).total_seconds() / 60

    return delta_minutes >= sync_minutes

def get_date_range_for_obligation_sync(company, company_mtd_setting=None):
    if not company_mtd_setting:
        company_mtd_setting = frappe.get_doc("Company MTD Setting", company)
    
    today = now_datetime().date()
    years_to_sync = company_mtd_setting.obligation_sync_lookback_years or 2
    from_year = today.year - years_to_sync
    from_date = date(from_year, 1, 1)
    to_date = today
    return {"from_date": from_date, "to_date": to_date}

def get_status_from_hmrc_status_code(hmrc_status):
    return {"F": "Fulfilled", "O": "Open"}.get(hmrc_status, "Open")

def get_logger():
    return frappe.logger("mtd_sync_obligations", allow_site=True)