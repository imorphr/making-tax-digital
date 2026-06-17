import requests
import frappe
from frappe.utils import escape_html, get_url_to_form
# from making_tax_digital.api.mtd.auth import get_mtd_app_auth_token, get_mtd_connected_app
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilderFactory

class HTTPClient:
    def __init__(self, company_name):
        self.company_name = company_name

    def get_accept_and_authorization_headers(self, version="1.0"):
        pass
        # access_token = get_mtd_app_auth_token(self.company_name)
        # if not access_token:
        #     connected_app = get_mtd_connected_app(self.company_name)
        #     connected_app_link = get_url_to_form("Connected App", connected_app.name)
        #     connected_app_label = escape_html(connected_app.provider_name or connected_app.name)
        #     frappe.throw(
        #         f"No access token was found. Please connect your account to app <a href='{connected_app_link}'>{connected_app_label}</a> first."
        #     )
        # return {
        #     "Accept": f"application/vnd.hmrc.{version}+json",
        #     "Authorization": f"Bearer {access_token}"
        # }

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
    
    def get(self, url, version="1.0", params=None, include_fraud_prevention_headers=True):
        headers = self.get_headers(version, include_fraud_prevention_headers)
        response = requests.get(url, headers=headers, params=params)
        if response.status_code >= 200 and response.status_code < 300:
            return response.json()                      #Successful response
        self._raise_hmrc_api_error(response)

    def post(self, url, data, version="1.0", params=None, include_fraud_prevention_headers=True, return_full_response=False):
        headers = self.get_headers(version, include_fraud_prevention_headers)
        response = requests.post(url, json=data, headers=headers, params=params)
        if response.status_code >= 200 and response.status_code < 300:
            body = response.json()                      #Successful response     
            if return_full_response:
                return {"status_code": response.status_code, "headers": dict(response.headers), "body": body}
            return body
        self._raise_hmrc_api_error(response)

    def _raise_hmrc_api_error(self, response):
        """
        Raises a Frappe exception with a user-friendly message based on the error response
        received from an HMRC API call.

        This method handles both single and multiple error formats returned by HMRC.
        - If the response is not valid JSON, it raises an exception with the raw response text.
        - If the response contains an "errors" list, it extracts and formats each individual error.
        - Otherwise, it handles a single error with a top-level "code" and "message".

        HMRC error response description https://developer.service.hmrc.gov.uk/api-documentation/docs/reference-guide#errors
        """
        error_json = {}
        try:
            error_json = response.json()
        except ValueError:
            error_json["message"] = response.text

        # Handle multiple errors
        if "errors" in error_json and isinstance(error_json["errors"], list):
            error_messages = [
                f"{err.get('code', '')}: {err.get('message', '')}"
                + (f" at {err.get('path')}" if 'path' in err else "")
                for err in error_json["errors"]
            ]
            full_message = f"{error_json.get('code', 'HMRC Error')}: {error_json.get('message', '')} " + "\n".join(error_messages)
            frappe.throw(full_message)

        # Handle single error
        code = error_json.get("code", "HMRC Error")
        message = error_json.get("message", "")

        # Handle 404 case
        if not message and response.status_code == 404:
            message = "Resource not found (404)"

        # Handle case where HMRC sends message as "DATE_RANGE_INVALID" instead of proper words with spaces
        if message == "DATE_RANGE_INVALID" or message == "INVALID_DATE_RANGE":
            message = "Invalid date range"

        frappe.throw(f"{code}: {message}")


