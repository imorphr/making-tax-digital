from typing import Any

import frappe
from frappe import _


class ConnectorSubscriptionClient:
    def __init__(self, settings=None):
        self.settings = settings or frappe.get_single("MTD General Settings")

    def get_plans(self) -> dict[str, Any]:
        self._assert_permission("read")
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            fetch_connector_plans,
        )

        return fetch_connector_plans(self.settings)

    def get_plan(self, plan_id: str | None = None) -> dict[str, Any]:
        self._assert_permission("read")
        if not plan_id:
            frappe.throw(_("Please provide an MTD Connector plan id."))

        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            fetch_connector_plan,
        )

        return fetch_connector_plan(self.settings, plan_id)

    def subscribe(
        self,
        plan_id: str | None = None,
        quantity: int | str | None = None,
    ) -> dict[str, Any]:
        self._assert_permission("write")

        resolved_plan_id = plan_id or self.settings.mtd_connector_plan_id
        if not resolved_plan_id:
            frappe.throw(_("Please select an MTD Connector plan."))

        resolved_quantity = quantity or self.settings.mtd_connector_vrn_quantity or 1

        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            subscribe_to_connector,
        )

        return subscribe_to_connector(
            self.settings,
            plan_id=resolved_plan_id,
            quantity=resolved_quantity,
        )

    def get_status(self) -> dict[str, Any]:
        self._assert_permission("read")
        try:
            from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
                fetch_subscription_status,
            )

            return fetch_subscription_status(self.settings)
        except Exception:
            return {"status": "UNKNOWN"}

    def rotate_keys(self) -> dict[str, Any]:
        self._assert_permission("write")
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            rotate_connector_public_keys,
        )

        return rotate_connector_public_keys(self.settings)

    def _assert_permission(self, ptype: str) -> None:
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            _assert_has_settings_permission,
        )

        _assert_has_settings_permission(ptype)


@frappe.whitelist()
def get_connector_plans() -> dict[str, Any]:
    return ConnectorSubscriptionClient().get_plans()


@frappe.whitelist()
def get_connector_plan(plan_id: str | None = None) -> dict[str, Any]:
    return ConnectorSubscriptionClient().get_plan(plan_id)


@frappe.whitelist()
def subscribe(
    plan_id: str | None = None, quantity: int | str | None = None
) -> dict[str, Any]:
    return ConnectorSubscriptionClient().subscribe(plan_id, quantity)


@frappe.whitelist()
def get_subscription_status() -> dict[str, Any]:
    return ConnectorSubscriptionClient().get_status()


@frappe.whitelist()
def rotate_connector_keys() -> dict[str, Any]:
    return ConnectorSubscriptionClient().rotate_keys()

@frappe.whitelist(allow_guest=True)     # nosemgrep: It is protected by the challenge callback nonce and the challenge itself, which are both validated in the process_connector_challenge function.
def connector_challenge(
    subscription_session_id: str | None = None,
    challenge: str | None = None,
    challenge_enc: (
        str | None
    ) = None,  # Ignored for now, can be used in the future if we want to encrypt the challenge callback request
    challenge_callback_nonce: str | None = None,
) -> dict[str, str]:
    from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
        process_connector_challenge,
    )

    return process_connector_challenge(
        subscription_session_id,
        challenge,
        challenge_callback_nonce,
    )
