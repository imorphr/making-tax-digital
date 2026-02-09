# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import json
import uuid
from datetime import datetime, timezone
from urllib.parse import quote
import frappe
from making_tax_digital.api.mtd.fraud_prevention.ip_chain_analyzer import IPChainAnalyzer
from making_tax_digital.api.mtd.fraud_prevention.display_header_validator import DisplayHeaderValidator
from making_tax_digital.api.mtd.fraud_prevention.mfa_login import get_gov_client_multi_factor_header_value
from making_tax_digital.mtd_logger import get_mtd_logger

#Question: If any header value is not available then should we skip that header or set it to empty string?
class FraudPreventionHeaderBuilder:
    """
    Builder for HMRC Fraud Prevention headers.
    """

    GOV_CLIENT_CONNECTION_METHOD = "Gov-Client-Connection-Method"
    GOV_CLIENT_BROWSER_JS_USER_AGENT = "Gov-Client-Browser-JS-User-Agent"
    GOV_CLIENT_DEVICE_ID = "Gov-Client-Device-ID"
    GOV_CLIENT_MULTI_FACTOR = "Gov-Client-Multi-Factor"
    GOV_CLIENT_PUBLIC_IP = "Gov-Client-Public-IP"
    GOV_CLIENT_PUBLIC_IP_TIMESTAMP = "Gov-Client-Public-IP-Timestamp"
    GOV_CLIENT_PUBLIC_PORT = "Gov-Client-Public-Port"
    GOV_CLIENT_SCREENS = "Gov-Client-Screens"
    GOV_CLIENT_TIMEZONE = "Gov-Client-Timezone"
    GOV_CLIENT_USER_IDS = "Gov-Client-User-IDs"
    GOV_CLIENT_WINDOW_SIZE = "Gov-Client-Window-Size"
    GOV_VENDOR_FORWARDED = "Gov-Vendor-Forwarded"
    GOV_VENDOR_LICENSE_IDS = "Gov-Vendor-License-IDs"
    GOV_VENDOR_PRODUCT_NAME = "Gov-Vendor-Product-Name"
    GOV_VENDOR_PUBLIC_IP = "Gov-Vendor-Public-IP"
    GOV_VENDOR_VERSION = "Gov-Vendor-Version"

    CUSTOM_CLIENT_HEADER_BROWSER_JS_USER_AGENT = "ERPNext-MTD-Gov-Client-Browser-JS-User-Agent"
    CUSTOM_CLIENT_HEADER_SCREENS = "ERPNext-MTD-Gov-Client-Screens"
    CUSTOM_CLIENT_HEADER_TIMEZONE = "ERPNext-MTD-Gov-Client-Timezone"
    CUSTOM_CLIENT_HEADER_WINDOW_SIZE = "ERPNext-MTD-Gov-Client-Window-Size"

    SCREEN_KEYS = ['width', 'height', 'scaling-factor', 'colour-depth']
    WINDOW_KEYS = ['width', 'height']

    COOKIE_DEVICE_ID = "ERPNext-MTD-Gov-Client-Device-Id"

    WEB_APP_VIA_SERVER = "WEB_APP_VIA_SERVER"

    COMPANY_NAME = "iMORPHr Ltd"

    APP_NAME = "making_tax_digital"
    HMRC_REGISTERED_APP_NAME = "iMORPHr-ERPNext"
    DEFAULT_APP_VERSION = "1.0.0"

    def __init__(self, user: str, client_request_headers: dict, cookies: dict, remote_addr: str, remote_port: str):
        self.user = user
        self.client_request_headers = client_request_headers
        self.cookies = cookies
        self.remote_addr = remote_addr
        self.remote_port = remote_port
        
        self.headers = {}   # Initialize headers dictionary

    def set_connection_method(self):
        self.headers[self.GOV_CLIENT_CONNECTION_METHOD] = self.WEB_APP_VIA_SERVER
        return self

    # Hint: The client browser should use "window.navigator.userAgent" to get the value of js_user_agent
    # Question: Can we get it from request headers too?
    def set_browser_js_user_agent(self) -> "FraudPreventionHeaderBuilder":
        js_user_agent = self.client_request_headers.get(self.CUSTOM_CLIENT_HEADER_BROWSER_JS_USER_AGENT)
        if not js_user_agent:
            raise ValueError(f"Custom header {self.CUSTOM_CLIENT_HEADER_BROWSER_JS_USER_AGENT} is not passed by client")
        self.headers[self.GOV_CLIENT_BROWSER_JS_USER_AGENT] = js_user_agent
        return self
    
    # Hint: Client will have to pass a cookie with name "ERPNext-MTD-Device-ID" which will be a UUID.
    def set_device_id(self) -> "FraudPreventionHeaderBuilder":
        device_id = self.cookies.get(self.COOKIE_DEVICE_ID)
        if not device_id:
            raise ValueError(f"Cookie '{self.COOKIE_DEVICE_ID}' is not passed by client")

        try:
            val = uuid.UUID(device_id)
        except ValueError:
            raise ValueError(f"Invalid UUID format for cookie '{self.COOKIE_DEVICE_ID}'")

        self.headers[self.GOV_CLIENT_DEVICE_ID] = str(val)
        return self
   
    def set_multi_factor(self) -> "FraudPreventionHeaderBuilder":
        self.headers[self.GOV_CLIENT_MULTI_FACTOR] = get_gov_client_multi_factor_header_value(self.user)  
        return self
    
    # Concern: Here there are cases, (1) both client and server are in same private network or vpn => Expectation in this case is ??
    # (2) client is in private network or vpn and server is outside the vpn or private network => Expectation in this case is ??
    # (3) Server is behind fire wall or load balancer or reverse proxy => Expectation in this case is ??
    # Question: How to detect/differentiate these cases?
    # suppose if client is inside Private Network or VPN. And Server is outside the VPN or Private Network. Some VPN gateways do
    # not set XFF or they set their IP as first XFF ip. So we can get wrong client public IP. Currently no idea how to detect this type of cases.
    # Hint: Initially cloud hosted frappe will be supported so this information may rule out some above mentioned cases
    def set_client_public_ip(self) -> "FraudPreventionHeaderBuilder":
        client_public_ip = IPChainAnalyzer(self.client_request_headers, self.remote_addr).get_client_public_ip()
        self.headers[self.GOV_CLIENT_PUBLIC_IP] = client_public_ip if client_public_ip else ""
        return self

    def set_client_public_ip_with_timestamp(self) -> "FraudPreventionHeaderBuilder":
        self.set_client_public_ip()
        client_public_ip = self.headers.get(self.GOV_CLIENT_PUBLIC_IP)
        if client_public_ip:
            now_utc = datetime.now(timezone.utc)
            iso_utc_time = now_utc.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + 'Z'  # UTC timestamp in the format yyyy-MM-ddThh:mm:ss.sssZ
            self.headers[self.GOV_CLIENT_PUBLIC_IP_TIMESTAMP] = iso_utc_time
        else:
            self.headers[self.GOV_CLIENT_PUBLIC_IP_TIMESTAMP] = ""
        return self

    def set_client_public_port(self) -> "FraudPreventionHeaderBuilder":
        # X-Client-Port is a custom header added by Frappe Cloud’s Nginx.
        # Since the TCP connection terminates at the reverse proxy, the API server
        # cannot see the actual remote port of the client.
        # The reverse proxy (Nginx) is therefore responsible for capturing
        # the true client port and forwarding it via this header.
        client_port_obtained_from_http_header = self.client_request_headers.get("X-Client-Port")
        remote_port_from_req_obj = self.remote_port
        get_mtd_logger().info(f"Client port resolution: TEST LOG X-Real-IP: {self.client_request_headers.get('X-Real-IP')}")
        get_mtd_logger().info(f"Client port resolution: client_port_obtained_from_http_header: {client_port_obtained_from_http_header}")
        get_mtd_logger().info(f"Client port resolution: remote_port_from_req_obj: {remote_port_from_req_obj}")
        self.headers[self.GOV_CLIENT_PUBLIC_PORT] = client_port_obtained_from_http_header or remote_port_from_req_obj or ""
        get_mtd_logger().info(f"Client port resolution: set value: {self.headers[self.GOV_CLIENT_PUBLIC_PORT]}")
        return self

    # Hint: The client browser should use "window.screen" to get height, width, scaling-factor and colour-depth
    # Question: Documentation tells to send all screens of client in case of multi monitor setup.
    # Question: Should we validate client sent sting format for screens?
    def set_client_screens(self) -> "FraudPreventionHeaderBuilder":
        screens = self.client_request_headers.get(self.CUSTOM_CLIENT_HEADER_SCREENS)
        if not screens:
            raise ValueError(f"Custom header {self.CUSTOM_CLIENT_HEADER_SCREENS} is not passed by client")
        validator = DisplayHeaderValidator(self.GOV_CLIENT_SCREENS, screens, self.SCREEN_KEYS)
        validator.validate()
        self.headers[self.GOV_CLIENT_SCREENS] = screens
        return self

    # Hint: The client browser should use either Date or Intl.DateTimeFormat() to get the timezone in the format UTC±<hh>:<mm> 
    # Question: Should we validate client sent sting format for UTC±<hh>:<mm>?
    def set_client_timezone(self) -> "FraudPreventionHeaderBuilder":
        timezone = self.client_request_headers.get(self.CUSTOM_CLIENT_HEADER_TIMEZONE)
        if not timezone:
            raise ValueError(f"Custom header {self.CUSTOM_CLIENT_HEADER_TIMEZONE} is not passed by client")
        self.headers[self.GOV_CLIENT_TIMEZONE] = timezone
        return self

    # Question: Additional fields need to contain the user’s identifiers. This includes the identifier that the user signs into the application with, for example username, email or phone number. If there is an internal identifier, you should include it too.
    def set_client_user_ids(self) -> "FraudPreventionHeaderBuilder":
        encoded_user = quote(self.user)  # percent encoded value
        self.headers[self.GOV_CLIENT_USER_IDS] = f"{self.HMRC_REGISTERED_APP_NAME}={encoded_user}"
        return self

    # Question: Validate format?
    # Hint: The client browser should use "window.innerWidth" and "window.innerHeight" to get the window size
    def set_client_window_size(self) -> "FraudPreventionHeaderBuilder":
        window_size = self.client_request_headers.get(self.CUSTOM_CLIENT_HEADER_WINDOW_SIZE)
        if not window_size:
            raise ValueError(f"Custom header {self.CUSTOM_CLIENT_HEADER_WINDOW_SIZE} is not passed by client")
        validator = DisplayHeaderValidator(self.GOV_CLIENT_WINDOW_SIZE, window_size, self.WINDOW_KEYS)
        validator.validate()
        self.headers[self.GOV_CLIENT_WINDOW_SIZE] = window_size
        return self

    # Concern: Same questions and conserns as method set_client_public_ip
    def set_vendor_forwarded_hops(self) -> "FraudPreventionHeaderBuilder":
        hops = []
        ip_chain_analyzer = IPChainAnalyzer(self.client_request_headers, self.remote_addr)
        hop_ips = ip_chain_analyzer.get_ip_chain_containing_only_public_ip()
        ip_chain_debug_info = ip_chain_analyzer.get_debug_info()
        get_mtd_logger().info(f"set_vendor_forwarded_hops: X-Forwarded-For: {ip_chain_debug_info.get('X-Forwarded-For')}")
        get_mtd_logger().info(f"set_vendor_forwarded_hops: Forwarded: {ip_chain_debug_info.get('Forwarded')}")
        get_mtd_logger().info(f"set_vendor_forwarded_hops: chain_containing_only_public_ip: {ip_chain_debug_info.get('chain_containing_only_public_ip')}")
        get_mtd_logger().info(f"set_vendor_forwarded_hops: client_public_ip: {ip_chain_debug_info.get('client_public_ip')}")
        get_mtd_logger().info(f"set_vendor_forwarded_hops: server_public_ip: {ip_chain_debug_info.get('server_public_ip')}")
        if len(hop_ips) > 1:
            client_public_ip = ip_chain_analyzer.get_client_public_ip()
            server_public_ip = ip_chain_analyzer.get_server_public_ip()
            hops.append(f"by={quote(server_public_ip)}&for={quote(client_public_ip)}")
            if len(hop_ips) > 2:
                for i in range(len(hop_ips) - 1):
                    for_ip = hop_ips[i]
                    by_ip = hop_ips[i + 1]
                    hops.append(f"by={quote(by_ip)}&for={quote(for_ip)}")
            
            self.headers[self.GOV_VENDOR_FORWARDED] = ",".join(hops)
        else:
            self.headers[self.GOV_VENDOR_FORWARDED] = ""
        return self
    
    # Hint: Need to get exemption for this header from HMRC
    def set_vendor_license_ids(self) -> "FraudPreventionHeaderBuilder":
        self.headers[self.GOV_VENDOR_LICENSE_IDS] = ""
        return self

    def set_vendor_public_ip(self) -> "FraudPreventionHeaderBuilder":
        vendor_public_ip = IPChainAnalyzer(self.client_request_headers, self.remote_addr).get_server_public_ip()
        self.headers[self.GOV_VENDOR_PUBLIC_IP] = vendor_public_ip if vendor_public_ip else ""
        return self
    

    # Question: Is it ok to set company name here as HMRC allows company name too in place of product name. Or should we set product name?
    def set_vendor_product_name(self) -> "FraudPreventionHeaderBuilder":
        self.headers[self.GOV_VENDOR_PRODUCT_NAME] = quote(self.HMRC_REGISTERED_APP_NAME)
        return self
    
    def set_vendor_version(self) -> "FraudPreventionHeaderBuilder":
        apps_info = frappe.utils.get_installed_apps_info() or []
        app_meta = next((app for app in apps_info if app['app_name'] == self.APP_NAME), None)
        version = app_meta.get('version', self.DEFAULT_APP_VERSION) if app_meta else self.DEFAULT_APP_VERSION
        self.headers[self.GOV_VENDOR_VERSION] = f"{self.APP_NAME}={version}"
        return self

    def set_all_fraud_prevention_headers(self) -> "FraudPreventionHeaderBuilder":
        """
        Sets all the fraud prevention headers in the correct order.
        """
        return (self.set_connection_method()
                .set_browser_js_user_agent()
                .set_device_id()
                .set_multi_factor()
                .set_client_public_ip_with_timestamp()
                .set_client_public_port()
                .set_client_screens()
                .set_client_timezone()
                .set_client_user_ids()
                .set_client_window_size()
                .set_vendor_forwarded_hops()
                .set_vendor_license_ids()
                .set_vendor_product_name()
                .set_vendor_public_ip()
                .set_vendor_version())

    def build(self) -> dict:
        return dict(self.headers)

class FraudPreventionHeaderBuilderFactory:
    """
    Factory to create FraudPreventionHeaderBuilder instances.
    """

    @staticmethod
    def create() -> FraudPreventionHeaderBuilder:
        client_port = FraudPreventionHeaderBuilderFactory.get_remote_port_as_string()
        return FraudPreventionHeaderBuilder(
            frappe.session.user, 
            frappe.local.request.headers, 
            frappe.local.request.cookies, 
            frappe.local.request.remote_addr, 
            client_port
        )

    @staticmethod
    def get_remote_port_as_string():
        """
        Returns the remote port as a string.
        This is used to set the client public port in fraud prevention headers.
        """
        return str(frappe.local.request.environ.get('REMOTE_PORT', '')) if frappe.local.request and frappe.local.request.environ else ''