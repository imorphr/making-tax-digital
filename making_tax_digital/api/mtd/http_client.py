import requests
import frappe
from making_tax_digital.api.mtd.auth import get_mtd_app_auth_token
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilderFactory

class HTTPClient:
    def __init__(self, company_name):
        self.company_name = company_name

    def get_accept_and_authorization_headers(self, version="1.0"):
        access_token = get_mtd_app_auth_token(self.company_name)
        if not access_token:
            frappe.throw("No access token found. Please connect to the app first.")
        return {
            "Accept": f"application/vnd.hmrc.{version}+json",
            "Authorization": f"Bearer {access_token}"
        }

    def get_fraud_prevention_headers(self):
        return FraudPreventionHeaderBuilderFactory.create().set_all_fraud_prevention_headers().build()
    
    def get_gov_test_scenario_header(self):
        if frappe.local.request.headers.get("Gov-Test-Scenario"):
            return {"Gov-Test-Scenario": frappe.local.request.headers.get("Gov-Test-Scenario")}
        return None

    def get_headers(self, version="1.0", include_fraud_prevention_headers=True):
        headers = self.get_accept_and_authorization_headers(version)
        if include_fraud_prevention_headers:
            headers.update(self.get_fraud_prevention_headers())
        gov_test_scenario_header = self.get_gov_test_scenario_header()
        if gov_test_scenario_header:
            headers.update(gov_test_scenario_header)
        return headers
    
    def call_get(self, url, version="1.0", params=None, include_fraud_prevention_headers=True):
        headers = self.get_headers(version, include_fraud_prevention_headers)
        
        # print(f"@@@@@@@@@@@@@ GET url: {url}")
        # print("Headers:", headers)
        # print("Params:", params)

        response = requests.get(url, headers=headers, params=params)
        if response.status_code in [200, 201]:
            return response.json()
        self._raise_hmrc_api_error(response)

    def call_post(self, url, data, version="1.0", params=None, include_fraud_prevention_headers=True):
        headers = self.get_headers(version, include_fraud_prevention_headers)

        # print(f"@@@@@@@@@@@@@ POST url: {url}")
        # print("Headers:", headers)
        # print("Params:", params)

        response = requests.post(url, json=data, headers=headers, params=params)
        if response.status_code in [200, 201]:
            return response.json()
        self._raise_hmrc_api_error(response)

    def _raise_hmrc_api_error(self, response):
        error_json = response.json()
        code = error_json["code"]
        message = error_json["message"]
        frappe.throw(f"HMRC API Error [{code}]: {message}")
