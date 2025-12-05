import ipaddress
import re

from making_tax_digital.api.mtd.fraud_prevention.server_public_ip_resolver import ServerPublicIPResolver


class IPChainAnalyzer:
    """
    IPChainAnalyzer reconstructs the full request IP chain from HTTP headers
    (X-Forwarded-For, Forwarded) and server connection info, with the goal of 
    extracting the public client IP and the public Server IP.

    This implementation is tuned specifically for environments like Frappe
    applications that integrate with UK HMRC's MTD APIs, where correct
    fraud prevention headers must be sent.

    ---------------------------------------------------------------------------
    Design Decisions:
    ---------------------------------------------------------------------------
    1. Priority: X-Forwarded-For is preferred over Forwarded header.
       - Reason: XFF is more widely deployed and simpler to parse.
       - If XFF is absent or empty, then Forwarded is parsed as a fallback.
            Forwarded header is fully RFC 7239-compliant and supports multiple entries.
            This parser extracts the `for` fields only, safely handling IPv6 and quotes.

    2. ServerPublicIPResolver is used to get the server's public IP. This class
        uses 3rd party api call to determine the server's public IP. Please read
        the documentation of ServerPublicIPResolver for more details.

    3. remote_addr (frappe.local.request.remote_addr) is always appended last.
       - Reason: It represents the last visible hop before the app server 
         (typically NGINX or Load Balancer). If XFF/Forwarded miss this, we add it.

    3. Only public IPs are retained.
       - Reason: We want IPs visible from the public internet, as per HMRC rules.
         Private, loopback, and link-local addresses are excluded.

    4. The resulting "IP chain" should give us:
       - First public IP = client public IP
       - Last public IP = server public IP
    ---------------------------------------------------------------------------
    Typical Usage:
        analyzer = IPChainAnalyzer(frappe.local.request.headers, frappe.local.request.remote_addr)
        client_ip = analyzer.get_client_public_ip()
        server_ip = analyzer.get_server_public_ip()
        hops = analyzer.get_public_chain()
    """

    CUSTOM_CLIENT_HEADER_VENDOR_PUBLIC_IP = "ERPNext-MTD-Gov-Vendor-Public-IP"

    def __init__(self, headers: dict, remote_addr: str):
        self.headers = headers or {}
        self.remote_addr = remote_addr

    def is_public_ip(self, ip_str):
        try:
            ip = ipaddress.ip_address(ip_str)
            return not (ip.is_private or ip.is_loopback or ip.is_link_local)
        except ValueError:
            return False

    def get_xff_ip_list(self):
        xff_raw = (
            self.headers.get("X-Forwarded-For") or
            self.headers.get("x-forwarded-for") or
            ""
        )
        return [ip.strip() for ip in xff_raw.split(",") if ip.strip()]

    def get_forwarded_for_ip_list(self):
        forwarded_header = (
            self.headers.get("Forwarded") or
            self.headers.get("forwarded") or
            ""
        )
        if not forwarded_header:
            return []

        entries = [entry.strip()
                   for entry in forwarded_header.split(",") if entry.strip()]
        ip_list = []

        for entry in entries:
            match = re.search(r'for=(?:"?\[?([^\]";,]+)\]?"?)', entry)
            if match:
                raw_ip = match.group(1)
                cleaned_ip = raw_ip.strip()
                ip_list.append(cleaned_ip)

        return ip_list

    def get_ip_chain_from_xff_or_forwarded(self):
        chain = []

        xff_ips = self.get_xff_ip_list()
        if xff_ips:
            chain.extend(xff_ips)
        else:
            forwarded_ips = self.get_forwarded_for_ip_list()
            chain.extend(forwarded_ips)

        if self.remote_addr and self.remote_addr not in chain:
            chain.append(self.remote_addr)

        return chain

    def get_ip_chain_containing_only_public_ip(self):
        chain_containing_public_ips = [
            ip for ip in self.get_ip_chain_from_xff_or_forwarded() if self.is_public_ip(ip)]
        if len(chain_containing_public_ips) > 0:
            # If client request headers are having server public ip then give it priority.
            # But If not then get server public ip from ServerPublicIPResolver
            server_public_ip = self.resolve_server_public_ip()
            if server_public_ip and server_public_ip not in chain_containing_public_ips:
                chain_containing_public_ips.append(server_public_ip)
        return chain_containing_public_ips

    def get_client_public_ip(self):
        public_chain = self.get_ip_chain_containing_only_public_ip()
        return public_chain[0] if public_chain else None

    def get_server_public_ip(self):
        public_chain = self.get_ip_chain_containing_only_public_ip()
        return public_chain[-1] if len(public_chain) > 1 else self.resolve_server_public_ip()

    def get_debug_info(self):
        return {
            "X-Forwarded-For": self.headers.get("X-Forwarded-For"),
            "Forwarded": self.headers.get("Forwarded"),
            "remote_addr": self.remote_addr,
            "ip_chain_from_xff_or_forwarded": self.get_ip_chain_from_xff_or_forwarded(),
            "chain_containing_only_public_ip": self.get_ip_chain_containing_only_public_ip(),
            "client_public_ip": self.get_client_public_ip(),
            "server_public_ip": self.get_server_public_ip()
        }

    def resolve_server_public_ip(self):
        # If client request headers are having server public ip then give it priority.
        # But If not then get server public ip from ServerPublicIPResolver
        server_public_ip = self.headers.get(
            self.CUSTOM_CLIENT_HEADER_VENDOR_PUBLIC_IP) or ServerPublicIPResolver.get_public_ip()
        return server_public_ip
