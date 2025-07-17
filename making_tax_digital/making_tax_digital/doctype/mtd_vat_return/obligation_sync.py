
from datetime import date, timedelta

import frappe
from frappe.utils import now_datetime, get_datetime

from making_tax_digital.api.mtd.utils import to_bool
from making_tax_digital.api.mtd.vat import HMRCVATClient
from making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_general_settings import (
    get_obligation_sync_settings,
    update_last_sync_timestamp
)

@frappe.whitelist()
def should_sync_obligations() -> dict:
    """
    Return True if previous sync happened before the defined sync interval in hours.
    """
    obligation_sync_settings = get_obligation_sync_settings()
    sync_days = obligation_sync_settings["show_sync_warning_after_days"]
    last_sync = obligation_sync_settings["obligation_last_sync"]

    if not last_sync:
        return { "should_sync": True }  # First-time sync

    current_time = now_datetime()
    last_sync_dt = get_datetime(last_sync)
    delta = (current_time - last_sync_dt)
    delta_days = delta / timedelta(days=1) 

    return { "should_sync": delta_days >= sync_days }

@frappe.whitelist()
def sync_obligations():
    return sync_obligations_for_all_companies()

def sync_obligations_for_all_companies():
    obligation_sync_settings = get_obligation_sync_settings()
    company_mtd_settings = frappe.get_all("Company MTD Setting", fields=["name", "company", "mtd_connection"])
    sync_result = {
        "updated": [],
        "unupdated": [],
        "failed": [],
    }

    for setting in company_mtd_settings:
        get_logger().info(f"Starting obligation sync for company {setting.company}")
        try:
            sync_range = get_date_range_for_obligation_sync(obligation_sync_settings)
            get_logger().info(
                f"obligations will be fetched from {sync_range['from_date']} to {sync_range['to_date']} for company {setting.company}")
            changed = sync_obligations_for_company(setting.company, sync_range["from_date"], sync_range["to_date"])
            if changed:
                sync_result["updated"].append(setting.company)
            else:
                sync_result["unupdated"].append(setting.company)
        except Exception as e:
            sync_result["failed"].append(setting.company)
            get_logger().exception(f"An error occurred while syncing obligations for company {setting.company}")

    if len(sync_result["failed"]) > 0:
        if len(sync_result["updated"]) > 0:
            frappe.db.commit()  # Commit records for successful fetched companies, if we do not commit frappe.throw will rollback records
        frappe.throw(
            f"Sync failed for companies: {', '.join(sync_result['failed'])}"
        )

    if len(company_mtd_settings) > 0:                   # If company mtd settings exist and no error then update last_sync datetime
        update_last_sync_timestamp(now_datetime())

    return {
        "message": "Sync completed successfully.",
        "updated": sync_result["updated"],
        "unupdated": sync_result["unupdated"]
    }

#TODO: Question: If at our end status is "Fulfilled" and in hmrc sync we get status as "Open" then?
#Like hmrc reverted the status from the last sync
def sync_obligations_for_company(company: str, from_date: date, to_date: date) -> bool:
    # # TODO: HMRC test api works for particular date range only. So folloeing hard coding is done for testing
    # from_date = date(2017, 1, 25)
    # to_date = date(2018, 1, 1)

    hmrc_client = HMRCVATClient(company)

    change_found = False
    # TODO: better if hmrc_client.fetch_obligations take date objects
    from_date = from_date.strftime("%Y-%m-%d")
    to_date = to_date.strftime("%Y-%m-%d")
    response = hmrc_client.fetch_obligations(from_date, to_date)
    obligations = response.get("obligations") if response else []
    for ob in obligations:
        name = f"{company}-{ob['periodKey']}"
        obligation_exists = frappe.db.exists("MTD VAT Return", name)
        if obligation_exists:
            get_logger().info(
                f"Obligation {name} already exists. Will update only if the status has changed.")
            doc = frappe.get_doc("MTD VAT Return", name)
            new_obligation_status = get_obligation_status_from_hmrc_status(doc, ob["status"])
            if doc.status == new_obligation_status:
                get_logger().debug(
                    f"No change in status for obligation {name}. Skipping update.")
                continue

            doc.status = new_obligation_status
            doc.start = ob["start"]
            doc.end = ob["end"]
            doc.due = ob.get("due")
            doc.received = ob.get("received")
            doc.source_json = frappe.as_json(ob)
            doc.save(ignore_permissions=True)
            change_found = True
            get_logger().info(
                f"Status for VAT Return {name} has changed. Updating the record.")
        else:
            frappe.get_doc({
                "doctype": "MTD VAT Return",
                "company": company,
                "period_key": ob["periodKey"],
                "status": get_obligation_status_from_hmrc_status(None, ob["status"]),
                "start": ob["start"],
                "end": ob["end"],
                "due": ob.get("due"),
                "received": ob.get("received"),
                "source_json": frappe.as_json(ob)
            }).insert(ignore_permissions=True)
            change_found = True
            get_logger().info(
                f"Obligation {name} not found. Inserting a new record.")

    return change_found

def get_date_range_for_obligation_sync(obligation_sync_settings) -> dict[str, date]:
    today = now_datetime().date()
    years_to_sync = obligation_sync_settings["obligation_sync_lookback_years"]
    from_year = today.year - years_to_sync
    from_date = date(from_year, 1, 1)
    to_date = today
    return {"from_date": from_date, "to_date": to_date}

def get_obligation_status_from_hmrc_status(doc, hmrc_obligation_status: str) -> str:
    """
    Maps the HMRC obligation status to the local MTD VAT Return status.

    HMRC provides only two statuses:
        - 'F' → Fulfilled
        - 'O' → Open

    Local system supports additional internal statuses:
        - Open
        - Return Prepared
        - Sent To HMRC
        - Fulfilled

    Logic:
    - If HMRC reports 'F', always set status to 'Fulfilled'.
    - If HMRC reports 'O':
        - For existing obligations, retain the current local status (e.g., 'Return Prepared', 'Sent To HMRC').
        - For new obligations (no doc), default to 'Open'.

    This ensures that local progress like 'Return Prepared' or 'Sent To HMRC' is not accidentally overwritten by HMRC's broader 'Open' status.
    """
    hmrc_obligation_status = {"F": "Fulfilled", "O": "Open"}.get(hmrc_obligation_status)
    if hmrc_obligation_status == "Fulfilled":
        return "Fulfilled"
    return doc.status if doc and doc.status else "Open"       # For new record if hmrc status is not "Fulfilled" then set status as "Open"

def get_logger():
    return frappe.logger("mtd_sync_obligations", allow_site=True)