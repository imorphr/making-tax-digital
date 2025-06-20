import frappe
from making_tax_digital.api.mtd.fraud_prevention.fraud_prevention_header_builder import FraudPreventionHeaderBuilderFactory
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

# from_date and to_date should be in the format of yyyy-MM-DD
@frappe.whitelist()
def fetch_obligations(company_name, from_date=None, to_date=None, status=None):
    return HMRCVATClient(company_name).fetch_obligations(from_date, to_date, status)

@frappe.whitelist()
def submit_return(company_name, return_data):
    # data = frappe.local.form_dict
    return HMRCVATClient(company_name).submit_tax_return(return_data)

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

@frappe.whitelist()
def fetch_customer_information(company_name):
    return HMRCVATClient(company_name).fetch_customer_information()

@frappe.whitelist()
def get_fraud_prevention_header_feedback(company_name):
    return HMRCVATClient(company_name).get_fraud_prevention_header_feedback()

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


class HMRCVATClient:
    # API Endpoints as class-level constants
    HELLO_API = "/hello/user"
    FETCH_OBLIGATIONS_API = "/organisations/vat/{vrn}/obligations"
    SUBMIT_VAT_RETURN_API = "/organisations/vat/{vrn}/returns"
    FETCH_VAT_RETURN_API = "/organisations/vat/{vrn}/returns/{period_key}"
    FETCH_LIABILITIES_API = "/organisations/vat/{vrn}/liabilities"
    FETCH_PAYMENTS_API = "/organisations/vat/{vrn}/payments"
    FETCH_PENALTIES_API = "/organisations/vat/{vrn}/penalties"
    FETCH_PENALTY_DETAILS_API = "/organisations/vat/{vrn}/financial-details/{penalty_charge_reference}"
    FETCH_VAT_CUSTOMER_INFORMATION_API = "/organisations/vat/{vrn}/information"
    VAT_LOOKUP_API = "/organisations/vat/check-vat-number/lookup/{target_vrn}"
    VAT_LOOKUP_WITH_REQUESTER = "/organisations/vat/check-vat-number/lookup/{target_vrn}/{requester_vrn}"
    SANDBOX_HEADER_FEEDBACK = "/test/fraud-prevention-headers/vat-mtd/validation-feedback"

    def __init__(self, company_name):
        self.company = self.get_company(company_name)
        if not self.company:
            raise ValueError(f"Company not found: {company_name}")
        
        if not self.company.tax_id:
            raise ValueError(f"Company {company_name} does not have a valid tax ID (VRN). Please set it in the Company document.")
        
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
        return self.http_client.call_get(url)

    def lookup(self, target_vat_number=None, requester_vat_numer=None):
        if not target_vat_number:
            target_vat_number = self.vrn
        if requester_vat_numer:
            url = f"{MTDConfig.get_base_api_uri()}{self.VAT_LOOKUP_WITH_REQUESTER.format(target_vrn=target_vat_number, requester_vrn=requester_vat_numer)}"
        else:
            url = f"{MTDConfig.get_base_api_uri()}{self.VAT_LOOKUP_API.format(target_vrn=target_vat_number)}"
        return self.http_client.call_get(url, version="2.0")

    def fetch_obligations(self, from_date=None, to_date=None, status=None):
        if status:
            status = status.upper()
            if status not in ("O", "F"):
                raise ValueError("Invalid status value. Allowed values are 'O' (Open) or 'F' (Fulfilled).")
        
        if (not status or status != "O") and (not from_date or not to_date):
            raise ValueError("Both from_date and to_date are required unless status is 'O'.")
    
        url = f"{MTDConfig.get_base_api_uri()}{self.FETCH_OBLIGATIONS_API.format(vrn=self.vrn)}"
        extra = {"status": status} if status else None
        query_params = self._build_date_query_params(from_date, to_date, extra)
        return self.http_client.call_get(url, params=query_params)

    # TODO: HMRC needs that money values should have at most 2 decimal points. So how can we ensure that?
    # TODO: Handle case for 2 zeroed decimal places too for keys like totalValueSalesExVAT, totalValuePurchasesExVAT
    def submit_tax_return(self, return_data):
        required_keys = {
            "periodKey": str,
            "vatDueSales": (int, float),
            "vatDueAcquisitions": (int, float),
            "totalVatDue": (int, float),
            "vatReclaimedCurrPeriod": (int, float),
            "netVatDue": (int, float),
            "totalValueSalesExVAT": (int, float),
            "totalValuePurchasesExVAT": (int, float),
            "totalValueGoodsSuppliedExVAT": (int, float),
            "totalAcquisitionsExVAT": (int, float),
            "finalised": bool
        }

        missing_keys = [k for k in required_keys if k not in return_data]
        if missing_keys:
            raise ValueError(f"Missing required keys: {', '.join(missing_keys)}")
        
        # Check for invalid types
        for key, expected_type in required_keys.items():
            value = return_data[key]
            if not isinstance(value, expected_type):
                raise TypeError(f"Invalid type for '{key}': expected {expected_type}, got {type(value)}")

        url = f"{MTDConfig.get_base_api_uri()}{self.SUBMIT_VAT_RETURN_API.format(vrn=self.vrn)}"
        return self.http_client.call_post(url, return_data)

    def fetch_tax_return(self, period_key):
        if not period_key:
            raise ValueError("Period key is required to fetch the VAT return.")
        url = f"{MTDConfig.get_base_api_uri()}{self.FETCH_VAT_RETURN_API.format(vrn=self.vrn, period_key=period_key)}"
        return self.http_client.call_get(url)

    def fetch_liabilities(self, from_date, to_date):
        if not from_date or not to_date:
            raise ValueError("Both from_date and to_date are required.")
        
        url = f"{MTDConfig.get_base_api_uri()}{self.FETCH_LIABILITIES_API.format(vrn=self.vrn)}"
        query_params = self._build_date_query_params(from_date, to_date)
        return self.http_client.call_get(url, params=query_params)

    def fetch_payments(self, from_date, to_date):
        if not from_date or not to_date:
            raise ValueError("Both from_date and to_date are required.")
        
        url = f"{MTDConfig.get_base_api_uri()}{self.FETCH_PAYMENTS_API.format(vrn=self.vrn)}"
        query_params = self._build_date_query_params(from_date, to_date)
        return self.http_client.call_get(url, params=query_params)

    def fetch_penalties(self):
        url = f"{MTDConfig.get_base_api_uri()}{self.FETCH_PENALTIES_API.format(vrn=self.vrn)}"
        return self.http_client.call_get(url)

    def fetch_penalty_financial_details(self, penalty_charge_reference):
        if not penalty_charge_reference:
            raise ValueError("Penalty charge reference is required to fetch penalty financial details.")
        
        url = f"{MTDConfig.get_base_api_uri()}{self.FETCH_PENALTY_DETAILS_API.format(vrn=self.vrn, penalty_charge_reference=penalty_charge_reference)}"
        return self.http_client.call_get(url)
    
    def fetch_customer_information(self):
        url = f"{MTDConfig.get_base_api_uri()}{self.FETCH_VAT_CUSTOMER_INFORMATION_API.format(vrn=self.vrn)}"
        return self.http_client.call_get(url)
    
    def get_fraud_prevention_header_feedback(self):
        url = f"{MTDConfig.get_base_api_uri()}{self.SANDBOX_HEADER_FEEDBACK}"
        return self.http_client.call_get(url, include_fraud_prevention_headers=False)
    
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



