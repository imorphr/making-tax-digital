# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

class MTDGeneralSettings(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        multi_factor_header_reference_salt: DF.Password | None
        obligation_last_sync: DF.Datetime | None
        obligation_sync_lookback_years: DF.Int
        show_sync_warning_after_days: DF.Int
    # end: auto-generated types
    pass

def get_obligation_sync_settings():
    DEFAULT_SHOW_OBLIGATION_SYNC_WARNING_DAYS = 1       # Constant
    DEFAULT_OBLIGATION_LOOKBACK_YEARS = 2               # Constant

    mtd_general_setting = frappe.get_single("MTD General Settings")
    warning_days = mtd_general_setting.show_sync_warning_after_days or DEFAULT_SHOW_OBLIGATION_SYNC_WARNING_DAYS
    lookback_years = mtd_general_setting.obligation_sync_lookback_years or DEFAULT_OBLIGATION_LOOKBACK_YEARS
    return {
        "show_sync_warning_after_days": warning_days,
        "obligation_last_sync": mtd_general_setting.obligation_last_sync,
        "obligation_sync_lookback_years": lookback_years
    }

def get_show_sync_warning_period_in_days():
    return get_obligation_sync_settings().show_sync_warning_after_days

def get_obligation_last_sync():
    return get_obligation_sync_settings().obligation_last_sync

def get_obligation_sync_lookback_years():
    return get_obligation_sync_settings().obligation_sync_lookback_years

def update_last_sync_timestamp(last_sync_datetime):
    mtd_general_setting = frappe.get_single("MTD General Settings")
    mtd_general_setting.obligation_last_sync = last_sync_datetime
    mtd_general_setting.save(ignore_permissions=True)


