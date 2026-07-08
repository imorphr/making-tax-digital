from unittest.mock import Mock, patch

from frappe.tests.utils import FrappeTestCase

from making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser import (
    MAX_HMRC_ERRORS,
    MTDConnectorError,
    MTDConnectorErrorParser,
)


class TestMTDConnectorErrorParser(FrappeTestCase):
    def _mock_response(self, status_code=400, payload=None, text=""):
        response = Mock()
        response.status_code = status_code
        response.text = text
        response.json.return_value = payload or {}
        return response

    def test_when_error_has_no_details_then_message_is_single_line(self):
        error = MTDConnectorError(
            code="hmrc.not_connected",
            message="HMRC is not connected for this VRN.",
        )

        message = MTDConnectorErrorParser.format_message(error)
        title = MTDConnectorErrorParser.format_title(error)

        self.assertEqual(
            message,
            "HMRC is not connected for this VRN. (hmrc.not_connected)",
        )
        self.assertEqual(title, "HMRC Error")

    def test_when_hmrc_details_are_present_then_hmrc_line_is_shown_first(self):
        error = MTDConnectorError(
            code="hmrc.validation_failed",
            message="HMRC rejected the request",
            details={
                "hmrc_code": "BAD_REQUEST",
                "hmrc_message": "Bad request",
            },
        )

        message = MTDConnectorErrorParser.format_message(error)
        title = MTDConnectorErrorParser.format_title(error)

        self.assertEqual(
            message,
            "Bad request (BAD_REQUEST)\n"
            "HMRC rejected the request (hmrc.validation_failed)",
        )
        self.assertEqual(title, "HMRC BAD_REQUEST")

    def test_when_hmrc_errors_are_present_then_each_error_is_included_with_path(self):
        error = MTDConnectorError(
            code="hmrc.validation_failed",
            message="HMRC rejected the request",
            details={
                "hmrc_code": "BAD_REQUEST",
                "hmrc_message": "Bad request",
                "hmrc_errors": [
                    {
                        "code": "VRN_INVALID",
                        "message": "The provided VRN is invalid",
                        "path": "/vrn",
                    },
                    {
                        "code": "MISSING_FIELD",
                        "message": "This field is required",
                        "path": "/periodKey",
                    },
                ],
            },
        )

        message = MTDConnectorErrorParser.format_message(error)

        self.assertEqual(
            message,
            "Bad request (BAD_REQUEST)\n"
            "HMRC rejected the request (hmrc.validation_failed)\n"
            "The provided VRN is invalid (VRN_INVALID, /vrn)\n"
            "This field is required (MISSING_FIELD, /periodKey)",
        )

    def test_when_hmrc_errors_exceed_cap_then_overflow_message_is_appended(self):
        hmrc_errors = [
            {
                "code": f"ERROR_{index}",
                "message": f"Message {index}",
                "path": f"/field/{index}",
            }
            for index in range(MAX_HMRC_ERRORS + 3)
        ]
        error = MTDConnectorError(
            code="hmrc.validation_failed",
            message="HMRC rejected the request",
            details={
                "hmrc_code": "BAD_REQUEST",
                "hmrc_message": "Bad request",
                "hmrc_errors": hmrc_errors,
            },
        )

        message = MTDConnectorErrorParser.format_message(error)
        lines = message.splitlines()

        self.assertEqual(len(lines), 2 + MAX_HMRC_ERRORS + 1)
        self.assertEqual(lines[-1], "... and 3 more HMRC errors")

    def test_when_only_hmrc_errors_are_present_then_connector_line_comes_first(self):
        error = MTDConnectorError(
            code="hmrc.validation_failed",
            message="HMRC rejected the request",
            details={
                "hmrc_errors": [
                    {
                        "code": "FORMAT_VRN",
                        "message": "The provided VRN is invalid",
                    }
                ]
            },
        )

        message = MTDConnectorErrorParser.format_message(error)

        self.assertEqual(
            message,
            "HMRC rejected the request (hmrc.validation_failed)\n"
            "The provided VRN is invalid (FORMAT_VRN)",
        )

    def test_when_validation_fields_are_present_then_each_field_is_included(self):
        error = MTDConnectorError(
            code="validation.invalid_params",
            message="Invalid request parameters",
            details={
                "fields": {
                    "from": "must be a valid ISO date",
                    "vrn": "is required",
                }
            },
        )

        message = MTDConnectorErrorParser.format_message(error)
        title = MTDConnectorErrorParser.format_title(error)

        self.assertEqual(
            message,
            "Invalid request parameters (validation.invalid_params)\n"
            "must be a valid ISO date (from)\n"
            "is required (vrn)",
        )
        self.assertEqual(title, "Validation Error")

    def test_when_oauth_details_are_present_then_oauth_lines_are_included(self):
        error = MTDConnectorError(
            code="hmrc.token_refresh_failed",
            message="HMRC token refresh failed",
            details={
                "oauth_error": "invalid_grant",
                "oauth_error_description": "Token has been revoked",
            },
        )

        message = MTDConnectorErrorParser.format_message(error)

        self.assertEqual(
            message,
            "HMRC token refresh failed (hmrc.token_refresh_failed)\n"
            "invalid_grant (oauth_error)\n"
            "Token has been revoked (oauth_error_description)",
        )

    def test_when_retry_after_seconds_are_present_then_retry_line_is_included(self):
        error = MTDConnectorError(
            code="rate_limit.exceeded",
            message="Rate limit exceeded",
            retry_after_seconds=600,
        )

        message = MTDConnectorErrorParser.format_message(error)
        title = MTDConnectorErrorParser.format_title(error)

        self.assertEqual(
            message,
            "Rate limit exceeded (rate_limit.exceeded)\n"
            "Retry after: 600 seconds",
        )
        self.assertEqual(title, "Rate Limit Exceeded")

    def test_when_hmrc_message_matches_connector_message_then_connector_line_is_skipped(
        self,
    ):
        error = MTDConnectorError(
            code="hmrc.forbidden",
            message="The remote endpoint has indicated that the Trader is insolvent",
            details={
                "hmrc_code": "RULE_INSOLVENT_TRADER",
                "hmrc_message": "The remote endpoint has indicated that the Trader is insolvent",
            },
        )

        message = MTDConnectorErrorParser.format_message(error)
        title = MTDConnectorErrorParser.format_title(error)

        self.assertEqual(
            message,
            "The remote endpoint has indicated that the Trader is insolvent (RULE_INSOLVENT_TRADER)",
        )
        self.assertEqual(title, "HMRC RULE_INSOLVENT_TRADER")

    def test_when_hmrc_message_matches_connector_message_case_insensitively_then_connector_line_is_skipped(
        self,
    ):
        error = MTDConnectorError(
            code="hmrc.forbidden",
            message="  Account Is Temporarily Suspended  ",
            details={
                "hmrc_code": "ACCOUNT_SUSPENDEDSA-100201",
                "hmrc_message": "account is temporarily suspended",
            },
        )

        message = MTDConnectorErrorParser.format_message(error)

        self.assertEqual(
            message,
            "account is temporarily suspended (ACCOUNT_SUSPENDEDSA-100201)",
        )

    def test_when_hmrc_extra_is_present_then_it_is_not_shown_to_users(self):
        error = MTDConnectorError(
            code="hmrc.forbidden",
            message="HMRC account suspended",
            details={
                "hmrc_code": "ACCOUNT_SUSPENDEDSA-100201",
                "hmrc_message": "Account is temporarily suspended",
                "hmrc_extra": {"reactivationTimestamp": 1431448640718},
            },
        )

        message = MTDConnectorErrorParser.format_message(error)

        self.assertEqual(
            message,
            "Account is temporarily suspended (ACCOUNT_SUSPENDEDSA-100201)\n"
            "HMRC account suspended (hmrc.forbidden)",
        )
        self.assertNotIn("reactivationTimestamp", message)

    def test_when_response_is_not_json_then_connector_error_is_parsed(self):
        response = self._mock_response(text="upstream unavailable")
        response.json.side_effect = ValueError("not json")

        error = MTDConnectorErrorParser.from_response(response)

        self.assertEqual(error.code, "connector_error")
        self.assertEqual(error.message, "upstream unavailable")

    def test_when_response_is_html_then_user_friendly_connection_message_is_used(self):
        response = self._mock_response(
            status_code=404,
            text="<html><body>Not Found</body></html>",
        )
        response.json.side_effect = ValueError("not json")

        error = MTDConnectorErrorParser.from_response(response)

        self.assertEqual(error.code, "connector_error")
        self.assertIn("MTD Connector URL could not be found", error.message)
        self.assertEqual(
            MTDConnectorErrorParser.format_message(error),
            error.message,
        )

    def test_when_error_message_is_missing_then_user_friendly_message_is_used(self):
        response = self._mock_response(
            status_code=502,
            payload={"error": {"code": "connector_error", "message": ""}},
        )

        error = MTDConnectorErrorParser.from_response(response)

        self.assertIn("unavailable", error.message)
        self.assertEqual(
            MTDConnectorErrorParser.format_title(error),
            "Connection Error",
        )
        self.assertNotIn("(connector_error)", MTDConnectorErrorParser.format_message(error))

    def test_when_raising_connection_error_then_title_and_message_are_user_friendly(self):
        with patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser.frappe.log_error"
        ), patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser.frappe.throw"
        ) as mock_throw:
            MTDConnectorErrorParser.raise_connection_error(
                ConnectionError("Name or service not known")
            )

        mock_throw.assert_called_once()
        thrown_message = mock_throw.call_args.args[0]
        thrown_title = mock_throw.call_args.kwargs["title"]
        self.assertEqual(thrown_title, "Connection Error")
        self.assertIn("Could not reach MTD Connector", thrown_message)
        self.assertIn("Name or service not known", thrown_message)

    def test_when_error_envelope_is_present_then_all_fields_are_parsed(self):
        response = self._mock_response(
            payload={
                "error": {
                    "code": "hmrc.validation_failed",
                    "message": "HMRC rejected the request",
                    "correlation_id": "req_01XYZ",
                    "details": {
                        "hmrc_code": "BAD_REQUEST",
                        "hmrc_message": "Bad request",
                    },
                }
            }
        )

        error = MTDConnectorErrorParser.from_response(response)

        self.assertEqual(error.code, "hmrc.validation_failed")
        self.assertEqual(error.message, "HMRC rejected the request")
        self.assertEqual(error.correlation_id, "req_01XYZ")
        self.assertEqual(error.details["hmrc_code"], "BAD_REQUEST")

    def test_when_raising_for_response_then_title_is_set_and_correlation_id_is_logged_only(
        self,
    ):
        response = self._mock_response(
            payload={
                "error": {
                    "code": "hmrc.validation_failed",
                    "message": "HMRC rejected the request",
                    "correlation_id": "req_01XYZ",
                    "details": {
                        "hmrc_code": "BAD_REQUEST",
                        "hmrc_message": "Bad request",
                    },
                }
            }
        )

        with patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser.frappe.log_error"
        ) as mock_log_error, patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser.frappe.throw"
        ) as mock_throw:
            MTDConnectorErrorParser.raise_for_response(response)

        mock_log_error.assert_called_once()
        logged_payload = mock_log_error.call_args.kwargs["message"]
        self.assertIn("req_01XYZ", logged_payload)

        mock_throw.assert_called_once()
        thrown_message = mock_throw.call_args.args[0]
        thrown_title = mock_throw.call_args.kwargs["title"]
        thrown_as_list = mock_throw.call_args.kwargs.get("as_list")
        self.assertNotIn("req_01XYZ", thrown_message)
        self.assertEqual(thrown_title, "HMRC BAD_REQUEST")
        self.assertTrue(thrown_as_list)
        self.assertEqual(
            thrown_message,
            [
                "Bad request (BAD_REQUEST)",
                "HMRC rejected the request (hmrc.validation_failed)",
            ],
        )

    def test_when_http_client_raises_for_error_response_then_parser_is_used(self):
        from making_tax_digital.imorphr_mtd_connector.mtd_connector import (
            MTDConnectorHTTPClient,
        )

        response = self._mock_response(
            payload={
                "error": {
                    "code": "hmrc.not_connected",
                    "message": "HMRC is not connected for this VRN.",
                }
            }
        )

        with patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser.MTDConnectorErrorParser.raise_for_response"
        ) as mock_raise_for_response:
            MTDConnectorHTTPClient.raise_for_error_response(response)

        mock_raise_for_response.assert_called_once_with(response)

    def test_when_single_line_error_is_thrown_then_as_list_is_not_used(self):
        error = MTDConnectorError(
            code="hmrc.not_connected",
            message="HMRC is not connected for this VRN.",
        )

        with patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser.frappe.log_error"
        ), patch(
            "making_tax_digital.imorphr_mtd_connector.mtd_connector_error_parser.frappe.throw"
        ) as mock_throw:
            MTDConnectorErrorParser.raise_for_response(
                self._mock_response(
                    payload={
                        "error": {
                            "code": error.code,
                            "message": error.message,
                        }
                    }
                )
            )

        mock_throw.assert_called_once_with(
            "HMRC is not connected for this VRN. (hmrc.not_connected)",
            title="HMRC Error",
        )

    def test_when_subscription_error_is_thrown_then_title_uses_subscription_category(self):
        error = MTDConnectorError(
            code="subscription.checkout_expired",
            message="Checkout session has expired.",
        )

        self.assertEqual(
            MTDConnectorErrorParser.format_title(error),
            "Subscription Error",
        )

    def test_when_auth_error_is_thrown_then_title_uses_authentication_category(self):
        error = MTDConnectorError(
            code="auth.invalid_signature",
            message="JWT signature verification failed",
        )

        self.assertEqual(
            MTDConnectorErrorParser.format_title(error),
            "Authentication Error",
        )
