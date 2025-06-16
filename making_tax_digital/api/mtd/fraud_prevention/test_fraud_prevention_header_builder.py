from frappe.tests.utils import FrappeTestCase
import uuid
from urllib.parse import quote
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilder

#TODO: Only positive test cases are written. Negative test cases should be written later.
class TestFraudPreventionHeaderBuilder(FrappeTestCase):
    def setUp(self):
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
        self.remote_addr = "23.0.113.150"

    def test_set_connection_method_sets_web_app_via_server(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_connection_method()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_CONNECTION_METHOD], "WEB_APP_VIA_SERVER")

    def test_set_browser_js_user_agent_sets_value(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_browser_js_user_agent()
        self.assertEqual(
            builder.headers[builder.GOV_CLIENT_BROWSER_JS_USER_AGENT],
            self.request_headers["ERPNext-MTD-Gov-Client-Browser-JS-User-Agent"]
        )

    def test_set_device_id_sets_uuid_device_id(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_device_id()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_DEVICE_ID], self.device_id)

    def test_set_multi_factor_sets_empty_string(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_multi_factor()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_MULTI_FACTOR], "")

    def test_set_client_public_ip_sets_ip(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_client_public_ip()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_PUBLIC_IP], "23.219.117.195")   # First public ip present in XFF header

    def test_set_client_public_ip_with_timestamp_sets_ip_and_timestamp(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_client_public_ip_with_timestamp()
        timestamp = builder.headers[builder.GOV_CLIENT_PUBLIC_IP_TIMESTAMP]

        self.assertEqual(builder.headers[builder.GOV_CLIENT_PUBLIC_IP], "23.219.117.195")   # First public ip present in XFF header
        iso_utc_pattern = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"  # ISO 8601 format: yyyy-MM-ddTHH:mm:ss.sssZ
        self.assertRegex(timestamp, iso_utc_pattern, msg=f"Timestamp '{timestamp}' does not match expected format yyyy-MM-ddTHH:mm:ss.sssZ")

    def test_set_client_public_port_sets_empty_string(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_client_public_port()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_PUBLIC_PORT], "")

    def test_set_client_screens_sets_value(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_client_screens()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_SCREENS], self.request_headers["ERPNext-MTD-Gov-Client-Screens"])

    def test_set_client_timezone_sets_value(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_client_timezone()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_TIMEZONE], self.request_headers["ERPNext-MTD-Gov-Client-Timezone"])

    def test_set_client_user_ids_sets_encoded_value(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_client_user_ids()
        self.assertEqual(
            builder.headers[builder.GOV_CLIENT_USER_IDS],
            f"my-application={quote(self.user)}"
        )

    def test_set_client_window_size_sets_value(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_client_window_size()
        self.assertEqual(builder.headers[builder.GOV_CLIENT_WINDOW_SIZE], self.request_headers["ERPNext-MTD-Gov-Client-Window-Size"])

    def test_set_vendor_forwarded_hops_sets_string_or_empty(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_vendor_forwarded_hops()
        forwarded_value = builder.headers[builder.GOV_VENDOR_FORWARDED]
        expected = ",".join([
            f"by=23.0.113.150&for=23.219.117.195",  # by server for client
            f"by=150.172.238.178&for=23.219.117.195",
            f"by=23.0.113.150&for=150.172.238.178"
        ])

        self.assertEqual(forwarded_value, expected)

    def test_set_vendor_license_ids_sets_empty(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_vendor_license_ids()
        self.assertEqual(builder.headers[builder.GOV_VENDOR_LICENSE_IDS], "")

    def test_set_vendor_product_name_sets_value(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_vendor_product_name()
        self.assertEqual(builder.headers[builder.GOV_VENDOR_PRODUCT_NAME], quote(builder.COMPANY_NAME))

    def test_set_vendor_public_ip_sets_value(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_vendor_public_ip()
        self.assertEqual(builder.headers[builder.GOV_VENDOR_PUBLIC_IP], self.remote_addr)

    def test_set_vendor_version_sets_expected_format(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_vendor_version()
        value = builder.headers[builder.GOV_VENDOR_VERSION]
        self.assertTrue(value.startswith(builder.APP_NAME + "="))
        version_part = value[len(f"{builder.APP_NAME}="):]
        semver_pattern = r"^\d+\.\d+\.\d+([+-][0-9A-Za-z\.-]+)?$"
        self.assertRegex(version_part, semver_pattern)

    def test_set_all_fraud_prevention_headers_executes_successfully(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        builder.set_all_fraud_prevention_headers()
        all_keys = builder.headers.keys()
        expected_keys = [
            builder.GOV_CLIENT_CONNECTION_METHOD,
            builder.GOV_CLIENT_BROWSER_JS_USER_AGENT,
            builder.GOV_CLIENT_DEVICE_ID,
            builder.GOV_CLIENT_MULTI_FACTOR,
            builder.GOV_CLIENT_PUBLIC_IP,
            builder.GOV_CLIENT_PUBLIC_IP_TIMESTAMP,
            builder.GOV_CLIENT_PUBLIC_PORT,
            builder.GOV_CLIENT_SCREENS,
            builder.GOV_CLIENT_TIMEZONE,
            builder.GOV_CLIENT_USER_IDS,
            builder.GOV_CLIENT_WINDOW_SIZE,
            builder.GOV_VENDOR_FORWARDED,
            builder.GOV_VENDOR_LICENSE_IDS,
            builder.GOV_VENDOR_PRODUCT_NAME,
            builder.GOV_VENDOR_PUBLIC_IP,
            builder.GOV_VENDOR_VERSION,
        ]
        for key in expected_keys:
            self.assertIn(key, all_keys)

    def test_build_returns_correct_headers(self):
        builder = FraudPreventionHeaderBuilder(self.user, self.request_headers, self.cookies, self.remote_addr)
        headers = builder.set_all_fraud_prevention_headers().build()
        self.assertIsInstance(headers, dict)
        self.assertEqual(len(headers), 16)
        expected_keys = [
            builder.GOV_CLIENT_CONNECTION_METHOD,
            builder.GOV_CLIENT_BROWSER_JS_USER_AGENT,
            builder.GOV_CLIENT_DEVICE_ID,
            builder.GOV_CLIENT_MULTI_FACTOR,
            builder.GOV_CLIENT_PUBLIC_IP,
            builder.GOV_CLIENT_PUBLIC_IP_TIMESTAMP,
            builder.GOV_CLIENT_PUBLIC_PORT,
            builder.GOV_CLIENT_SCREENS,
            builder.GOV_CLIENT_TIMEZONE,
            builder.GOV_CLIENT_USER_IDS,
            builder.GOV_CLIENT_WINDOW_SIZE,
            builder.GOV_VENDOR_FORWARDED,
            builder.GOV_VENDOR_LICENSE_IDS,
            builder.GOV_VENDOR_PRODUCT_NAME,
            builder.GOV_VENDOR_PUBLIC_IP,
            builder.GOV_VENDOR_VERSION,
        ]
        for key in expected_keys:
            self.assertIn(key, headers)
