import frappe
import requests
from making_tax_digital.api.mtd.auth import get_mtd_app_auth_token
from making_tax_digital.install import MTDConfig

# Whitelisted wrappers
@frappe.whitelist()
def say_hello_to_hmrc(company_name):
    return HMRCVATClient(company_name).say_hello()

@frappe.whitelist()
def lookup_number(company_name, target_vat_number=None, requester_vat_numer=None):
    return HMRCVATClient(company_name).lookup(target_vat_number, requester_vat_numer)

@frappe.whitelist()
def fetch_obligations(company_name, from_date=None, to_date=None, status=None):
    return HMRCVATClient(company_name).fetch_obligations(from_date, to_date, status)

@frappe.whitelist()
def submit_return():
    data = frappe.local.form_dict
    return HMRCVATClient(data.get("company_name")).submit_tax_return(data.get("return_data"))

@frappe.whitelist()
def fetch_return(company_name, period_key):
    return HMRCVATClient(company_name).fetch_tax_return(period_key)

@frappe.whitelist()
def fetch_liabilities(company_name, from_date, to_date):
    return HMRCVATClient(company_name).fetch_liabilities(from_date, to_date)

@frappe.whitelist()
def fetch_payments(company_name, from_date, to_date):
    return HMRCVATClient(company_name).fetch_payments(from_date, to_date)

@frappe.whitelist()
def fetch_penalties(company_name):
    return HMRCVATClient(company_name).fetch_penalties()

@frappe.whitelist()
def fetch_penalty_financial_details(company_name, penalty_charge_reference):
    return HMRCVATClient(company_name).fetch_penalty_financial_details(penalty_charge_reference)

class HTTPClient:
    def __init__(self, company_name):
        self.company_name = company_name

    def get_headers(self, version="1.0"):
        access_token = get_mtd_app_auth_token(self.company_name)
        if not access_token:
            frappe.throw("No access token found. Please connect to the app first.")
        return {
            "Accept": f"application/vnd.hmrc.{version}+json",
            "Authorization": f"Bearer {access_token}"
        }

    def call_get(self, url, company_name, version="1.0", params=None):
        headers = self.get_headers(version)
        response = requests.get(url, headers=headers, params=params)
        if response.status_code in [200, 201]:
            return response.json()
        self._raise_hmrc_api_error(response)

    def call_post(self, url, company_name, data, params=None):
        headers = self.get_headers()
        response = requests.post(url, json=data, headers=headers, params=params)
        if response.status_code in [200, 201]:
            return response.json()
        self._raise_hmrc_api_error(response)

    def _raise_hmrc_api_error(self, response):
        error_json = response.json()
        code = error_json["code"]
        message = error_json["message"]
        frappe.throw(f"HMRC API Error [{code}]: {message}")


class HMRCVATClient:
    # API Endpoints as class-level constants
    HELLO_API = "/hello/user"
    OBLIGATIONS_API = "/organisations/vat/{vrn}/obligations"
    RETURNS_API = "/organisations/vat/{vrn}/returns"
    RETURN_DETAIL_API = "/organisations/vat/{vrn}/returns/{period_key}"
    LIABILITIES_API = "/organisations/vat/{vrn}/liabilities"
    PAYMENTS_API = "/organisations/vat/{vrn}/payments"
    PENALTIES_API = "/organisations/vat/{vrn}/penalties"
    PENALTY_DETAILS_API = "/organisations/vat/{vrn}/financial-details/{penalty_charge_reference}"
    VAT_LOOKUP_API = "/organisations/vat/check-vat-number/lookup/{target_vrn}"
    VAT_LOOKUP_WITH_REQUESTER = "/organisations/vat/check-vat-number/lookup/{target_vrn}/{requester_vrn}"

    def __init__(self, company_name):
        self.company = self.get_company(company_name)
        self.company_name = company_name
        self.vrn = self.company.tax_id
        self.http_client = HTTPClient(company_name)

    def get_company(self, company_name):
        if not company_name:
            frappe.throw("Company name is required.")
        company = frappe.get_doc("Company", company_name)
        if not company:
            frappe.throw(f"Company not found: {company_name}")
        return company

    def say_hello(self):
        url = f"{MTDConfig.get_base_api_uri()}{self.HELLO_API}"
        return self.http_client.call_get(url, self.company_name)

    def lookup(self, target_vat_number=None, requester_vat_numer=None):
        if not target_vat_number:
            target_vat_number = self.vrn
        if requester_vat_numer:
            url = f"{MTDConfig.get_base_api_uri()}{self.VAT_LOOKUP_WITH_REQUESTER.format(target_vrn=target_vat_number, requester_vrn=requester_vat_numer)}"
        else:
            url = f"{MTDConfig.get_base_api_uri()}{self.VAT_LOOKUP_API.format(target_vrn=target_vat_number)}"
        return self.http_client.call_get(url, self.company_name, version="2.0")

    def _build_date_query_params(self, from_date=None, to_date=None, extra_params=None):
        params = {}
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        if extra_params:
            for k, v in extra_params.items():
                if v is not None:
                    params[k] = v
        return params

    def fetch_obligations(self, from_date=None, to_date=None, status=None):
        url = f"{MTDConfig.get_base_api_uri()}{self.OBLIGATIONS_API.format(vrn=self.vrn)}"
        extra = {"status": status} if status else None
        query_params = self._build_date_query_params(from_date, to_date, extra)
        return self.http_client.call_get(url, self.company_name, params=query_params)

    def submit_tax_return(self, return_data):
        url = f"{MTDConfig.get_base_api_uri()}{self.RETURNS_API.format(vrn=self.vrn)}"
        return self.http_client.call_post(url, self.company_name, return_data)

    def fetch_tax_return(self, period_key):
        url = f"{MTDConfig.get_base_api_uri()}{self.RETURN_DETAIL_API.format(vrn=self.vrn, period_key=period_key)}"
        return self.http_client.call_get(url, self.company_name)

    def fetch_liabilities(self, from_date, to_date):
        url = f"{MTDConfig.get_base_api_uri()}{self.LIABILITIES_API.format(vrn=self.vrn)}"
        query_params = self._build_date_query_params(from_date, to_date)
        return self.http_client.call_get(url, self.company_name, params=query_params)

    def fetch_payments(self, from_date, to_date):
        url = f"{MTDConfig.get_base_api_uri()}{self.PAYMENTS_API.format(vrn=self.vrn)}"
        query_params = self._build_date_query_params(from_date, to_date)
        return self.http_client.call_get(url, self.company_name, params=query_params)

    def fetch_penalties(self):
        url = f"{MTDConfig.get_base_api_uri()}{self.PENALTIES_API.format(vrn=self.vrn)}"
        return self.http_client.call_get(url, self.company_name)

    def fetch_penalty_financial_details(self, penalty_charge_reference):
        url = f"{MTDConfig.get_base_api_uri()}{self.PENALTY_DETAILS_API.format(vrn=self.vrn, penalty_charge_reference=penalty_charge_reference)}"
        return self.http_client.call_get(url, self.company_name)



