import frappe
import requests
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilder
from making_tax_digital.install import MTDConfig

@frappe.whitelist()
def validate_fraud_prevention_headers(app_auth_token):
    url = f"{MTDConfig.get_base_api_uri()}/test/fraud-prevention-headers/validate"
    headers = {
            "Accept": f"application/vnd.hmrc.1.0+json",
            "Authorization": f"Bearer {app_auth_token}"
        }
    fraud_prevention_headers = FraudPreventionHeaderBuilder(frappe.session.user, frappe.local.request.headers, frappe.local.request.cookies, frappe.local.request.remote_addr).set_all_fraud_prevention_headers().build()
    headers.update(fraud_prevention_headers)
    response = requests.get(url, headers=headers)
    return response.json()