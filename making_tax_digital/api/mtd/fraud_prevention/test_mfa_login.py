import hashlib
import pytz
from urllib.parse import unquote
import frappe
from frappe.tests.utils import FrappeTestCase, patch
from making_tax_digital.api.mtd.fraud_prevention.mfa_login import get_gov_client_multi_factor_header_value, get_reference_salt, update_latest_mfa_login
from making_tax_digital.install import initialize_multi_factor_header_reference_salt



class TestUpdateLatestMfaLogin(FrappeTestCase):
    TEST_USER = "testuser_update_mfa@example.com"

    def setUp(self):
        initialize_multi_factor_header_reference_salt()

        # Create a user if not exists
        if not frappe.db.exists("User", self.TEST_USER):
            user = frappe.new_doc("User")
            user.update({
                "email": self.TEST_USER,
                "first_name": "Test",
                "last_name": "MFA",
                "enabled": 1
            })
            user.insert(ignore_permissions=True)

        # Enable global 2FA + set method
        frappe.db.set_single_value("System Settings", {
            "enable_two_factor_auth": 1,
            "two_factor_method": "OTP App"
        })

    def tearDown(self):
        if frappe.db.exists("Latest 2FA User Login", self.TEST_USER):
            frappe.delete_doc("Latest 2FA User Login", self.TEST_USER, ignore_permissions=True)

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_update_latest_mfa_login_should_insert_latest_mfa_login_if_2fa_enabled_and_record_for_user_not_present(self, mock_should_run_2fa):
        self.assertFalse(frappe.db.exists("Latest 2FA User Login", self.TEST_USER))     # Ensure no record exists before

        update_latest_mfa_login(self.TEST_USER)

        self.assertTrue(frappe.db.exists("Latest 2FA User Login", self.TEST_USER))      # Should now exist

        doc = frappe.get_doc("Latest 2FA User Login", self.TEST_USER)
        self.assertEqual(doc.user, self.TEST_USER)
        self.assertEqual(doc.method, "OTP App")
        self.assertIsNotNone(doc.latest_2fa_login_time)

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_update_latest_mfa_login_should_update_existing_latest_mfa_login_if_record_for_user_already_exists(self, mock_should_run_2fa):
        frappe.get_doc({                                # Insert initial record manually
            "doctype": "Latest 2FA User Login", 
            "name": self.TEST_USER,
            "user": self.TEST_USER,
            "method": "OTP App",
            "latest_2fa_login_time": frappe.utils.now_datetime()
        }).insert(ignore_permissions=True)

        old_time = frappe.get_value("Latest 2FA User Login", self.TEST_USER, "latest_2fa_login_time")   # Capture timestamp before update
        update_latest_mfa_login(self.TEST_USER) # Call the update function (which should NOT insert new)

        # Ensure still only one record exists
        count = frappe.db.count("Latest 2FA User Login", {"user": self.TEST_USER})
        self.assertEqual(count, 1)

        updated_doc = frappe.get_doc("Latest 2FA User Login", self.TEST_USER)
        self.assertGreater(updated_doc.latest_2fa_login_time, old_time)     # Ensure timestamp updated (should be newer than old)

    def test_update_latest_mfa_login_should_do_nothing_for_guest_user(self):
        update_latest_mfa_login("Guest")
        self.assertFalse(frappe.db.exists("Latest 2FA User Login", "Guest"))

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=False)
    def test_update_latest_mfa_login_should_do_nothing_if_2fa_not_enabled(self, mock_should_run_2fa):
        frappe.db.set_single_value("System Settings", {
            "enable_two_factor_auth": 0     # Temporarily disable 2FA
        })
        
        update_latest_mfa_login(self.TEST_USER)
        self.assertFalse(frappe.db.exists("Latest 2FA User Login", self.TEST_USER))     # Ensure no login record is written

    def test_get_gov_client_multi_factor_header_value_should_return_empty_if_no_2fa_login_record_for_user_present(self):
        header_value = get_gov_client_multi_factor_header_value(self.TEST_USER)
        self.assertEqual(header_value, "")

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_get_gov_client_multi_factor_header_value_should_return_header_for_valid_2fa_login_record(self, mock_should_run_2fa):
        update_latest_mfa_login(self.TEST_USER)
        header = get_gov_client_multi_factor_header_value(self.TEST_USER)

        self.assertIn("type=TOTP", header)          # header should contain type
        self.assertIn("timestamp=", header)         # header should contain timestamp
        self.assertIn("unique-reference=", header)  # header should contain unique reference

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_get_gov_client_multi_factor_header_value_should_have_type_as_TOTP_for_method_OTP_APP(self, mock_should_run_2fa):
        frappe.db.set_single_value("System Settings", {
            "enable_two_factor_auth": 1,
            "two_factor_method": "OTP App"      # Method OTP App
        })
        update_latest_mfa_login(self.TEST_USER)
        expected_type = "TOTP"
        header = get_gov_client_multi_factor_header_value(self.TEST_USER)
        header_type_part = self.extract_part_of_header(header, "type")
        self.assertEqual(header_type_part, expected_type)

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_get_gov_client_multi_factor_header_value_should_have_type_as_AUTH_CODE_for_method_Email(self, mock_should_run_2fa):
        frappe.db.set_single_value("System Settings", {
            "enable_two_factor_auth": 1,
            "two_factor_method": "Email"        # Method Email
        })
        update_latest_mfa_login(self.TEST_USER)
        expected_type = "AUTH_CODE"
        header = get_gov_client_multi_factor_header_value(self.TEST_USER)
        header_type_part = self.extract_part_of_header(header, "type")
        self.assertEqual(header_type_part, expected_type)

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_get_gov_client_multi_factor_header_value_should_have_type_as_AUTH_CODE_for_method_SMS(self, mock_should_run_2fa):
        frappe.db.set_single_value("System Settings", {
            "enable_two_factor_auth": 1,
            "two_factor_method": "SMS"          # Method SMS
        })
        update_latest_mfa_login(self.TEST_USER)
        expected_type = "AUTH_CODE"
        header = get_gov_client_multi_factor_header_value(self.TEST_USER)
        header_type_part = self.extract_part_of_header(header, "type")
        self.assertEqual(header_type_part, expected_type)

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_get_gov_client_multi_factor_header_value_should_have_timestamp_in_utc_according_to_user_last_2fa_login(self, mock_should_run_2fa):
        update_latest_mfa_login(self.TEST_USER)
        doc = frappe.get_doc("Latest 2FA User Login", self.TEST_USER)
        timezone = pytz.timezone(frappe.utils.data.get_system_timezone())
        latest_2fa_login_time = timezone.localize(doc.latest_2fa_login_time)
        latest_2fa_login_time_utc = latest_2fa_login_time.astimezone(pytz.UTC)
        utc_timestamp_str = latest_2fa_login_time_utc.strftime("%Y-%m-%dT%H:%MZ")

        # Act
        header = get_gov_client_multi_factor_header_value(self.TEST_USER)
        timestamp_header_part = self.extract_part_of_header(header, "timestamp")

        # Assert
        self.assertEqual(timestamp_header_part, utc_timestamp_str)

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_get_gov_client_multi_factor_header_value_should_have_unique_reference_hash(self, mock_should_run_2fa):
        salt = get_reference_salt()
        expected_method = "TOTP"
        expected_ref = f"{self.TEST_USER}|{expected_method}|{salt}"
        expected_hash = hashlib.sha256(expected_ref.encode()).hexdigest()

        # Act
        update_latest_mfa_login(self.TEST_USER)
        header = get_gov_client_multi_factor_header_value(self.TEST_USER)
        unique_reference_header_part = self.extract_part_of_header(header, "unique-reference")

        # Assert
        self.assertEqual(unique_reference_header_part, expected_hash)

    @patch("making_tax_digital.api.mtd.fraud_prevention.mfa_login.should_run_2fa", return_value=True)
    def test_get_gov_client_multi_factor_header_value_should_have_same_unique_reference_hash_for_same_user_across_all_logins(self, mock_should_run_2fa):
        update_latest_mfa_login(self.TEST_USER)
        header_after_first_login = get_gov_client_multi_factor_header_value(self.TEST_USER)
        first_login_unique_reference_header_part = self.extract_part_of_header(header_after_first_login, "unique-reference")

        update_latest_mfa_login(self.TEST_USER)
        header_after_second_login = get_gov_client_multi_factor_header_value(self.TEST_USER)
        second_login_unique_reference_header_part = self.extract_part_of_header(header_after_second_login, "unique-reference")

        self.assertIsNotNone(first_login_unique_reference_header_part)
        self.assertIsNotNone(second_login_unique_reference_header_part)
        self.assertEqual(first_login_unique_reference_header_part, second_login_unique_reference_header_part)
       
    def extract_part_of_header(self, header, part_identifier):
        for part in header.split("&"):
            if part.startswith(part_identifier):
                value = part.split("=", 1)[1]
                return unquote(value)
        return None
