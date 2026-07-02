# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import base64
import json
import secrets
import time
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import frappe
import requests
from frappe import _
from frappe.utils import get_url
from frappe.utils.data import get_link_to_form
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

SETTINGS_FORM_PATH = "/app/mtd-general-settings"
COMPANY_MTD_SETTING_FORM_PATH = "/app/company-mtd-setting"
HMRC_OAUTH_SCOPES = "read:vat write:vat"


def fetch_connector_plans(settings) -> dict[str, Any]:
    return MTDConnectorHTTPClient.get(_connector_urls(settings).plans())


def fetch_connector_plan(settings, plan_id: str) -> dict[str, Any]:
    return MTDConnectorHTTPClient.get(_connector_urls(settings).plan(plan_id))


def subscribe_to_connector(
    settings,
    *,
    plan_id: str,
    quantity: int | str,
) -> dict[str, Any]:
    resolved_quantity = _validate_quantity(quantity)
    key_data = _resolve_subscribe_keys(settings)
    settings.save_subscribe_setup(
        plan_id=plan_id,
        quantity=resolved_quantity,
        key_data=key_data,
    )
    nonce = MTDConnectorChallengeNonce.generate()
    MTDConnectorChallengeNonce.cache(nonce, {"kid": key_data["kid"]})
    # Commit explicitly because the subscribe API can immediately invoke the
    # connector challenge callback, and the saved key values must be visible
    # in that callback context.
    frappe.db.commit() # nosemgrep

    redirect_url = _settings_redirect_url()
    payload = {
        "client_base_url": _site_base_url(),
        "iss": _site_base_url(),
        "public_key_pem": key_data["public_key_pem"],
        "kid": key_data["kid"],
        "plan_id": plan_id,
        "quantity": resolved_quantity,
        "success_url": redirect_url,
        "cancel_url": redirect_url,
        "challenge_callback_path": MTDConnectorURLs.CHALLENGE_CALLBACK_PATH,
        "challenge_callback_nonce": nonce,
    }

    result = MTDConnectorHTTPClient.post(
        _connector_urls(settings).subscribe(),
        json=payload,
    )
    checkout_url = result.get("checkout_url")
    if not checkout_url:
        frappe.throw(
            _("MTD Connector subscribe response did not include checkout_url.")
        )

    settings.save_subscribe_tenant_id(result.get("tenant_id"))
    return {
        "tenant_id": result.get("tenant_id"),
        "plan_id": result.get("plan_id"),
        "quantity": result.get("quantity"),
        "status": result.get("status"),
        "checkout_url": checkout_url,
        "checkout_expires_at": result.get("checkout_expires_at"),
        "subscription_action": result.get("subscription_action"),
    }


def fetch_subscription_status(
    settings, *, reconcile_checkout: bool = False
) -> dict[str, Any]:
    values = _validate_complete_connector_config(settings)
    token = MTDConnectorCrypto.build_jwt(
        values["private_key"],
        kid=values["key_id"],
        tenant_id=values["tenant_id"],
        plan_id=values["plan_id"],
        scope="tenant.status",
    )
    return MTDConnectorHTTPClient.get(
        MTDConnectorURLs(values["connector_url"]).subscription_status(
            values["plan_id"], reconcile_checkout=reconcile_checkout
        ),
        headers={"Authorization": f"Bearer {token}"},
    )


def fetch_billing_portal_url(settings) -> dict[str, Any]:
    values = _validate_complete_connector_config(settings)
    token = MTDConnectorCrypto.build_jwt(
        values["private_key"],
        kid=values["key_id"],
        tenant_id=values["tenant_id"],
        plan_id=values["plan_id"],
        scope="tenant.billing",
    )
    result = MTDConnectorHTTPClient.post(
        MTDConnectorURLs(values["connector_url"]).billing_portal(),
        json={"return_url": _settings_redirect_url()},
        headers={"Authorization": f"Bearer {token}"},
    )
    portal_url = result.get("portal_url")
    if not portal_url:
        frappe.throw(
            _("MTD Connector billing portal response did not include portal_url.")
        )
    return result


