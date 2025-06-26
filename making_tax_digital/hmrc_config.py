# mtd_config/base.py
from abc import ABC, abstractmethod
import frappe

class HMRCConfigFactory:
    """Factory class to return the appropriate MTD config instance."""

    ENV_PRODUCTION_IN_LOWER_CASE = "production"   # Value should be in lower case as in init method lower() is called while assigning environment
    ENV_DEVELOPMENT_IN_LOWER_CASE = "development" # Value should be in lower case as in init method lower() is called while assigning environment

    def __init__(self):
        self.environment = self.get_environment_config_value().lower()

    def get_config(self):
        """Return config instance based on the current environment."""
        if self.is_production_environment():
            return ProdHMRCConfig()
        else:
            return TestHMRCConfig()

    def get_test_config(self):
        """Force-return the Test config, regardless of environment."""
        return TestHMRCConfig()
    
    def is_production_environment(self):
        return self.environment == self.ENV_PRODUCTION_IN_LOWER_CASE
    
    # Important Note: This method should be used only in constructor of the class. 
    # Outside of the constructor, use method is_production_environment or use member self.environment
    def get_environment_config_value(self):
        return frappe.conf.get("environment", self.ENV_DEVELOPMENT_IN_LOWER_CASE)

class BaseHMRCConfig(ABC):
    """Abstract base class for MTD configuration."""
   
    @abstractmethod
    def get_authorization_uri(self) -> str:
        pass

    @abstractmethod
    def get_token_uri(self) -> str:
        pass

    @abstractmethod
    def get_base_api_uri(self) -> str:
        pass

    def get_scopes(self) -> list:
        return ["read:vat", "write:vat"]

class TestHMRCConfig(BaseHMRCConfig):
    def get_authorization_uri(self):
        return "https://test-www.tax.service.gov.uk/oauth/authorize"

    def get_token_uri(self):
        return "https://test-api.service.hmrc.gov.uk/oauth/token"

    def get_base_api_uri(self):
        return "https://test-api.service.hmrc.gov.uk"

    def get_scopes(self):
        return super().get_scopes() + ["hello"]
    
class ProdHMRCConfig(BaseHMRCConfig):
    def get_authorization_uri(self):
        return "https://www.tax.service.gov.uk/oauth/authorize"

    def get_token_uri(self):
        return "https://api.service.hmrc.gov.uk/oauth/token"

    def get_base_api_uri(self):
        return "https://api.service.hmrc.gov.uk"