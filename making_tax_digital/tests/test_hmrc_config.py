from frappe.tests.utils import FrappeTestCase
from unittest.mock import patch
from making_tax_digital.hmrc_config import HMRCConfigFactory, TestHMRCConfig, ProdHMRCConfig

class TestHMRCConfigFactory(FrappeTestCase):
    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="development")
    def test_get_config_returns_test_config_for_development_env(self, mock_get_env):
        factory = HMRCConfigFactory()
        config = factory.get_config()
        self.assertTrue(mock_get_env.called)
        self.assertIsInstance(config, TestHMRCConfig)

    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="production")
    def test_get_config_returns_prod_config_for_production_env(self, mock_get_env):
        factory = HMRCConfigFactory()
        config = factory.get_config()
        self.assertTrue(mock_get_env.called)
        self.assertIsInstance(config, ProdHMRCConfig)

    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="PRODUCTION")
    def test_get_config_environment_in_upper_case_handles_case_insensitive_match(self, mock_get_env):
        factory = HMRCConfigFactory()
        config = factory.get_config()
        self.assertTrue(mock_get_env.called)
        self.assertIsInstance(config, ProdHMRCConfig)

    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="PRODUCTION")
    def test_get_test_config_ensure_always_returns_test_config_even_in_production_environment(self, mock_get_env):
        factory = HMRCConfigFactory()
        self.assertTrue(mock_get_env.called)

        test_config = factory.get_test_config()
        self.assertIsInstance(test_config, TestHMRCConfig)

        config = factory.get_config()
        self.assertIsInstance(config, ProdHMRCConfig)

    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="PRODUCTION")
    def test_is_production_environment_returns_true_for_production_environment(self, mock_get_env):
        factory = HMRCConfigFactory()
        self.assertTrue(mock_get_env.called)
        self.assertTrue(factory.is_production_environment())

    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="development")
    def test_is_production_environment_returns_false_for_development_environment(self, mock_get_env):
        factory = HMRCConfigFactory()
        self.assertTrue(mock_get_env.called)
        self.assertFalse(factory.is_production_environment())

    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="development")
    def test_config_methods_for_TestHMRCConfig(self, mock_get_env):
        factory = HMRCConfigFactory()
        self.assertTrue(mock_get_env.called)
        config = factory.get_config()
        self.assertIsInstance(config, TestHMRCConfig)
        self.assertEqual(config.get_authorization_uri(), "https://test-www.tax.service.gov.uk/oauth/authorize")
        self.assertEqual(config.get_token_uri(), "https://test-api.service.hmrc.gov.uk/oauth/token")
        self.assertEqual(config.get_base_api_uri(), "https://test-api.service.hmrc.gov.uk")
        self.assertEqual(config.get_scopes(), ["read:vat", "write:vat", "hello"])   # For TestHMRCConfig, it includes "hello" scope

    @patch.object(HMRCConfigFactory, "get_environment_config_value", return_value="production")
    def test_config_methods_for_ProdHMRCConfig(self, mock_get_env):
        factory = HMRCConfigFactory()
        self.assertTrue(mock_get_env.called)
        config = factory.get_config()
        self.assertIsInstance(config, ProdHMRCConfig)
        self.assertEqual(config.get_authorization_uri(), "https://www.tax.service.gov.uk/oauth/authorize")
        self.assertEqual(config.get_token_uri(), "https://api.service.hmrc.gov.uk/oauth/token")
        self.assertEqual(config.get_base_api_uri(), "https://api.service.hmrc.gov.uk")
        self.assertEqual(config.get_scopes(), ["read:vat", "write:vat"])