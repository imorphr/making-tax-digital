
from datetime import date, timedelta

import frappe
from frappe.utils import now_datetime, get_datetime, get_url

from making_tax_digital.api.mtd.vat import HMRCVATClient
from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
    _hmrc_blocked_message,
    _hmrc_connection_unknown_message,
    _hmrc_not_connected_message,
    fetch_hmrc_obligations,
)
from making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_general_settings import (
    get_obligation_sync_settings,
    update_last_sync_timestamp
)
from making_tax_digital.making_tax_digital.doctype.mtd_vat_return.mtd_vat_return import MTDVATReturn
from making_tax_digital.mtd_logger import get_mtd_logger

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
    sync_range = get_date_range_for_obligation_sync(obligation_sync_settings)
    company_names = frappe.get_all("Company", pluck="name")
    company_mtd_settings = frappe.get_all("Company MTD Setting", fields=["name", "company"])
    companies_with_mtd_setting = {setting.company for setting in company_mtd_settings}
    companies_without_mtd_setting = [company for company in company_names if company not in companies_with_mtd_setting]

    if len(company_mtd_settings) == 0:
        frappe.throw(
            "Could not find MTD settings for any company. "
            f"Go to <a href='{get_url('/app/company-mtd-setting')}' target='_blank'>Company MTD Setting</a> to configure."
        )

    sync_result = {
        "updated": [],
        "unupdated": [],
        "failed": [],
    }

    for setting in company_mtd_settings:
        get_mtd_logger().info(f"Obligation Sync: Starting obligation sync for company {setting.company}")
        try:
            get_mtd_logger().info(
                f"Obligation Sync: obligations will be fetched from {sync_range['from_date']} to {sync_range['to_date']} for company {setting.company}")
            changed = sync_obligations_for_company(setting.company, sync_range["from_date"], sync_range["to_date"])
            if changed:
                sync_result["updated"].append(setting.company)
            else:
                sync_result["unupdated"].append(setting.company)
        except Exception as e:
            sync_result["failed"].append(setting.company)
            get_mtd_logger().exception(f"Obligation Sync: An error occurred while syncing obligations for company {setting.company}")

    if len(sync_result["failed"]) > 0:
        if len(sync_result["updated"]) > 0:
            frappe.db.commit()  # nosemgrep REASON FOR MANUAL COMMIT:Commit records for successful fetched companies, if we do not commit frappe.throw will rollback records
        frappe.throw(
            f"Sync failed for the {'companies' if len(sync_result['failed']) > 1 else 'company'}: {', '.join(sync_result['failed'])}"
        )

    if len(company_mtd_settings) > 0:                   # If company mtd settings exist and no error then update last_sync datetime
        update_last_sync_timestamp(now_datetime())

    return {
        "message": "Sync completed successfully.",
        "updated": sync_result["updated"],
        "unupdated": sync_result["unupdated"],
        "company_without_mtd_setting": companies_without_mtd_setting or [],
    }

def assert_hmrc_connection_ready_for_obligation_sync(company: str) -> None:
    status_response = HMRCVATClient.get_connection_status(company)
    warning_message = status_response.get("warning_message")
    if warning_message:
        frappe.throw(warning_message)

    status = status_response.get("status")
    if status == "connected":
        return

    if status == "not_connected":
        frappe.throw(_hmrc_not_connected_message(company))

    if status == "blocked":
        frappe.throw(_hmrc_blocked_message(company))

    frappe.throw(_hmrc_connection_unknown_message(company))


#TODO: Question: If at our end status is "Fulfilled" and in hmrc sync we get status as "Open" then?
#Like hmrc reverted the status from the last sync
def sync_obligations_for_company(company: str, from_date: date, to_date: date) -> bool:

    # # TODO: HMRC test api works for particular date range only. So folloeing hard coding is done for testing
    # from_date = date(2017, 1, 25)
    # to_date = date(2018, 1, 1)

    assert_hmrc_connection_ready_for_obligation_sync(company)

    change_found = False
    from_date_str = from_date.strftime("%Y-%m-%d")
    to_date_str = to_date.strftime("%Y-%m-%d")

    response = fetch_hmrc_obligations(company, from_date_str, to_date_str)
    obligations = response.get("obligations") if response else []
    for ob in obligations:
        updated = MTDVATReturn.sync_from_hmrc_obligation(company, ob)
        if updated:
            change_found = True
            get_mtd_logger().info(
                f"Obligation Sync: Change found for, MTD VAT Return record with company {company} and period key {ob['periodKey']}.")
        else:
            get_mtd_logger().info(
                f"Obligation Sync: No Change found for, MTD VAT Return record with company {company} and period key {ob['periodKey']}.")

    return change_found

def get_date_range_for_obligation_sync(obligation_sync_settings) -> dict[str, date]:
    today = now_datetime().date()
    years_to_sync = obligation_sync_settings["obligation_sync_lookback_years"]
    from_year = today.year - years_to_sync
    from_date = date(from_year, 1, 1)
    to_date = today
    return {"from_date": from_date, "to_date": to_date}
