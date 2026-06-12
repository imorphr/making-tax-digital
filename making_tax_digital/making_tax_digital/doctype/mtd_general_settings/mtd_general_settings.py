# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

class MTDGeneralSettings(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        mtd_connector_key_id: DF.Data | None
        mtd_connector_plan_id: DF.Data | None
        mtd_connector_private_key: DF.Password | None
        mtd_connector_public_key: DF.LongText | None
        mtd_connector_tenant_id: DF.Data | None
        mtd_connector_url: DF.Data | None
        mtd_connector_vrn_quantity: DF.Int
        multi_factor_header_reference_salt: DF.Password | None
        obligation_last_sync: DF.Datetime | None
        obligation_sync_lookback_years: DF.Int
        show_sync_warning_after_days: DF.Int
    # end: auto-generated types

    def get_private_key(self) -> str | None:
        return self.get_password("mtd_connector_private_key", raise_exception=False)

    def save_subscribe_setup(
        self,
        *,
        plan_id: str,
        quantity: int,
        key_data: dict[str, str],
    ) -> None:
        self.mtd_connector_plan_id = plan_id
        self.mtd_connector_vrn_quantity = quantity
        self.mtd_connector_key_id = key_data["kid"]
        self.mtd_connector_private_key = key_data["private_key_pem"]
        self.mtd_connector_public_key = key_data["public_key_pem"]
        self.save()

    def save_subscribe_tenant_id(self, tenant_id: str | None) -> None:
        if not tenant_id:
            frappe.throw(_("MTD Connector subscribe response did not include tenant_id."))

        self.mtd_connector_tenant_id = tenant_id
        self.save()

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