def rotate_connector_public_keys(settings) -> dict[str, Any]:
    values = _validate_complete_connector_config(settings)

    new_private_key_pem, new_public_key_pem = MTDConnectorCrypto.generate_rsa_key_pair()
    new_key_id = MTDConnectorCrypto.make_key_id()
    token = MTDConnectorCrypto.build_jwt(
        values["private_key"],
        kid=values["key_id"],
        tenant_id=values["tenant_id"],
        scope="tenant.keys.rotate",
    )
    result = MTDConnectorHTTPClient.post(
        MTDConnectorURLs(values["connector_url"]).rotate_public_keys(),
        json={
            "public_key_pem": new_public_key_pem,
            "kid": new_key_id,
            "algorithm": "RS256",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    settings.mtd_connector_key_id = result.get("kid") or new_key_id
    settings.mtd_connector_private_key = new_private_key_pem
    settings.mtd_connector_public_key = new_public_key_pem
    settings.save()
    return result


def process_connector_challenge(
    subscription_session_id: str | None,
    challenge: str | None,
    challenge_callback_nonce: str | None,
) -> dict[str, str]:
    if not subscription_session_id or not challenge or not challenge_callback_nonce:
        frappe.throw(_("Invalid MTD Connector challenge request."))

    nonce_metadata = MTDConnectorChallengeNonce.pop(challenge_callback_nonce)
    settings = _get_settings()
    private_key = settings.get_private_key()
    key_id = settings.mtd_connector_key_id
    if (
        not nonce_metadata
        or not nonce_metadata.get("kid")
        or nonce_metadata.get("kid") != key_id
        or not private_key
    ):
        frappe.throw(_("Invalid or expired MTD Connector challenge nonce."))

    return {
        "subscription_session_id": subscription_session_id,
        "kid": key_id,
        "challenge": challenge,
        "signature": MTDConnectorCrypto.sign_challenge(
            private_key, subscription_session_id, challenge
        ),
    }


def fetch_hmrc_connection_status(company: str) -> dict[str, Any]:
    vrn = _get_company_vrn(company)
    if not vrn:
        frappe.throw(
            _("Company {0} does not have a valid tax ID (VRN).").format(company)
        )

    settings = _get_settings()
    values = _validate_complete_connector_config(settings)
    token = MTDConnectorCrypto.build_jwt(
        values["private_key"],
        kid=values["key_id"],
        tenant_id=values["tenant_id"],
        plan_id=values["plan_id"],
        scope="oauth.read",
    )
    return MTDConnectorHTTPClient.get(
        MTDConnectorURLs(values["connector_url"]).hmrc_vat_connection_status(vrn),
        headers={"Authorization": f"Bearer {token}"},
    )


def start_hmrc_oauth_for_company(company: str) -> dict[str, Any]:
    vrn = _get_company_vrn(company)
    if not vrn:
        frappe.throw(
            _("Company {0} does not have a valid tax ID (VRN).").format(company)
        )

    settings = _get_settings()
    values = _validate_complete_connector_config(settings)
    token = MTDConnectorCrypto.build_jwt(
        values["private_key"],
        kid=values["key_id"],
        tenant_id=values["tenant_id"],
        plan_id=values["plan_id"],
        scope="oauth.manage",
    )
    result = MTDConnectorHTTPClient.post(
        MTDConnectorURLs(values["connector_url"]).hmrc_vat_oauth_start(vrn),
        json={
            "redirect_url": _company_mtd_setting_redirect_url(company),
            "scope": HMRC_OAUTH_SCOPES,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    authorization_url = result.get("authorization_url")
    if not authorization_url:
        frappe.throw(
            _("MTD Connector did not return an HMRC authorization URL.")
        )
    return result


def fetch_hmrc_obligations(
    company: str,
    from_date: str | None,
    to_date: str | None,
    status: str | None = None,
) -> dict[str, Any]:
    vrn = _get_company_vrn(company)
    if not vrn:
        frappe.throw(
            _("Company {0} does not have a valid tax ID (VRN).").format(company)
        )

    settings = _get_settings()
    values = _validate_complete_connector_config(settings)
    params: dict[str, str] = {}
    if from_date:
        params["from"] = from_date
    if to_date:
        params["to"] = to_date
    if status:
        params["status"] = status

    return MTDConnectorHTTPClient.get(
        MTDConnectorURLs(values["connector_url"]).hmrc_vat_obligations(vrn),
        headers=_build_hmrc_vat_jwt_headers(
            values["private_key"],
            kid=values["key_id"],
            tenant_id=values["tenant_id"],
            plan_id=values["plan_id"],
            scope="vat.read",
        ),
        params=params or None,
    )


def submit_hmrc_vat_return(company: str, return_data: dict[str, Any]) -> dict[str, Any]:
    vrn = _get_company_vrn(company)
    if not vrn:
        frappe.throw(
            _("Company {0} does not have a valid tax ID (VRN).").format(company)
        )

    settings = _get_settings()
    values = _validate_complete_connector_config(settings)

    return MTDConnectorHTTPClient.post(
        MTDConnectorURLs(values["connector_url"]).hmrc_vat_returns(vrn),
        json=return_data,
        headers=_build_hmrc_vat_jwt_headers(
            values["private_key"],
            kid=values["key_id"],
            tenant_id=values["tenant_id"],
            plan_id=values["plan_id"],
            scope="vat.submit",
        ),
    )


def check_hmrc_vrn(
    company: str,
    target_vrn: str,
    requester_vrn: str | None = None,
) -> dict[str, Any]:
    normalized_target = (target_vrn or "").strip()
    if not normalized_target:
        frappe.throw(_("Target VRN is required."))

    normalized_requester = (requester_vrn or "").strip() or None

    settings = _get_settings()
    values = _validate_complete_connector_config(settings)

    return MTDConnectorHTTPClient.get(
        MTDConnectorURLs(values["connector_url"]).hmrc_vat_check_vrn(
            normalized_target, requester_vrn=normalized_requester
        ),
        headers=_build_hmrc_vat_jwt_headers(
            values["private_key"],
            kid=values["key_id"],
            tenant_id=values["tenant_id"],
            plan_id=values["plan_id"],
            scope="vat.read",
        ),
    )


def fetch_hmrc_fraud_prevention_header_feedback(company: str) -> dict[str, Any]:
    vrn = _get_company_vrn(company)
    if not vrn:
        frappe.throw(
            _("Company {0} does not have a valid tax ID (VRN).").format(company)
        )

    settings = _get_settings()
    values = _validate_complete_connector_config(settings)
    token = MTDConnectorCrypto.build_jwt(
        values["private_key"],
        kid=values["key_id"],
        tenant_id=values["tenant_id"],
        plan_id=values["plan_id"],
        scope="vat.read",
    )

    return MTDConnectorHTTPClient.get(
        MTDConnectorURLs(values["connector_url"]).hmrc_vat_fraud_prevention_header_feedback(
            vrn
        ),
        headers={"Authorization": f"Bearer {token}"},
    )


def _connector_urls(settings=None) -> "MTDConnectorURLs":
    settings = settings or _get_settings()
    return MTDConnectorURLs(settings.mtd_connector_url)


def _get_settings():
    return frappe.get_single("MTD General Settings")


def _assert_has_settings_permission(ptype: str = "read") -> None:
    if not frappe.has_permission("MTD General Settings", ptype=ptype):
        frappe.throw(
            _("Not permitted to access MTD General Settings."), frappe.PermissionError
        )


def _assert_has_company_mtd_setting_permission(
    company: str | None, ptype: str = "read"
) -> None:
    if not company:
        frappe.throw(_("Company is required."))

    if not frappe.has_permission("Company MTD Setting", ptype=ptype):
        frappe.throw(
            _("Not permitted to access Company MTD Setting."), frappe.PermissionError
        )


def _get_company_vrn(company: str) -> str | None:
    tax_id = frappe.db.get_value("Company", company, "tax_id")
    if not tax_id:
        return None

    normalized_vrn = str(tax_id).strip()
    return normalized_vrn or None


def _connector_config_values(settings=None) -> dict[str, Any]:
    settings = settings or _get_settings()
    private_key = settings.get_private_key()
    return {
        "connector_url": settings.mtd_connector_url,
        "tenant_id": settings.mtd_connector_tenant_id,
        "plan_id": settings.mtd_connector_plan_id,
        "quantity": settings.mtd_connector_vrn_quantity,
        "key_id": settings.mtd_connector_key_id,
        "private_key": private_key,
        "public_key": settings.mtd_connector_public_key,
    }


def _is_connector_values_complete(values: dict[str, Any]) -> bool:
    return not any(not value for key, value in values.items() if key != "quantity")


def _is_connector_config_complete(settings=None) -> bool:
    return _is_connector_values_complete(_connector_config_values(settings))


def _validate_complete_connector_config(settings=None) -> dict[str, Any]:
    values = _connector_config_values(settings)
    if not _is_connector_values_complete(values):
        frappe.throw(_incomplete_connector_config_message())
    return values


def _incomplete_connector_config_message() -> str:
    settings_link = (
        f'<a href="{get_url(SETTINGS_FORM_PATH)}">{_("MTD General Settings")}</a>'
    )
    return _(
        "MTD Connector configuration is incomplete. Go to {0} to complete it."
    ).format(settings_link)


def _missing_vrn_warning_message(company: str) -> str:
    company_link = get_link_to_form("Company", company, company)
    tax_id_label = frappe.get_meta("Company").get_label("tax_id") or _("Tax ID")
    return _(
        "This company does not have a VAT Registration Number (VRN). Open {0} and set {1} before connecting to HMRC."
    ).format(company_link, f"<strong>{tax_id_label}</strong>")


def _hmrc_not_connected_message(company: str) -> str:
    setting_link = get_link_to_form(
        "Company MTD Setting", company, _("Company MTD Setting")
    )
    return _(
        "Company {0} is not connected to HMRC. Go to {1} and connect it to HMRC."
    ).format(frappe.bold(company), setting_link)


def _hmrc_blocked_message(company: str) -> str:
    settings_link = (
        f'<a href="{get_url(SETTINGS_FORM_PATH)}">{_("MTD General Settings")}</a>'
    )
    return _(
        "Company {0} is blocked from HMRC access because this VRN exceeds your "
        "subscription quantity. Increase your plan on {1} or contact "
        "support@imorphr.com."
    ).format(frappe.bold(company), settings_link)


def _hmrc_connection_unknown_message(company: str) -> str:
    return _(
        "Unable to verify HMRC connection status for company {0}. Try again later."
    ).format(frappe.bold(company))


def _validate_quantity(quantity: int | str | None) -> int:
    try:
        parsed_quantity = int(quantity or 0)
    except (TypeError, ValueError):
        parsed_quantity = 0

    if parsed_quantity < 1:
        frappe.throw(_("Supported VRN Quantity must be at least 1."))

    return parsed_quantity


def _resolve_subscribe_keys(settings) -> dict[str, str]:
    private_key = settings.get_private_key()
    key_id = settings.mtd_connector_key_id
    public_key = settings.mtd_connector_public_key

    if private_key and key_id and public_key:
        return {
            "kid": key_id,
            "private_key_pem": private_key,
            "public_key_pem": public_key,
        }

    private_key_pem, public_key_pem = MTDConnectorCrypto.generate_rsa_key_pair()
    return {
        "kid": MTDConnectorCrypto.make_key_id(),
        "private_key_pem": private_key_pem,
        "public_key_pem": public_key_pem,
    }


def _site_base_url() -> str:
    return get_url().rstrip("/")


def _settings_redirect_url() -> str:
    return get_url(SETTINGS_FORM_PATH)


def _company_mtd_setting_redirect_url(company: str) -> str:
    return get_url(f"{COMPANY_MTD_SETTING_FORM_PATH}/{quote(company)}")


GOV_TEST_SCENARIO_HEADER = "Gov-Test-Scenario"


def _get_incoming_gov_test_scenario_header() -> str | None:
    request = getattr(frappe.local, "request", None)
    if not request:
        return None

    value = request.headers.get(GOV_TEST_SCENARIO_HEADER)
    if not value:
        return None

    value = value.strip()
    return value or None


def _build_hmrc_vat_jwt_headers(
    private_key_pem: str,
    *,
    kid: str,
    tenant_id: str,
    plan_id: str,
    scope: str,
) -> dict[str, str]:
    from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import (
        FraudPreventionHeaderBuilderFactory,
    )

    token = MTDConnectorCrypto.build_jwt(
        private_key_pem,
        kid=kid,
        tenant_id=tenant_id,
        plan_id=plan_id,
        scope=scope,
    )
    headers = (
        FraudPreventionHeaderBuilderFactory.create()
        .set_all_fraud_prevention_headers()
        .build()
    )
    headers["Authorization"] = f"Bearer {token}"

    gov_test_scenario = _get_incoming_gov_test_scenario_header()
    if gov_test_scenario:
        headers[GOV_TEST_SCENARIO_HEADER] = gov_test_scenario

    return headers


class MTDConnectorCrypto:
    @staticmethod
    def generate_rsa_key_pair() -> tuple[str, str]:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")
        public_pem = (
            private_key.public_key()
            .public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode("utf-8")
        )
        return private_pem, public_pem

    @staticmethod
    def make_key_id() -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"frappe-mtd-{stamp}-{secrets.token_hex(4)}"

    @staticmethod
    def sign_rs256(private_key_pem: str, signing_input: str) -> str:
        private_key = serialization.load_pem_private_key(
            private_key_pem.encode("utf-8"), password=None
        )
        signature = private_key.sign(
            signing_input.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return MTDConnectorCrypto._base64url(signature)

    @staticmethod
    def sign_challenge(
        private_key_pem: str, subscription_session_id: str, challenge: str
    ) -> str:
        return MTDConnectorCrypto.sign_rs256(
            private_key_pem,
            f"{subscription_session_id}.{challenge}",
        )

    @staticmethod
    def build_jwt(
        private_key_pem: str,
        *,
        kid: str,
        tenant_id: str,
        scope: str,
        plan_id: str | None = None,
        ttl_seconds: int = 300,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": _site_base_url(),
            "tenant_id": tenant_id,
            "scope": scope,
            "iat": now,
            "exp": now + ttl_seconds,
            "jti": str(uuid.uuid4()),
        }
        if plan_id:
            payload["plan_id"] = plan_id

        header = {"alg": "RS256", "typ": "JWT", "kid": kid}
        header_segment = MTDConnectorCrypto._base64url(
            json.dumps(header, separators=(",", ":")).encode("utf-8")
        )
        payload_segment = MTDConnectorCrypto._base64url(
            json.dumps(payload, separators=(",", ":")).encode("utf-8")
        )
        signing_input = f"{header_segment}.{payload_segment}"
        return f"{signing_input}.{MTDConnectorCrypto.sign_rs256(private_key_pem, signing_input)}"

    @staticmethod
    def _base64url(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


class MTDConnectorChallengeNonce:
    TTL_SECONDS = 300

    @staticmethod
    def generate() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def cache_key(nonce: str) -> str:
        return f"mtd_connector:challenge_nonce:{nonce}"

    @staticmethod
    def cache(nonce: str, metadata: dict[str, str]) -> None:
        frappe.cache().set_value(
            MTDConnectorChallengeNonce.cache_key(nonce),
            frappe.as_json(metadata),
            expires_in_sec=MTDConnectorChallengeNonce.TTL_SECONDS,
        )

    @staticmethod
    def pop(nonce: str) -> dict[str, str] | None:
        cache = frappe.cache()
        cache_key = MTDConnectorChallengeNonce.cache_key(nonce)
        raw_value = cache.get_value(cache_key)
        if raw_value:
            cache.delete_value(cache_key)
            return frappe.parse_json(raw_value)
        return None


class MTDConnectorHTTPClient:
    REQUEST_TIMEOUT_SECONDS = 60

    @staticmethod
    def parse_error_response(response) -> tuple[str, str]:
        from making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser import (
            MTDConnectorErrorParser,
        )

        error = MTDConnectorErrorParser.from_response(response)
        return error.code, error.message

    @staticmethod
    def raise_for_error_response(response) -> None:
        from making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser import (
            MTDConnectorErrorParser,
        )

        MTDConnectorErrorParser.raise_for_response(response)

    @staticmethod
    def get(url: str, **kwargs) -> dict[str, Any]:
        return MTDConnectorHTTPClient._request("GET", url, **kwargs)

    @staticmethod
    def post(url: str, **kwargs) -> dict[str, Any]:
        return MTDConnectorHTTPClient._request("POST", url, **kwargs)

    @staticmethod
    def _request(method: str, url: str, **kwargs) -> dict[str, Any]:
        try:
            response = requests.request(
                method,
                url,
                timeout=MTDConnectorHTTPClient.REQUEST_TIMEOUT_SECONDS,
                **kwargs,
            )
        except requests.RequestException as exc:
            from making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser import (
                MTDConnectorErrorParser,
            )

            MTDConnectorErrorParser.raise_connection_error(exc)

        if 200 <= response.status_code < 300:
            try:
                return response.json()
            except ValueError:
                from making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser import (
                    MTDConnectorErrorParser,
                )

                MTDConnectorErrorParser.raise_invalid_json_response()

        MTDConnectorHTTPClient.raise_for_error_response(response)
        return {}


class MTDConnectorURLs:
    API_V1_PREFIX = "/api/v1"
    PRODUCT_TAG = "mtd"
    CHALLENGE_CALLBACK_PATH = (
        "/api/method/"
        "making_tax_digital.api.subscription.connector_subscription."
        "connector_challenge"
    )

    def __init__(self, base_url: str | None):
        self.base_url = self.normalize_base_url(base_url)

    @staticmethod
    def normalize_base_url(url: str | None) -> str:
        normalized = (url or "").strip().rstrip("/")
        if not normalized:
            frappe.throw(_("MTD Connector URL is required."))

        if normalized.endswith(MTDConnectorURLs.API_V1_PREFIX):
            normalized = (
                normalized[: -len(MTDConnectorURLs.API_V1_PREFIX)].rstrip("/")
                or normalized
            )

        return normalized

    def api_url(self, path: str) -> str:
        normalized_path = path if path.startswith("/") else f"/{path}"
        return f"{self.base_url}{normalized_path}"

    def plans(self, product_tag: str | None = None) -> str:
        tag = product_tag or self.PRODUCT_TAG
        return f"{self.api_url(f'{self.API_V1_PREFIX}/plans')}?product_tag={tag}"

    def plan(self, plan_id: str) -> str:
        return self.api_url(f"{self.API_V1_PREFIX}/plans/{plan_id}")

    def subscribe(self) -> str:
        return self.api_url(f"{self.API_V1_PREFIX}/tenants/subscribe")

    def subscription_status(self, plan_id: str, *, reconcile_checkout: bool = False) -> str:
        url = self.api_url(
            f"{self.API_V1_PREFIX}/tenants/me/subscriptions/{plan_id}"
        )
        if reconcile_checkout:
            return f"{url}?reconcile_checkout=true"
        return url

    def hmrc_vat_connection_status(self, vrn: str) -> str:
        normalized_vrn = quote((vrn or "").strip(), safe="")
        return self.api_url(
            f"{self.API_V1_PREFIX}/hmrc/vat/{normalized_vrn}/connection-status"
        )

    def hmrc_vat_oauth_start(self, vrn: str) -> str:
        normalized_vrn = quote((vrn or "").strip(), safe="")
        return self.api_url(
            f"{self.API_V1_PREFIX}/hmrc/vat/{normalized_vrn}/oauth/start"
        )

    def hmrc_vat_obligations(self, vrn: str) -> str:
        normalized_vrn = quote((vrn or "").strip(), safe="")
        return self.api_url(
            f"{self.API_V1_PREFIX}/hmrc/vat/{normalized_vrn}/obligations"
        )

    def hmrc_vat_returns(self, vrn: str) -> str:
        normalized_vrn = quote((vrn or "").strip(), safe="")
        return self.api_url(
            f"{self.API_V1_PREFIX}/hmrc/vat/{normalized_vrn}/returns"
        )

    def hmrc_vat_check_vrn(
        self, target_vrn: str, requester_vrn: str | None = None
    ) -> str:
        normalized_target = quote((target_vrn or "").strip(), safe="")

        if requester_vrn:
            normalized_requester = quote((requester_vrn or "").strip(), safe="")
            return self.api_url(
                f"{self.API_V1_PREFIX}/hmrc/vat/{normalized_requester}/check-vrn/{normalized_target}"
            )

        return self.api_url(
            f"{self.API_V1_PREFIX}/hmrc/vat/check-vrn/{normalized_target}"
        )

    def hmrc_vat_fraud_prevention_header_feedback(self, vrn: str) -> str:
        normalized_vrn = quote((vrn or "").strip(), safe="")
        return self.api_url(
            f"{self.API_V1_PREFIX}/hmrc/vat/{normalized_vrn}/fraud-prevention-header-feedback"
        )

    def rotate_public_keys(self) -> str:
        return self.api_url(f"{self.API_V1_PREFIX}/tenants/me/public-keys/rotate")

    def billing_portal(self) -> str:
        return self.api_url(f"{self.API_V1_PREFIX}/tenants/me/billing-portal")
