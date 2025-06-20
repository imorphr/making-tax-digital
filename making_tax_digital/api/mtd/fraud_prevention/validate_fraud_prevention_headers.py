import frappe
import requests
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilderFactory
from making_tax_digital.install import MTDConfig

@frappe.whitelist()
def validate_fraud_prevention_headers(app_auth_token):
    url = f"{MTDConfig.get_base_api_uri()}/test/fraud-prevention-headers/validate"
    headers = {
            "Accept": f"application/vnd.hmrc.1.0+json",
            "Authorization": f"Bearer {app_auth_token}"
        }
    client_port = get_remote_port_as_string()
    fraud_prevention_headers = FraudPreventionHeaderBuilderFactory.create().set_all_fraud_prevention_headers().build()
    headers.update(fraud_prevention_headers)
    response = requests.get(url, headers=headers)
    return response.json()

def get_remote_port_as_string():
    """
    Returns the remote port as a string.
    This is used to set the client public port in fraud prevention headers.
    """
    return str(frappe.local.request.environ.get('REMOTE_PORT', '')) if frappe.local.request else ''