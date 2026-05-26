import frappe
from making_tax_digital.hmrc_config import HMRCConfigFactory
import requests
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilderFactory

@frappe.whitelist()
def validate_fraud_prevention_headers(app_auth_token: str):
    # Get url from test HMRC config, because this is a test endpoint
    url = f"{HMRCConfigFactory().get_test_config().get_base_api_uri()}/test/fraud-prevention-headers/validate"
    headers = {
            "Accept": f"application/vnd.hmrc.1.0+json",
            "Authorization": f"Bearer {app_auth_token}"
        }
    fraud_prevention_headers = FraudPreventionHeaderBuilderFactory.create().set_all_fraud_prevention_headers().build()
    headers.update(fraud_prevention_headers)
    response = requests.get(url, headers=headers)
    return response.json()