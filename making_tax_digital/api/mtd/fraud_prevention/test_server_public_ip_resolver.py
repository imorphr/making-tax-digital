import time
from unittest.mock import patch, MagicMock
from frappe.tests.utils import FrappeTestCase

from making_tax_digital.api.mtd.fraud_prevention.server_public_ip_resolver import ServerPublicIPResolver


class TestServerPublicIPResolver(FrappeTestCase):

    def setUp(self):
        """Reset cache before every test."""
        ServerPublicIPResolver._cached_ip = None
        ServerPublicIPResolver._cached_timestamp = None

    # ----------------------------------------------------------------------
    # 1. Cache valid → return cached value
    # ----------------------------------------------------------------------
    def test_get_public_ip_when_cache_is_valid_should_return_cached_value(self):
        ServerPublicIPResolver._cached_ip = "10.20.30.40"
        ServerPublicIPResolver._cached_timestamp = time.time()  # fresh

        with patch("requests.get") as mock_get:
            result = ServerPublicIPResolver.get_public_ip()

        self.assertEqual(result, "10.20.30.40")
        mock_get.assert_not_called()

    # ----------------------------------------------------------------------
    # 2. Cache expired → API succeeds
    # ----------------------------------------------------------------------
    def test_get_public_ip_when_cache_expired_and_api_succeeds_should_return_new_value(self):
        ServerPublicIPResolver._cached_ip = "10.20.30.40"
        ServerPublicIPResolver._cached_timestamp = time.time() - (
            ServerPublicIPResolver.CACHE_TTL + 10
        )  # expired

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"ip": "99.88.77.66"}

        with patch("requests.get", return_value=mock_response) as mock_get:
            result = ServerPublicIPResolver.get_public_ip()

        self.assertEqual(result, "99.88.77.66")
        self.assertEqual(ServerPublicIPResolver._cached_ip, "99.88.77.66")
        self.assertEqual(mock_get.call_count, 1)

    # ----------------------------------------------------------------------
    # 3. Cache expired → API fails → return stale cache
    # ----------------------------------------------------------------------
    def test_get_public_ip_when_cache_expired_and_api_fails_should_return_stale_value(self):
        ServerPublicIPResolver._cached_ip = "10.20.30.40"
        ServerPublicIPResolver._cached_timestamp = time.time() - (
            ServerPublicIPResolver.CACHE_TTL + 10
        )  # expired

        with patch("requests.get", side_effect=Exception("network error")) as mock_get:
            result = ServerPublicIPResolver.get_public_ip()

        self.assertEqual(result, "10.20.30.40")  # stale
        self.assertEqual(mock_get.call_count, 3)

    # ----------------------------------------------------------------------
    # 4. No cache → API succeeds
    # ----------------------------------------------------------------------
    def test_get_public_ip_when_no_cache_and_api_succeeds_should_return_new_ip(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"ip": "55.44.33.22"}

        with patch("requests.get", return_value=mock_response) as mock_get:
            result = ServerPublicIPResolver.get_public_ip()

        self.assertEqual(result, "55.44.33.22")
        self.assertEqual(ServerPublicIPResolver._cached_ip, "55.44.33.22")
        self.assertEqual(mock_get.call_count, 1)

    # ----------------------------------------------------------------------
    # 5. No cache → API fails → return None
    # ----------------------------------------------------------------------
    def test_get_public_ip_when_no_cache_and_api_fails_should_return_none(self):
        with patch("requests.get", side_effect=Exception("boom")) as mock_get:
            result = ServerPublicIPResolver.get_public_ip()

        self.assertIsNone(result)
        self.assertEqual(mock_get.call_count, 3)

    # ----------------------------------------------------------------------
    # 6. API fails twice → succeeds third time
    # ----------------------------------------------------------------------
    def test_fetch_ip_when_retry_succeeds_on_third_attempt_should_return_ip(self):
        bad = Exception("fail")

        mock_response_good = MagicMock()
        mock_response_good.status_code = 200
        mock_response_good.json.return_value = {"ip": "1.2.3.4"}

        with patch(
            "requests.get",
            side_effect=[bad, bad, mock_response_good],
        ) as mock_get:
            result = ServerPublicIPResolver._fetch_ip_with_retry()

        self.assertEqual(result, "1.2.3.4")
        self.assertEqual(mock_get.call_count, 3)

    # ----------------------------------------------------------------------
    # 7. API fails all 3 attempts → return None
    # ----------------------------------------------------------------------
    def test_fetch_ip_when_all_retries_fail_should_return_none(self):
        with patch("requests.get", side_effect=Exception("fail")) as mock_get:
            result = ServerPublicIPResolver._fetch_ip_with_retry()

        self.assertIsNone(result)
        self.assertEqual(mock_get.call_count, 3)
