from unittest.mock import Mock, patch
from urllib.parse import quote

import frappe
from frappe import ValidationError
from frappe.tests.utils import FrappeTestCase

from making_tax_digital.api.mtd import vat
from making_tax_digital.api.mtd.vat import HMRCVATClient

TEST_MTD_CONNECTOR_URL = "https://connector.example.com"

VALID_RETURN_DATA = {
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

ENRICHED_SUBMIT_RESPONSE = {
    "processingDate": "2026-06-15",
    "paymentIndicator": "DD",
    "formBundleNumber": "782583240259",
    "chargeRefNumber": "charge-ref",
    "receiptFieldsFromHmrcResponseHeaders": {
        "receiptId": "receipt-1",
        "receiptTimestamp": "2026-06-15T10:00:00Z",
        "correlationId": "corr-1",
    },
}


class TestHMRCVATClient(FrappeTestCase):
    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.fetch_hmrc_obligations"
    )
    def test_when_fetch_obligations_called_then_connector_helper_is_used(
        self, mock_fetch_hmrc_obligations
    ):
        mock_fetch_hmrc_obligations.return_value = {"obligations": []}
        client = HMRCVATClient.__new__(HMRCVATClient)
        client.company_name = "Test Company"

        result = client.fetch_obligations("2026-01-01", "2026-03-31")

        self.assertEqual(result, {"obligations": []})
        mock_fetch_hmrc_obligations.assert_called_once_with(
            "Test Company",
            "2026-01-01",
            "2026-03-31",
            status=None,
        )

    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.fetch_hmrc_obligations"
    )
    def test_when_fetch_obligations_called_with_invalid_status_then_value_error_is_raised(
        self, mock_fetch_hmrc_obligations
    ):
        client = HMRCVATClient.__new__(HMRCVATClient)
        client.company_name = "Test Company"

        with self.assertRaises(ValueError):
            client.fetch_obligations("2026-01-01", "2026-03-31", status="X")

        mock_fetch_hmrc_obligations.assert_not_called()

    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.submit_hmrc_vat_return"
    )
    def test_when_submit_tax_return_called_then_connector_helper_is_used(
        self, mock_submit_hmrc_vat_return
    ):
        mock_submit_hmrc_vat_return.return_value = ENRICHED_SUBMIT_RESPONSE
        client = HMRCVATClient.__new__(HMRCVATClient)
        client.company_name = "Test Company"

        receipt = client.submit_tax_return(VALID_RETURN_DATA.copy())

        mock_submit_hmrc_vat_return.assert_called_once_with(
            "Test Company", VALID_RETURN_DATA
        )
        self.assertEqual(receipt["form_bundle_number"], "782583240259")
        self.assertEqual(receipt["correlation_id"], "corr-1")

    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.submit_hmrc_vat_return"
    )
    def test_when_submit_tax_return_called_with_missing_key_then_connector_is_not_called(
        self, mock_submit_hmrc_vat_return
    ):
        client = HMRCVATClient.__new__(HMRCVATClient)
        client.company_name = "Test Company"
        invalid_data = VALID_RETURN_DATA.copy()
        invalid_data.pop("periodKey")

        with self.assertRaises(ValueError):
            client.submit_tax_return(invalid_data)

        mock_submit_hmrc_vat_return.assert_not_called()

    def test_when_parse_submit_vat_return_receipt_called_then_enriched_json_is_mapped(self):
        client = HMRCVATClient.__new__(HMRCVATClient)

        receipt = client.parse_submit_vat_return_receipt(ENRICHED_SUBMIT_RESPONSE)

        self.assertEqual(receipt["correlation_id"], "corr-1")
        self.assertEqual(receipt["receipt_id"], "receipt-1")
        self.assertEqual(receipt["receipt_timestamp"], "2026-06-15T10:00:00Z")
        self.assertEqual(receipt["processing_date"], "2026-06-15")
        self.assertEqual(receipt["form_bundle_number"], "782583240259")
        self.assertEqual(receipt["payment_indicator"], "DD")
        self.assertEqual(receipt["charge_ref_number"], "charge-ref")
        self.assertEqual(
            frappe.parse_json(receipt["receipt_json"]), ENRICHED_SUBMIT_RESPONSE
        )

    def test_when_receipt_fields_are_empty_strings_then_parse_maps_them_as_empty(self):
        client = HMRCVATClient.__new__(HMRCVATClient)
        connector_response = {
            "formBundleNumber": "782583240259",
            "receiptFieldsFromHmrcResponseHeaders": {
                "receiptId": "",
                "receiptTimestamp": "",
                "correlationId": "",
            },
        }

        receipt = client.parse_submit_vat_return_receipt(connector_response)

        self.assertEqual(receipt["receipt_id"], "")
        self.assertEqual(receipt["receipt_timestamp"], "")
        self.assertEqual(receipt["correlation_id"], "")
        self.assertEqual(
            frappe.parse_json(receipt["receipt_json"]), connector_response
        )

    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.check_hmrc_vrn"
    )
    def test_when_lookup_called_then_connector_helper_is_used(
        self, mock_check_hmrc_vrn
    ):
        mock_check_hmrc_vrn.return_value = {
            "target": {"vatNumber": "987654321"},
            "consultationNumber": "abc-123",
        }
        client = HMRCVATClient.__new__(HMRCVATClient)
        client.company_name = "Test Company"
        client.vrn = "123456789"

        result = client.lookup("987654321", "111111111")

        self.assertEqual(result["consultationNumber"], "abc-123")
        mock_check_hmrc_vrn.assert_called_once_with(
            "Test Company",
            "987654321",
            requester_vrn="111111111",
        )

    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.check_hmrc_vrn"
    )
    def test_when_lookup_called_without_explicit_vrns_then_simple_check_vrn_is_used(
        self, mock_check_hmrc_vrn
    ):
        mock_check_hmrc_vrn.return_value = {"target": {"vatNumber": "123456789"}}
        client = HMRCVATClient.__new__(HMRCVATClient)
        client.company_name = "Test Company"
        client.vrn = "123456789"

        client.lookup()

        mock_check_hmrc_vrn.assert_called_once_with(
            "Test Company",
            "123456789",
        )


