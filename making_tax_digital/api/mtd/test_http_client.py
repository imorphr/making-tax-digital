from unittest.mock import Mock

from frappe import ValidationError
from frappe.tests.utils import FrappeTestCase

from making_tax_digital.api.mtd.http_client import HTTPClient

class TestRaiseHMRCAPIError(FrappeTestCase):
    def setUp(self):
        self.client = HTTPClient("Test Company")

    def test_raise_hmrc_api_error_when_hmrc_response_contains_single_error_should_throw_with_proper_code_and_message(self):
        mock_response = Mock()
        mock_response.json.return_value = {
            "code": "DUPLICATE_VAT_RETURN",
            "message": "Return for this period is already submitted"
        }
        mock_response.status_code = 400

        with self.assertRaises(ValidationError) as context:
            self.client._raise_hmrc_api_error(mock_response)

        self.assertIn("DUPLICATE_VAT_RETURN: Return for this period is already submitted", str(context.exception))

    def test_raise_hmrc_api_error_when_hmrc_response_contains_multiple_errors_should_concatenate_and_throw(self):
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.json.return_value = {
            "code": "BAD_REQUEST",
            "message": "Validation errors",
            "errors": [
                {"code": "MISSING_FIELD", "message": "First name is required", "path": "/firstName"},
                {"code": "INVALID_DATE", "message": "Invalid date", "path": "/dateOfBirth"}
            ]
        }

        expected_msg = (
            "BAD_REQUEST: Validation errors "
            "MISSING_FIELD: First name is required at /firstName\n"
            "INVALID_DATE: Invalid date at /dateOfBirth"
        )

        with self.assertRaises(ValidationError) as context:
            self.client._raise_hmrc_api_error(mock_response)

        self.assertIn(expected_msg, str(context.exception))

    def test_raise_hmrc_api_error_when_response_is_not_json_should_use_raw_text(self):
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.json.side_effect = ValueError("Invalid JSON")
        mock_response.text = "Internal Server Error"

        with self.assertRaises(ValidationError) as context:
            self.client._raise_hmrc_api_error(mock_response)

        self.assertIn("HMRC Error: Internal Server Error", str(context.exception))

    def test_raise_hmrc_api_error_when_404_and_no_message_should_throw_default_message(self):
        mock_response = Mock()
        mock_response.status_code = 404
        mock_response.json.return_value = {}

        with self.assertRaises(ValidationError) as context:
            self.client._raise_hmrc_api_error(mock_response)

        self.assertIn("HMRC Error: Resource not found (404)", str(context.exception))

    def test_raise_hmrc_api_error_when_message_is_date_range_invalid_should_humanize_it(self):
        test_cases = [
            ("DATE_RANGE_INVALID", "HMRC Error: Invalid date range"),
            ("INVALID_DATE_RANGE", "HMRC Error: Invalid date range"),
        ]

        for message, expected_error in test_cases:
            with self.subTest(message=message):
                mock_response = Mock()
                mock_response.status_code = 400
                mock_response.json.return_value = {
                    "message": message
                }

                with self.assertRaises(ValidationError) as context:
                    self.client._raise_hmrc_api_error(mock_response)

                self.assertIn(expected_error, str(context.exception))