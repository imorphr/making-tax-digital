import base64
import uuid
from unittest.mock import Mock, patch

import frappe
from frappe import ValidationError
from frappe.tests.utils import FrappeTestCase

from making_tax_digital.imorphr_mtd_connector import mtd_connector
from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
    MTDConnectorCrypto,
    MTDConnectorURLs,
)

TEST_MTD_CONNECTOR_URL = "https://connector.example.com"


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

    def test_when_connector_config_is_incomplete_then_error_links_to_mtd_general_settings(self):
        settings = frappe.get_single("MTD General Settings")

        with self.assertRaises(ValidationError) as context:
            mtd_connector._validate_complete_connector_config(settings)

        message = str(context.exception)
        self.assertIn("MTD Connector configuration is incomplete", message)
        self.assertIn("MTD General Settings", message)
        self.assertNotIn("Missing:", message)

        settings_message = mtd_connector._incomplete_connector_config_message()
        self.assertIn(mtd_connector.SETTINGS_FORM_PATH, settings_message)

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

    def test_when_building_billing_portal_url_then_expected_path_is_returned(self):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.billing_portal(),
            "https://connector.example.com/api/v1/tenants/me/billing-portal",
        )

    def test_when_building_subscription_status_url_with_reconcile_checkout_then_query_param_is_included(
        self,
    ):
        urls = MTDConnectorURLs("https://connector.example.com")

        self.assertEqual(
            urls.subscription_status("price_1"),
            "https://connector.example.com/api/v1/tenants/me/subscriptions/price_1",
        )
        self.assertEqual(
            urls.subscription_status("price_1", reconcile_checkout=True),
            "https://connector.example.com/api/v1/tenants/me/subscriptions/price_1?reconcile_checkout=true",
        )

    def test_when_fetching_billing_portal_url_then_backend_signs_billing_jwt(self):
        settings = frappe.get_single("MTD General Settings")
        settings.mtd_connector_url = TEST_MTD_CONNECTOR_URL
        settings.mtd_connector_tenant_id = "ten_1"
        settings.mtd_connector_plan_id = "price_1"
        settings.mtd_connector_key_id = "kid-1"
        settings.mtd_connector_private_key = "private-pem"
        settings.mtd_connector_public_key = "public-pem"
        response = self._mock_response(
            payload={
                "portal_url": "https://billing.stripe.com/p/session/test",
                "expires_at": "2026-06-29T12:05:00Z",
            }
        )

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = mtd_connector.fetch_billing_portal_url(settings)

        self.assertEqual(result["portal_url"], "https://billing.stripe.com/p/session/test")
        mock_build_jwt.assert_called_once_with(
            "private-pem",
            kid="kid-1",
            tenant_id="ten_1",
            plan_id="price_1",
            scope="tenant.billing",
        )
        self.assertEqual(mock_request.call_args.args[0], "POST")
        self.assertEqual(
            mock_request.call_args.args[1],
            "https://connector.example.com/api/v1/tenants/me/billing-portal",
        )
        self.assertEqual(
            mock_request.call_args.kwargs["json"]["return_url"],
            frappe.utils.get_url("/app/mtd-general-settings"),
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

    def test_when_gov_test_scenario_header_is_present_then_it_is_forwarded_to_connector(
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
        response = self._mock_response(payload={"obligations": []})
        mock_builder = Mock()
        mock_builder.set_all_fraud_prevention_headers.return_value = mock_builder
        mock_builder.build.return_value = {
            "Gov-Client-Connection-Method": "WEB_APP_VIA_SERVER"
        }

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch(
            "making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder.FraudPreventionHeaderBuilderFactory.create",
            return_value=mock_builder,
        ), patch(
            "requests.request", return_value=response
        ) as mock_http_request, patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector._get_incoming_gov_test_scenario_header",
            return_value="QUARTERLY_NONE_MET",
        ):
            mtd_connector.fetch_hmrc_obligations(company, "2026-01-01", "2026-03-31")

        request_headers = mock_http_request.call_args.kwargs["headers"]
        self.assertEqual(
            request_headers["Gov-Test-Scenario"], "QUARTERLY_NONE_MET"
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
            "HMRC is not connected for this VRN. (hmrc.not_connected)",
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
            "HMRC is not connected for this VRN. (hmrc.not_connected)",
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
            "HMRC is not connected for this VRN. (hmrc.not_connected)",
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
