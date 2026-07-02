from unittest.mock import Mock, patch

import frappe
from frappe import ValidationError
from frappe.tests.utils import FrappeTestCase

from making_tax_digital.api.subscription import connector_subscription
from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
    MTDConnectorChallengeNonce,
    MTDConnectorCrypto,
    MTDConnectorURLs,
)

CRYPTO = "making_tax_digital.imorphr_mtd_connector.mtd_connector.MTDConnectorCrypto"
NONCE = "making_tax_digital.imorphr_mtd_connector.mtd_connector.MTDConnectorChallengeNonce"

TEST_MTD_CONNECTOR_URL = "https://connector.example.com"


class TestConnectorSubscription(FrappeTestCase):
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
        if not values.get("mtd_connector_url"):
            values["mtd_connector_url"] = TEST_MTD_CONNECTOR_URL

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

        response = connector_subscription.connector_challenge(
            subscription_session_id="session-1",
            challenge="challenge-1",
            challenge_callback_nonce=nonce,
        )

        self.assertEqual(response["kid"], "kid-1")
        self.assertEqual(response["subscription_session_id"], "session-1")
        self.assertEqual(response["challenge"], "challenge-1")
        self.assertTrue(response["signature"])

        with self.assertRaises(ValidationError):
            connector_subscription.connector_challenge(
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
            result = connector_subscription.get_connector_plans()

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
            connector_subscription.get_connector_plans()

        self.assertIn("product_tag required (plans.missing_product_tag)", str(context.exception))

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
            connector_subscription.subscribe(plan_id="price_1", quantity=1)

        mock_generate_rsa_key_pair.assert_called_once()
        settings = frappe.get_single("MTD General Settings")
        self.assertEqual(settings.mtd_connector_key_id, "kid-new")
        self.assertEqual(settings.get_password("mtd_connector_private_key"), "new-private-pem")
        self.assertEqual(settings.mtd_connector_public_key, "new-public-pem")

    def test_when_subscribe_setup_is_committed_then_challenge_callback_reads_keys_in_new_context(self):
        private_key_pem, public_key_pem = MTDConnectorCrypto.generate_rsa_key_pair()
        self._set_settings(mtd_connector_url="https://connector.example.com")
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
        # It is necessary to persist the key data before the challenge callback can read it, 
        # and we want to test that the callback can read the persisted keys in a new context.
        frappe.db.commit() # nosemgrep

        site = frappe.local.site
        user = frappe.session.user
        try:
            frappe.destroy()
            frappe.init(site=site)
            frappe.connect()
            frappe.set_user("Guest")

            response = connector_subscription.connector_challenge(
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
            "making_tax_digital.imorphr_mtd_connector.mtd_connector.frappe.db.commit",
            side_effect=commit_side_effect,
        ), patch("requests.request", side_effect=request_side_effect):
            result = connector_subscription.subscribe(plan_id="price_1", quantity=2)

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
            connector_subscription.subscribe(plan_id="price_missing", quantity=1)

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
                connector_subscription.subscribe(plan_id="price_1", quantity=2)
            result = connector_subscription.subscribe(plan_id="price_1", quantity=2)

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
            result = connector_subscription.get_subscription_status()

        self.assertEqual(result["status"], "ACTIVE")
        self.assertEqual(mock_request.call_args.kwargs["headers"]["Authorization"], "Bearer jwt-token")

    def test_when_status_is_fetched_with_reconcile_checkout_then_query_param_is_sent(self):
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
            result = connector_subscription.get_subscription_status(reconcile_checkout=True)

        self.assertEqual(result["status"], "ACTIVE")
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/tenants/me/subscriptions/price_1?reconcile_checkout=true",
        )

    def test_when_connector_config_is_incomplete_then_subscription_status_is_unknown(self):
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
        )

        result = connector_subscription.get_subscription_status()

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
            result = connector_subscription.get_subscription_status()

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
            result = connector_subscription.rotate_connector_keys()

        self.assertEqual(result["kid"], "kid-new")
        settings = frappe.get_single("MTD General Settings")
        self.assertEqual(settings.mtd_connector_key_id, "kid-new")
        self.assertEqual(settings.get_password("mtd_connector_private_key"), "new-private")
        self.assertEqual(settings.mtd_connector_public_key, "new-public")

    def test_when_billing_portal_url_is_fetched_then_backend_signs_billing_jwt(self):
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
                "portal_url": "https://billing.stripe.com/p/session/test",
                "expires_at": "2026-06-29T12:05:00Z",
            }
        )

        with patch.object(MTDConnectorCrypto, "build_jwt", return_value="jwt-token") as mock_build_jwt, patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = connector_subscription.get_billing_portal_url()

        self.assertEqual(result, {"portal_url": "https://billing.stripe.com/p/session/test"})
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="tenant.billing",
        )
        self.assertEqual(mock_request.call_args.args[0], "POST")
        self.assertIn("/api/v1/tenants/me/billing-portal", mock_request.call_args.args[1])
        self.assertEqual(
            mock_request.call_args.kwargs["json"]["return_url"],
            frappe.utils.get_url("/app/mtd-general-settings"),
        )
        self.assertEqual(
            mock_request.call_args.kwargs["headers"]["Authorization"],
            "Bearer jwt-token",
        )

    def test_when_user_lacks_write_permission_then_billing_portal_is_denied(self):
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )

        with patch.object(frappe, "has_permission", return_value=False), self.assertRaises(
            frappe.PermissionError
        ):
            connector_subscription.get_billing_portal_url()

    def test_when_billing_portal_has_no_stripe_customer_then_error_is_surfaced(self):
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
            payload={
                "error": {
                    "code": "billing.no_stripe_customer",
                    "message": "No Stripe customer for tenant",
                }
            },
        )

        with patch.object(MTDConnectorCrypto, "build_jwt", return_value="jwt-token"), patch(
            "requests.request", return_value=response
        ), self.assertRaises(ValidationError) as context:
            connector_subscription.get_billing_portal_url()

        self.assertIn("billing.no_stripe_customer", str(context.exception))

    def test_when_billing_portal_tenant_is_suspended_then_error_is_surfaced(self):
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
                    "code": "subscription.suspended",
                    "message": "Tenant is suspended",
                }
            },
        )

        with patch.object(MTDConnectorCrypto, "build_jwt", return_value="jwt-token"), patch(
            "requests.request", return_value=response
        ), self.assertRaises(ValidationError) as context:
            connector_subscription.get_billing_portal_url()

        self.assertIn("subscription.suspended", str(context.exception))
