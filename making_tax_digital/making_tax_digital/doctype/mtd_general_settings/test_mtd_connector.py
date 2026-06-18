import base64
import uuid
from unittest.mock import Mock, patch

import frappe
from frappe import ValidationError
from frappe.tests.utils import FrappeTestCase

from making_tax_digital.making_tax_digital.doctype.mtd_general_settings import mtd_connector
from making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector import (
    MTDConnectorChallengeNonce,
    MTDConnectorCrypto,
    MTDConnectorURLs,
)

CRYPTO = "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.MTDConnectorCrypto"
NONCE = "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.MTDConnectorChallengeNonce"


class TestMTDConnector(FrappeTestCase):
    def setUp(self):
        self.settings = frappe.get_single("MTD General Settings")
        self.original_values = {
            "mtd_connector_url": self.settings.mtd_connector_url,
            "mtd_connector_tenant_id": self.settings.mtd_connector_tenant_id,
            "mtd_connector_plan_id": self.settings.mtd_connector_plan_id,
            "mtd_connector_vrn_quantity": self.settings.mtd_connector_vrn_quantity,
            "mtd_connector_key_id": self.settings.mtd_connector_key_id,
            "mtd_connector_private_key": self.settings.get_password(
                "mtd_connector_private_key", raise_exception=False
            ),
            "mtd_connector_public_key": self.settings.mtd_connector_public_key,
        }
        self._set_settings(
            mtd_connector_url=None,
            mtd_connector_tenant_id=None,
            mtd_connector_plan_id=None,
            mtd_connector_vrn_quantity=1,
            mtd_connector_key_id=None,
            mtd_connector_private_key=None,
            mtd_connector_public_key=None,
        )

    def tearDown(self):
        self._set_settings(**self.original_values)

    def _set_settings(self, **values):
        settings = frappe.get_single("MTD General Settings")
        for key, value in values.items():
            setattr(settings, key, value)
        settings.save(ignore_permissions=True)

    def _mock_response(self, status_code=200, payload=None, text=""):
        response = Mock()
        response.status_code = status_code
        response.text = text
        response.json.return_value = payload or {}
        return response

    def _create_company_with_vrn(self, tax_id: str | None) -> str:
        company = f"Test MTD Connector Company {uuid.uuid4()}"
        frappe.db.sql(
            """
            INSERT INTO `tabCompany` (name, company_name, default_currency, country, tax_id, creation, modified)
            VALUES (%s, %s, %s, %s, %s, NOW(), NOW())
            """,
            (company, company, "GBP", "United Kingdom", tax_id),
        )
        return company

    def test_when_connector_url_has_api_prefix_then_url_helper_does_not_duplicate_api_prefix(self):
        base = "https://connector.example.com/api/v1/"
        urls = MTDConnectorURLs(base)

        self.assertEqual(
            urls.api_url("/api/v1/plans"),
            "https://connector.example.com/api/v1/plans",
        )

    def test_when_building_hmrc_connection_status_url_then_vrn_is_included_in_path(self):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.hmrc_vat_connection_status("123456789"),
            "https://connector.example.com/api/v1/hmrc/vat/123456789/connection-status",
        )

    def test_when_building_hmrc_oauth_start_url_then_vrn_is_included_in_path(self):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.hmrc_vat_oauth_start("123456789"),
            "https://connector.example.com/api/v1/hmrc/vat/123456789/oauth/start",
        )

    def test_when_building_hmrc_obligations_url_then_vrn_is_included_in_path(self):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.hmrc_vat_obligations("123456789"),
            "https://connector.example.com/api/v1/hmrc/vat/123456789/obligations",
        )

    def test_when_building_hmrc_returns_url_then_vrn_is_included_in_path(self):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.hmrc_vat_returns("123456789"),
            "https://connector.example.com/api/v1/hmrc/vat/123456789/returns",
        )

    def test_when_building_hmrc_check_vrn_url_then_requester_and_target_vrns_are_in_path(
        self,
    ):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.hmrc_vat_check_vrn("987654321", requester_vrn="123456789"),
            "https://connector.example.com/api/v1/hmrc/vat/123456789/check-vrn/987654321",
        )

    def test_when_building_hmrc_check_vrn_url_without_requester_then_target_only_in_path(
        self,
    ):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.hmrc_vat_check_vrn("987654321"),
            "https://connector.example.com/api/v1/hmrc/vat/check-vrn/987654321",
        )

    def test_when_building_hmrc_fraud_prevention_header_feedback_url_then_vrn_is_in_path(
        self,
    ):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.hmrc_vat_fraud_prevention_header_feedback("123456789"),
            "https://connector.example.com/api/v1/hmrc/vat/123456789/fraud-prevention-header-feedback",
        )

    def test_when_building_jwt_then_payload_contains_connector_claims(self):
        private_key_pem, _public_key_pem = MTDConnectorCrypto.generate_rsa_key_pair()

        token = MTDConnectorCrypto.build_jwt(
            private_key_pem,
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="tenant.status",
        )

        _header, payload, _signature = token.split(".")
        padded_payload = payload + ("=" * (-len(payload) % 4))
        claims = frappe.parse_json(base64.urlsafe_b64decode(padded_payload).decode("utf-8"))

        self.assertEqual(claims["tenant_id"], "ten_1")
        self.assertEqual(claims["plan_id"], "price_1")
        self.assertEqual(claims["scope"], "tenant.status")
        self.assertIn("jti", claims)

    def test_when_challenge_nonce_is_valid_then_challenge_is_signed_and_nonce_is_consumed(self):
        private_key_pem, public_key_pem = MTDConnectorCrypto.generate_rsa_key_pair()
        nonce = "nonce-valid"
        self._set_settings(
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key=private_key_pem,
            mtd_connector_public_key=public_key_pem,
        )
        MTDConnectorChallengeNonce.cache(nonce, {"kid": "kid-1"})
        cached_value = frappe.parse_json(
            frappe.cache().get_value(MTDConnectorChallengeNonce.cache_key(nonce))
        )
        self.assertEqual(cached_value, {"kid": "kid-1"})

        response = mtd_connector.connector_challenge(
            subscription_session_id="session-1",
            challenge="challenge-1",
            challenge_callback_nonce=nonce,
        )

        self.assertEqual(response["kid"], "kid-1")
        self.assertEqual(response["subscription_session_id"], "session-1")
        self.assertEqual(response["challenge"], "challenge-1")
        self.assertTrue(response["signature"])

        with self.assertRaises(ValidationError):
            mtd_connector.connector_challenge(
                subscription_session_id="session-1",
                challenge="challenge-1",
                challenge_callback_nonce=nonce,
            )

    def test_when_fetching_plans_then_connector_plan_catalog_is_returned(self):
        self._set_settings(mtd_connector_url="https://connector.example.com")
        response = self._mock_response(
            payload={"plans": [{"plan_id": "price_1", "product_description": "MTD"}]}
        )

        with patch("requests.request", return_value=response) as mock_request:
            result = mtd_connector.get_connector_plans()

        self.assertEqual(result["plans"][0]["plan_id"], "price_1")
        mock_request.assert_called_once()
        self.assertEqual(mock_request.call_args.args[0], "GET")
        self.assertIn("/api/v1/plans?product_tag=mtd", mock_request.call_args.args[1])

    def test_when_connector_returns_error_then_raw_code_and_message_are_surfaced(self):
        self._set_settings(mtd_connector_url="https://connector.example.com")
        response = self._mock_response(
            status_code=422,
            payload={"error": {"code": "plans.missing_product_tag", "message": "product_tag required"}},
        )

        with patch("requests.request", return_value=response), self.assertRaises(ValidationError) as context:
            mtd_connector.get_connector_plans()

        self.assertIn("plans.missing_product_tag: product_tag required", str(context.exception))

    def test_when_subscribe_called_with_incomplete_keys_then_new_keys_are_generated(
        self,
    ):
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_key_id="kid-old",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            status_code=201,
            payload={
                "tenant_id": "ten_1",
                "plan_id": "price_1",
                "quantity": 1,
                "status": "PAYMENT_IN_PROGRESS",
                "checkout_url": "https://checkout.stripe.com/c/pay/session",
            },
        )

        with patch(
            f"{CRYPTO}.make_key_id",
            return_value="kid-new",
        ), patch(
            f"{CRYPTO}.generate_rsa_key_pair",
            return_value=("new-private-pem", "new-public-pem"),
        ) as mock_generate_rsa_key_pair, patch(
            f"{NONCE}.generate",
            return_value="nonce-1",
        ), patch("requests.request", return_value=response):
            mtd_connector.subscribe(plan_id="price_1", quantity=1)

        mock_generate_rsa_key_pair.assert_called_once()
        settings = frappe.get_single("MTD General Settings")
        self.assertEqual(settings.mtd_connector_key_id, "kid-new")
        self.assertEqual(settings.get_password("mtd_connector_private_key"), "new-private-pem")
        self.assertEqual(settings.mtd_connector_public_key, "new-public-pem")

    def test_when_subscribe_setup_is_committed_then_challenge_callback_reads_keys_in_new_context(self):
        private_key_pem, public_key_pem = MTDConnectorCrypto.generate_rsa_key_pair()
        settings = frappe.get_single("MTD General Settings")
        key_data = {
            "kid": "kid-commit-test",
            "private_key_pem": private_key_pem,
            "public_key_pem": public_key_pem,
        }
        settings.save_subscribe_setup(
            plan_id="price_1",
            quantity=1,
            key_data=key_data,
        )
        nonce = "nonce-commit-test"
        MTDConnectorChallengeNonce.cache(nonce, {"kid": key_data["kid"]})
        frappe.db.commit()

        site = frappe.local.site
        user = frappe.session.user
        try:
            frappe.destroy()
            frappe.init(site=site)
            frappe.connect()
            frappe.set_user("Guest")

            response = mtd_connector.connector_challenge(
                subscription_session_id="session-commit-test",
                challenge="challenge-commit-test",
                challenge_callback_nonce=nonce,
            )
        finally:
            frappe.destroy()
            frappe.init(site=site)
            frappe.connect()
            frappe.set_user(user)

        self.assertEqual(response["kid"], "kid-commit-test")
        self.assertTrue(response["signature"])

    @patch(f"{NONCE}.generate")
    @patch(f"{CRYPTO}.make_key_id")
    @patch(f"{CRYPTO}.generate_rsa_key_pair")
    def test_when_subscribe_succeeds_then_setup_is_persisted_before_call_and_tenant_is_saved_after(
        self,
        mock_generate_rsa_key_pair,
        mock_make_key_id,
        mock_generate_nonce,
    ):
        self._set_settings(mtd_connector_url="https://connector.example.com")
        mock_generate_nonce.return_value = "nonce-1"
        mock_make_key_id.return_value = "kid-1"
        mock_generate_rsa_key_pair.return_value = ("private-pem", "public-pem")
        response = self._mock_response(
            status_code=201,
            payload={
                "tenant_id": "ten_1",
                "plan_id": "price_1",
                "quantity": 2,
                "status": "PAYMENT_IN_PROGRESS",
                "checkout_url": "https://checkout.stripe.com/c/pay/session",
                "checkout_expires_at": "2026-06-11T10:00:00Z",
                "subscription_action": "new",
            },
        )

        events = []
        request_kwargs = {}

        def request_side_effect(*args, **kwargs):
            events.append("request")
            request_kwargs.update(kwargs)
            settings = frappe.get_single("MTD General Settings")
            self.assertIsNone(settings.mtd_connector_tenant_id)
            self.assertEqual(settings.mtd_connector_plan_id, "price_1")
            self.assertEqual(settings.mtd_connector_vrn_quantity, 2)
            self.assertEqual(settings.mtd_connector_key_id, "kid-1")
            self.assertEqual(settings.get_password("mtd_connector_private_key"), "private-pem")
            self.assertEqual(settings.mtd_connector_public_key, "public-pem")
            return response

        def commit_side_effect():
            events.append("commit")

        with patch(
            "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.frappe.db.commit",
            side_effect=commit_side_effect,
        ), patch("requests.request", side_effect=request_side_effect):
            result = mtd_connector.subscribe(plan_id="price_1", quantity=2)

        self.assertEqual(events, ["commit", "request"])

        self.assertEqual(result["checkout_url"], "https://checkout.stripe.com/c/pay/session")
        settings = frappe.get_single("MTD General Settings")
        self.assertEqual(settings.mtd_connector_tenant_id, "ten_1")
        self.assertEqual(settings.mtd_connector_plan_id, "price_1")
        self.assertEqual(settings.mtd_connector_vrn_quantity, 2)
        self.assertEqual(settings.mtd_connector_key_id, "kid-1")
        self.assertEqual(settings.get_password("mtd_connector_private_key"), "private-pem")
        self.assertEqual(settings.mtd_connector_public_key, "public-pem")

        request_body = request_kwargs["json"]
        self.assertEqual(request_body["challenge_callback_nonce"], "nonce-1")
        self.assertEqual(request_body["challenge_callback_path"], MTDConnectorURLs.CHALLENGE_CALLBACK_PATH)

    @patch(f"{NONCE}.generate")
    @patch(f"{CRYPTO}.make_key_id")
    @patch(f"{CRYPTO}.generate_rsa_key_pair")
    def test_when_subscribe_fails_then_setup_remains_persisted_without_tenant_id(
        self,
        mock_generate_rsa_key_pair,
        mock_make_key_id,
        mock_generate_nonce,
    ):
        self._set_settings(mtd_connector_url="https://connector.example.com")
        mock_generate_nonce.return_value = "nonce-1"
        mock_make_key_id.return_value = "kid-1"
        mock_generate_rsa_key_pair.return_value = ("private-pem", "public-pem")
        response = self._mock_response(
            status_code=422,
            payload={"error": {"code": "subscription.plan_not_found", "message": "Plan not found"}},
        )

        with patch("requests.request", return_value=response), self.assertRaises(ValidationError):
            mtd_connector.subscribe(plan_id="price_missing", quantity=1)

        settings = frappe.get_single("MTD General Settings")
        self.assertIsNone(settings.mtd_connector_tenant_id)
        self.assertEqual(settings.mtd_connector_plan_id, "price_missing")
        self.assertEqual(settings.mtd_connector_vrn_quantity, 1)
        self.assertEqual(settings.mtd_connector_key_id, "kid-1")
        self.assertEqual(settings.get_password("mtd_connector_private_key"), "private-pem")
        self.assertEqual(settings.mtd_connector_public_key, "public-pem")

    @patch(f"{NONCE}.generate")
    @patch(f"{CRYPTO}.make_key_id")
    @patch(f"{CRYPTO}.generate_rsa_key_pair")
    def test_when_subscribe_is_retried_after_failure_then_persisted_keys_are_reused(
        self,
        mock_generate_rsa_key_pair,
        mock_make_key_id,
        mock_generate_nonce,
    ):
        self._set_settings(mtd_connector_url="https://connector.example.com")
        mock_generate_nonce.side_effect = ["nonce-1", "nonce-2"]
        mock_make_key_id.return_value = "kid-1"
        mock_generate_rsa_key_pair.return_value = ("private-pem", "public-pem")
        failure = self._mock_response(
            status_code=422,
            payload={"error": {"code": "subscription.plan_not_found", "message": "Plan not found"}},
        )
        success = self._mock_response(
            status_code=201,
            payload={
                "tenant_id": "ten_1",
                "plan_id": "price_1",
                "quantity": 2,
                "status": "PAYMENT_IN_PROGRESS",
                "checkout_url": "https://checkout.stripe.com/c/pay/session",
                "checkout_expires_at": "2026-06-11T10:00:00Z",
                "subscription_action": "new",
            },
        )

        with patch("requests.request", side_effect=[failure, success]) as mock_request:
            with self.assertRaises(ValidationError):
                mtd_connector.subscribe(plan_id="price_1", quantity=2)
            result = mtd_connector.subscribe(plan_id="price_1", quantity=2)

        self.assertEqual(result["tenant_id"], "ten_1")
        self.assertEqual(mock_generate_rsa_key_pair.call_count, 1)
        first_body = mock_request.call_args_list[0].kwargs["json"]
        second_body = mock_request.call_args_list[1].kwargs["json"]
        self.assertEqual(first_body["kid"], "kid-1")
        self.assertEqual(second_body["kid"], "kid-1")
        self.assertEqual(first_body["public_key_pem"], "public-pem")
        self.assertEqual(second_body["public_key_pem"], "public-pem")

    def test_when_status_is_fetched_then_backend_signs_jwt_and_calls_connector(self):
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(payload={"status": "ACTIVE", "plan_id": "price_1"})

        with patch.object(MTDConnectorCrypto, "build_jwt", return_value="jwt-token"), patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = mtd_connector.get_subscription_status()

        self.assertEqual(result["status"], "ACTIVE")
        self.assertEqual(mock_request.call_args.kwargs["headers"]["Authorization"], "Bearer jwt-token")

    def test_when_hmrc_connection_status_is_fetched_then_backend_signs_oauth_read_jwt(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            payload={"vrn": "123456789", "connected": True}
        )

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = mtd_connector.get_hmrc_connection_status(company=company)

        self.assertTrue(result["connected"])
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="oauth.read",
        )
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/hmrc/vat/123456789/connection-status",
        )
        self.assertEqual(
            mock_request.call_args.kwargs["headers"]["Authorization"], "Bearer jwt-token"
        )

    def test_when_company_has_no_vrn_then_hmrc_connection_status_is_not_connected(self):
        company = self._create_company_with_vrn(None)

        result = mtd_connector.get_hmrc_connection_status(company=company)

        self.assertEqual(result, {"vrn": None, "connected": False})

    def test_when_connector_config_is_incomplete_then_hmrc_connection_status_is_not_connected(
        self,
    ):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
        )

        result = mtd_connector.get_hmrc_connection_status(company=company)

        self.assertEqual(result, {"vrn": "123456789", "connected": False})

    def test_when_hmrc_oauth_is_started_then_backend_signs_oauth_manage_jwt(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            payload={
                "authorization_url": "https://test-api.service.hmrc.gov.uk/oauth/authorize?state=abc",
                "oauth_session_id": "oauth_01JABC",
                "expires_at": "2026-06-15T12:15:00Z",
            }
        )

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "requests.request", return_value=response
        ) as mock_request, patch(
            "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector._company_mtd_setting_redirect_url",
            return_value="https://acme.example.com/app/company-mtd-setting/Test%20Company",
        ):
            result = mtd_connector.start_hmrc_oauth(company=company)

        self.assertEqual(
            result["authorization_url"],
            "https://test-api.service.hmrc.gov.uk/oauth/authorize?state=abc",
        )
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="oauth.manage",
        )
        self.assertEqual(mock_request.call_args.args[0], "POST")
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/hmrc/vat/123456789/oauth/start",
        )
        request_body = mock_request.call_args.kwargs["json"]
        self.assertEqual(
            request_body["redirect_url"],
            "https://acme.example.com/app/company-mtd-setting/Test%20Company",
        )
        self.assertEqual(
            request_body["scope"],
            "read:vat write:vat",
        )
        self.assertEqual(
            mock_request.call_args.kwargs["headers"]["Authorization"], "Bearer jwt-token"
        )

    def test_when_company_has_no_vrn_then_start_hmrc_oauth_raises_validation_error(self):
        company = self._create_company_with_vrn(None)

        with self.assertRaises(ValidationError) as context:
            mtd_connector.start_hmrc_oauth(company=company)

        self.assertIn("does not have a valid tax ID (VRN)", str(context.exception))

    def test_when_hmrc_obligations_are_fetched_then_backend_signs_vat_read_jwt(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            payload={
                "obligations": [
                    {
                        "periodKey": "26A1",
                        "start": "2026-01-01",
                        "end": "2026-03-31",
                        "due": "2026-05-07",
                        "status": "O",
                    }
                ]
            }
        )
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {
            "Gov-Client-Connection-Method": "WEB_APP_VIA_SERVER"
        }

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = mtd_connector.fetch_hmrc_obligations(
                company, "2026-01-01", "2026-03-31"
            )

        self.assertEqual(len(result["obligations"]), 1)
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="vat.read",
        )
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/hmrc/vat/123456789/obligations",
        )
        self.assertEqual(
            mock_request.call_args.kwargs["params"],
            {"from": "2026-01-01", "to": "2026-03-31"},
        )
        request_headers = mock_request.call_args.kwargs["headers"]
        self.assertEqual(request_headers["Authorization"], "Bearer jwt-token")
        self.assertEqual(
            request_headers["Gov-Client-Connection-Method"], "WEB_APP_VIA_SERVER"
        )

    def test_when_company_has_no_vrn_then_fetch_hmrc_obligations_raises_validation_error(
        self,
    ):
        company = self._create_company_with_vrn(None)

        with self.assertRaises(ValidationError) as context:
            mtd_connector.fetch_hmrc_obligations(company, "2026-01-01", "2026-03-31")

        self.assertIn("does not have a valid tax ID (VRN)", str(context.exception))

    def test_when_obligations_request_fails_then_connector_error_is_surfaced(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            status_code=409,
            payload={
                "error": {
                    "code": "hmrc.not_connected",
                    "message": "HMRC is not connected for this VRN.",
                }
            },
        )
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {}

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch("requests.request", return_value=response), self.assertRaises(
            ValidationError
        ) as context:
            mtd_connector.fetch_hmrc_obligations(company, "2026-01-01", "2026-03-31")

        self.assertIn(
            "hmrc.not_connected: HMRC is not connected for this VRN.",
            str(context.exception),
        )

    def test_when_hmrc_vat_return_is_submitted_then_backend_signs_vat_submit_jwt(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        return_data = {
            "periodKey": "26A1",
            "vatDueSales": 100.0,
            "vatDueAcquisitions": 0.0,
            "totalVatDue": 100.0,
            "vatReclaimedCurrPeriod": 0.0,
            "netVatDue": 100.0,
            "totalValueSalesExVAT": 500.0,
            "totalValuePurchasesExVAT": 0.0,
            "totalValueGoodsSuppliedExVAT": 0.0,
            "totalAcquisitionsExVAT": 0.0,
            "finalised": True,
        }
        enriched_response = {
            "formBundleNumber": "782583240259",
            "receiptFieldsFromHmrcResponseHeaders": {
                "receiptId": "receipt-1",
                "receiptTimestamp": "2026-06-15T10:00:00Z",
                "correlationId": "corr-1",
            },
        }
        response = self._mock_response(payload=enriched_response)
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {
            "Gov-Client-Connection-Method": "WEB_APP_VIA_SERVER"
        }

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = mtd_connector.submit_hmrc_vat_return(company, return_data)

        self.assertEqual(result, enriched_response)
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="vat.submit",
        )
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/hmrc/vat/123456789/returns",
        )
        self.assertEqual(mock_request.call_args.kwargs["json"], return_data)
        request_headers = mock_request.call_args.kwargs["headers"]
        self.assertEqual(request_headers["Authorization"], "Bearer jwt-token")
        self.assertEqual(
            request_headers["Gov-Client-Connection-Method"], "WEB_APP_VIA_SERVER"
        )

    def test_when_company_has_no_vrn_then_submit_hmrc_vat_return_raises_validation_error(
        self,
    ):
        company = self._create_company_with_vrn(None)

        with self.assertRaises(ValidationError) as context:
            mtd_connector.submit_hmrc_vat_return(
                company,
                {
                    "periodKey": "26A1",
                    "vatDueSales": 0.0,
                    "vatDueAcquisitions": 0.0,
                    "totalVatDue": 0.0,
                    "vatReclaimedCurrPeriod": 0.0,
                    "netVatDue": 0.0,
                    "totalValueSalesExVAT": 0.0,
                    "totalValuePurchasesExVAT": 0.0,
                    "totalValueGoodsSuppliedExVAT": 0.0,
                    "totalAcquisitionsExVAT": 0.0,
                    "finalised": True,
                },
            )

        self.assertIn("does not have a valid tax ID (VRN)", str(context.exception))

    def test_when_submit_request_fails_then_connector_error_is_surfaced(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            status_code=409,
            payload={
                "error": {
                    "code": "hmrc.not_connected",
                    "message": "HMRC is not connected for this VRN.",
                }
            },
        )
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {}

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch("requests.request", return_value=response), self.assertRaises(
            ValidationError
        ) as context:
            mtd_connector.submit_hmrc_vat_return(
                company,
                {
                    "periodKey": "26A1",
                    "vatDueSales": 0.0,
                    "vatDueAcquisitions": 0.0,
                    "totalVatDue": 0.0,
                    "vatReclaimedCurrPeriod": 0.0,
                    "netVatDue": 0.0,
                    "totalValueSalesExVAT": 0.0,
                    "totalValuePurchasesExVAT": 0.0,
                    "totalValueGoodsSuppliedExVAT": 0.0,
                    "totalAcquisitionsExVAT": 0.0,
                    "finalised": True,
                },
            )

        self.assertIn(
            "hmrc.not_connected: HMRC is not connected for this VRN.",
            str(context.exception),
        )

    def test_when_hmrc_vrn_is_checked_then_backend_signs_vat_read_jwt(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        lookup_response = {
            "target": {"name": "Example Ltd", "vatNumber": "987654321"},
            "consultationNumber": "abc-123",
        }
        response = self._mock_response(payload=lookup_response)
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {
            "Gov-Client-Connection-Method": "WEB_APP_VIA_SERVER"
        }

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = mtd_connector.check_hmrc_vrn(
                company, "987654321", requester_vrn="123456789"
            )

        self.assertEqual(result, lookup_response)
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="vat.read",
        )
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/hmrc/vat/123456789/check-vrn/987654321",
        )
        request_headers = mock_request.call_args.kwargs["headers"]
        self.assertEqual(request_headers["Authorization"], "Bearer jwt-token")
        self.assertEqual(
            request_headers["Gov-Client-Connection-Method"], "WEB_APP_VIA_SERVER"
        )

    def test_when_requester_vrn_is_omitted_then_simple_check_vrn_path_is_used(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(payload={"target": {"vatNumber": "987654321"}})
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {}

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch("requests.request", return_value=response) as mock_request:
            mtd_connector.check_hmrc_vrn(company, "987654321")

        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/hmrc/vat/check-vrn/987654321",
        )

    def test_when_company_has_no_vrn_then_check_hmrc_vrn_still_works_for_simple_lookup(self):
        company = self._create_company_with_vrn(None)
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(payload={"target": {"vatNumber": "987654321"}})
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {}

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch("requests.request", return_value=response):
            result = mtd_connector.check_hmrc_vrn(company, "987654321")

        self.assertEqual(result["target"]["vatNumber"], "987654321")

    def test_when_target_vrn_is_missing_then_check_hmrc_vrn_raises_validation_error(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )

        with self.assertRaises(ValidationError) as context:
            mtd_connector.check_hmrc_vrn(company, "   ")

        self.assertIn("Target VRN is required", str(context.exception))

    def test_when_check_vrn_request_fails_then_connector_error_is_surfaced(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            status_code=409,
            payload={
                "error": {
                    "code": "hmrc.not_connected",
                    "message": "HMRC is not connected for this VRN.",
                }
            },
        )
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {}

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch("requests.request", return_value=response), self.assertRaises(
            ValidationError
        ) as context:
            mtd_connector.check_hmrc_vrn(company, "987654321")

        self.assertIn(
            "hmrc.not_connected: HMRC is not connected for this VRN.",
            str(context.exception),
        )

    def test_when_fetching_fraud_prevention_header_feedback_then_uses_vat_read_without_gov_headers(
        self,
    ):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            payload={"requests": [{"path": "/organisations/vat/123456789/obligations"}]}
        )

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = mtd_connector.fetch_hmrc_fraud_prevention_header_feedback(company)

        self.assertEqual(len(result["requests"]), 1)
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="vat.read",
        )
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/hmrc/vat/123456789/fraud-prevention-header-feedback",
        )
        request_headers = mock_request.call_args.kwargs["headers"]
        self.assertEqual(request_headers, {"Authorization": "Bearer jwt-token"})

    def test_when_hmrc_connection_status_request_fails_then_not_connected_is_returned(self):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            status_code=403,
            payload={
                "error": {
                    "code": "subscription.status_forbidden",
                    "message": "Subscription is not active",
                }
            },
        )

        with patch("requests.request", return_value=response):
            result = mtd_connector.get_hmrc_connection_status(company=company)

        self.assertEqual(result, {"vrn": "123456789", "connected": False})

    def test_when_connector_config_is_incomplete_then_subscription_status_is_unknown(self):
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
        )

        result = mtd_connector.get_subscription_status()

        self.assertEqual(result, {"status": "UNKNOWN"})

    def test_when_connector_status_request_fails_then_subscription_status_is_unknown(self):
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )
        response = self._mock_response(
            status_code=422,
            payload={"error": {"code": "subscription.not_found", "message": "Subscription not found"}},
        )

        with patch("requests.request", return_value=response):
            result = mtd_connector.get_subscription_status()

        self.assertEqual(result, {"status": "UNKNOWN"})

    def test_when_rotating_keys_then_new_keys_are_persisted_after_connector_success(self):
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-old",
            mtd_connector_private_key="old-private",
            mtd_connector_public_key="old-public",
        )
        response = self._mock_response(
            payload={
                "tenant_id": "ten_1",
                "kid": "kid-new",
                "previous_kid": "kid-old",
                "grace_period_ends_at": "2026-06-11T10:15:00Z",
            }
        )

        with patch.object(
            MTDConnectorCrypto, "generate_rsa_key_pair", return_value=("new-private", "new-public")
        ), patch.object(MTDConnectorCrypto, "make_key_id", return_value="kid-new"), patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch(
            "requests.request", return_value=response
        ):
            result = mtd_connector.rotate_connector_keys()

        self.assertEqual(result["kid"], "kid-new")
        settings = frappe.get_single("MTD General Settings")
        self.assertEqual(settings.mtd_connector_key_id, "kid-new")
        self.assertEqual(settings.get_password("mtd_connector_private_key"), "new-private")
        self.assertEqual(settings.mtd_connector_public_key, "new-public")
