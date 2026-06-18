from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from making_tax_digital.api.mtd.vat import HMRCVATClient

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
        "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.fetch_hmrc_obligations"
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
        "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.fetch_hmrc_obligations"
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
        "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.submit_hmrc_vat_return"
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
        "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.submit_hmrc_vat_return"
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
        "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.check_hmrc_vrn"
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
        "making_tax_digital.making_tax_digital.doctype.mtd_general_settings.mtd_connector.check_hmrc_vrn"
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