class TestHMRCVATOAuth(FrappeTestCase):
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
        import uuid

        company = f"Test HMRC VAT OAuth Company {uuid.uuid4()}"
        frappe.db.sql(
            """
            INSERT INTO `tabCompany` (name, company_name, default_currency, country, tax_id, creation, modified)
            VALUES (%s, %s, %s, %s, %s, NOW(), NOW())
            """,
            (company, company, "GBP", "United Kingdom", tax_id),
        )
        return company

    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.fetch_hmrc_connection_status"
    )
    def test_when_get_connection_status_called_then_connector_helper_is_used(
        self, mock_fetch_hmrc_connection_status
    ):
        mock_fetch_hmrc_connection_status.return_value = {
            "vrn": "123456789",
            "status": "connected",
            "hmrc_environment": "sandbox",
        }
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
            mtd_connector_plan_id="price_1",
            mtd_connector_key_id="kid-1",
            mtd_connector_private_key="private-pem",
            mtd_connector_public_key="public-pem",
        )

        with patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector._get_company_vrn",
            return_value="123456789",
        ):
            result = HMRCVATClient.get_connection_status("Test Company")

        self.assertEqual(result["status"], "connected")
        mock_fetch_hmrc_connection_status.assert_called_once_with("Test Company")

    @patch(
        "making_tax_digital.imorphr_mtd_connector.mtd_connector.start_hmrc_oauth_for_company"
    )
    def test_when_start_oauth_called_then_connector_helper_is_used(
        self, mock_start_hmrc_oauth_for_company
    ):
        mock_start_hmrc_oauth_for_company.return_value = {
            "authorization_url": "https://test-api.service.hmrc.gov.uk/oauth/authorize?state=abc"
        }

        with patch.object(HMRCVATClient, "get_company", return_value=Mock(tax_id="123456789")):
            client = HMRCVATClient.__new__(HMRCVATClient)
            client.company_name = "Test Company"
            client.vrn = "123456789"
            result = client.start_oauth()

        self.assertIn("authorization_url", result)
        mock_start_hmrc_oauth_for_company.assert_called_once_with("Test Company")

    def test_when_hmrc_connection_status_is_fetched_then_backend_signs_oauth_read_jwt(self):
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            MTDConnectorCrypto,
        )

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
                "vrn": "123456789",
                "status": "connected",
                "hmrc_environment": "sandbox",
            }
        )

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ) as mock_build_jwt, patch(
            "requests.request", return_value=response
        ) as mock_request:
            result = vat.get_hmrc_connection_status(company=company)

        self.assertEqual(result["status"], "connected")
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

    def test_when_company_has_no_vrn_then_hmrc_connection_status_returns_warning(self):
        company = self._create_company_with_vrn(None)

        with patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector.fetch_hmrc_connection_status"
        ) as mock_fetch_hmrc_connection_status:
            result = vat.get_hmrc_connection_status(company=company)

        mock_fetch_hmrc_connection_status.assert_not_called()
        self.assertEqual(result["vrn"], None)
        self.assertEqual(result["status"], "unknown")
        self.assertIn("VAT Registration Number", result["warning_message"])
        self.assertIn("Tax ID", result["warning_message"])
        self.assertIn(f"/app/company/{quote(company)}", result["warning_message"])

    def test_when_connector_config_is_incomplete_then_hmrc_connection_status_returns_warning(
        self,
    ):
        company = self._create_company_with_vrn("123456789")
        self._set_settings(
            mtd_connector_url="https://connector.example.com",
            mtd_connector_tenant_id="ten_1",
        )

        with patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector.fetch_hmrc_connection_status"
        ) as mock_fetch_hmrc_connection_status:
            result = vat.get_hmrc_connection_status(company=company)

        mock_fetch_hmrc_connection_status.assert_not_called()
        self.assertEqual(result["vrn"], "123456789")
        self.assertEqual(result["status"], "unknown")
        self.assertIn(
            "MTD Connector configuration is incomplete", result["warning_message"]
        )
        self.assertIn("/app/mtd-general-settings", result["warning_message"])

    def test_when_hmrc_connection_status_is_blocked_then_status_is_passthrough(self):
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            MTDConnectorCrypto,
        )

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
                "vrn": "123456789",
                "status": "blocked",
                "hmrc_environment": "sandbox",
            }
        )

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch("requests.request", return_value=response):
            result = vat.get_hmrc_connection_status(company=company)

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["hmrc_environment"], "sandbox")

    def test_when_hmrc_oauth_is_started_then_backend_signs_oauth_manage_jwt(self):
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            MTDConnectorCrypto,
        )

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
            "making_tax_digital.imorphr_mtd_connector.mtd_connector._company_mtd_setting_redirect_url",
            return_value="https://acme.example.com/app/company-mtd-setting/Test%20Company",
        ):
            result = vat.start_hmrc_oauth(company=company)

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
            vat.start_hmrc_oauth(company=company)

        self.assertIn("does not have a valid tax ID (VRN)", str(context.exception))

    def test_when_hmrc_connection_status_request_fails_then_error_is_raised(self):
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            MTDConnectorCrypto,
        )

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

        with patch.object(
            MTDConnectorCrypto, "build_jwt", return_value="jwt-token"
        ), patch("requests.request", return_value=response), self.assertRaises(
            ValidationError
        ) as context:
            vat.get_hmrc_connection_status(company=company)

        self.assertIn("Subscription is not active", str(context.exception))
