import frappe
from frappe.tests.utils import FrappeTestCase, patch
import uuid
from urllib.parse import quote
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilder
from making_tax_digital.api.mtd.fraud_prevention.mfa_login import update_latest_mfa_login
from making_tax_digital.api.mtd.fraud_prevention.server_public_ip_resolver import ServerPublicIPResolver
from making_tax_digital.install import initialize_multi_factor_header_reference_salt

#TODO: Only positive test cases are written. Negative test cases should be written later.
class TestFraudPreventionHeaderBuilder(FrappeTestCase):
    def setUp(self):
        initialize_multi_factor_header_reference_salt()

        self.user = "test_user@example.com"
        self.device_id = str(uuid.uuid4())
        self.request_headers = {
            "ERPNext-MTD-Gov-Client-Browser-JS-User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
            "ERPNext-MTD-Gov-Client-Screens": "width=1920&height=1080&scaling-factor=1&colour-depth=24",
            "ERPNext-MTD-Gov-Client-Timezone": "UTC+05:30",
            "ERPNext-MTD-Gov-Client-Window-Size": "width=1920&height=1000",
            "X-Forwarded-For": "23.219.117.195, 150.172.238.178"
        }
        self.cookies = {
            "ERPNext-MTD-Gov-Client-Device-Id": self.device_id
        }
        self.remote_addr = "172.17.0.1" # private ip
        self.remote_port = "50111"
        self.builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr, self.remote_port)
        self.server_public_ip = ServerPublicIPResolver.get_public_ip()

    def test_set_connection_method_sets_web_app_via_server(self):
        self.builder.set_connection_method()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_CONNECTION_METHOD], "WEB_APP_VIA_SERVER")

    def test_set_browser_js_user_agent_sets_value(self):
        self.builder.set_browser_js_user_agent()
        self.assertEqual(
            self.builder.headers[self.builder.GOV_CLIENT_BROWSER_JS_USER_AGENT],
            self.request_headers["ERPNext-MTD-Gov-Client-Browser-JS-User-Agent"]
        )

    def test_set_device_id_sets_uuid_device_id(self):
        self.builder.set_device_id()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_DEVICE_ID], self.device_id)

    def test_set_multi_factor_sets_empty_string_if_no_2FA(self):
        frappe.db.set_single_value("System Settings", {
            "enable_two_factor_auth": 0
        })
        self.builder.set_multi_factor()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_MULTI_FACTOR], "")

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_set_multi_factor_sets_non_empty_value_if_2FA_enabled(self, mock_should_run_2fa):
        frappe.db.set_single_value("System Settings", {
            "enable_two_factor_auth": 1,
            "two_factor_method": "OTP App"
        })

        # Create a user if not exists
        if not frappe.db.exists("User", self.user):
            user = frappe.new_doc("User")
            user.update({
                "email": self.user,
                "first_name": "Test",
                "last_name": "MFA",
                "enabled": 1
            })
            user.insert(ignore_permissions=True)

        update_latest_mfa_login(self.user)  # Mimic user login with OTP by directly updating "Latest 2FA User Login" record
        self.builder.set_multi_factor()
        self.assertIsNotNone(self.builder.headers[self.builder.GOV_CLIENT_MULTI_FACTOR])
        self.assertIn("type=", self.builder.headers[self.builder.GOV_CLIENT_MULTI_FACTOR])
        self.assertIn("timestamp=", self.builder.headers[self.builder.GOV_CLIENT_MULTI_FACTOR])
        self.assertIn("unique-reference=", self.builder.headers[self.builder.GOV_CLIENT_MULTI_FACTOR])

    def test_set_client_public_ip_sets_ip(self):
        self.builder.set_client_public_ip()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_PUBLIC_IP], "23.219.117.195")   # First public ip present in XFF header

    def test_set_client_public_ip_with_timestamp_sets_ip_and_timestamp(self):
        self.builder.set_client_public_ip_with_timestamp()
        timestamp = self.builder.headers[self.builder.GOV_CLIENT_PUBLIC_IP_TIMESTAMP]

        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_PUBLIC_IP], "23.219.117.195")   # First public ip present in XFF header
        iso_utc_pattern = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"  # ISO 8601 format: yyyy-MM-ddTHH:mm:ss.sssZ
        self.assertRegex(timestamp, iso_utc_pattern, msg=f"Timestamp '{timestamp}' does not match expected format yyyy-MM-ddTHH:mm:ss.sssZ")

    def test_set_client_public_port_when_x_client_port_header_is_present_should_use_header_value(self):
        self.builder.client_request_headers["X-Client-Port"] = "44321"
        self.builder.set_client_public_port()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_PUBLIC_PORT], "44321")

    def test_set_client_public_port_when_x_client_port_header_is_missing_should_fallback_to_remote_port(self):
        self.builder.set_client_public_port()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_PUBLIC_PORT], "50111")

    def test_set_client_public_port_when_both_header_and_remote_port_are_missing_should_set_empty_value(self):
        self.builder.remote_port = None
        self.builder.set_client_public_port()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_PUBLIC_PORT], "")

    def test_set_client_screens_sets_value(self):
        self.builder.set_client_screens()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_SCREENS], self.request_headers["ERPNext-MTD-Gov-Client-Screens"])

    def test_set_client_timezone_sets_value(self):
        self.builder.set_client_timezone()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_TIMEZONE], self.request_headers["ERPNext-MTD-Gov-Client-Timezone"])

    def test_set_client_user_ids_sets_encoded_value(self):
        self.builder.set_client_user_ids()
        self.assertEqual(
            self.builder.headers[self.builder.GOV_CLIENT_USER_IDS],
            f"{self.builder.HMRC_REGISTERED_APP_NAME}={quote(self.user)}"
        )

    def test_set_client_window_size_sets_value(self):
        self.builder.set_client_window_size()
        self.assertEqual(self.builder.headers[self.builder.GOV_CLIENT_WINDOW_SIZE], self.request_headers["ERPNext-MTD-Gov-Client-Window-Size"])

    def test_set_vendor_forwarded_hops_sets_string_or_empty(self):
        self.builder.set_vendor_forwarded_hops()
        forwarded_value = self.builder.headers[self.builder.GOV_VENDOR_FORWARDED]
        expected = ",".join([
            f"by={self.server_public_ip}&for=23.219.117.195",  # by server for client
            f"by=150.172.238.178&for=23.219.117.195",
            f"by={self.server_public_ip}&for=150.172.238.178"
        ])

        self.assertEqual(forwarded_value, expected)

    def test_set_vendor_license_ids_sets_empty(self):
        self.builder.set_vendor_license_ids()
        self.assertEqual(self.builder.headers[self.builder.GOV_VENDOR_LICENSE_IDS], "")

    def test_set_vendor_product_name_sets_value(self):
        self.builder.set_vendor_product_name()
        self.assertEqual(self.builder.headers[self.builder.GOV_VENDOR_PRODUCT_NAME], quote(self.builder.HMRC_REGISTERED_APP_NAME))

    def test_set_vendor_public_ip_sets_value(self):
        self.builder.set_vendor_public_ip()
        self.assertEqual(self.builder.headers[self.builder.GOV_VENDOR_PUBLIC_IP], self.server_public_ip)

    def test_set_vendor_version_sets_expected_format(self):
        self.builder.set_vendor_version()
        value = self.builder.headers[self.builder.GOV_VENDOR_VERSION]
        self.assertTrue(value.startswith(self.builder.APP_NAME + "="))
        version_part = value[len(f"{self.builder.APP_NAME}="):]
        semver_pattern = r"^\d+\.\d+\.\d+([+-][0-9A-Za-z\.-]+)?$"
        self.assertRegex(version_part, semver_pattern)

    def test_set_all_fraud_prevention_headers_executes_successfully(self):
        self.builder.set_all_fraud_prevention_headers()
        all_keys = self.builder.headers.keys()
        expected_keys = [
            self.builder.GOV_CLIENT_CONNECTION_METHOD,
            self.builder.GOV_CLIENT_BROWSER_JS_USER_AGENT,
            self.builder.GOV_CLIENT_DEVICE_ID,
            self.builder.GOV_CLIENT_MULTI_FACTOR,
            self.builder.GOV_CLIENT_PUBLIC_IP,
            self.builder.GOV_CLIENT_PUBLIC_IP_TIMESTAMP,
            self.builder.GOV_CLIENT_PUBLIC_PORT,
            self.builder.GOV_CLIENT_SCREENS,
            self.builder.GOV_CLIENT_TIMEZONE,
            self.builder.GOV_CLIENT_USER_IDS,
            self.builder.GOV_CLIENT_WINDOW_SIZE,
            self.builder.GOV_VENDOR_FORWARDED,
            self.builder.GOV_VENDOR_LICENSE_IDS,
            self.builder.GOV_VENDOR_PRODUCT_NAME,
            self.builder.GOV_VENDOR_PUBLIC_IP,
            self.builder.GOV_VENDOR_VERSION,
        ]
        for key in expected_keys:
            self.assertIn(key, all_keys)

    def test_build_returns_correct_headers(self):
        headers = self.builder.set_all_fraud_prevention_headers().build()
        self.assertIsInstance(headers, dict)
        self.assertEqual(len(headers), 16)
        expected_keys = [
            self.builder.GOV_CLIENT_CONNECTION_METHOD,
            self.builder.GOV_CLIENT_BROWSER_JS_USER_AGENT,
            self.builder.GOV_CLIENT_DEVICE_ID,
            self.builder.GOV_CLIENT_MULTI_FACTOR,
            self.builder.GOV_CLIENT_PUBLIC_IP,
            self.builder.GOV_CLIENT_PUBLIC_IP_TIMESTAMP,
            self.builder.GOV_CLIENT_PUBLIC_PORT,
            self.builder.GOV_CLIENT_SCREENS,
            self.builder.GOV_CLIENT_TIMEZONE,
            self.builder.GOV_CLIENT_USER_IDS,
            self.builder.GOV_CLIENT_WINDOW_SIZE,
            self.builder.GOV_VENDOR_FORWARDED,
            self.builder.GOV_VENDOR_LICENSE_IDS,
            self.builder.GOV_VENDOR_PRODUCT_NAME,
            self.builder.GOV_VENDOR_PUBLIC_IP,
            self.builder.GOV_VENDOR_VERSION,
        ]
        for key in expected_keys:
            self.assertIn(key, headers)
