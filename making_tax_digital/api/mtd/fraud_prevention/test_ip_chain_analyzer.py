from frappe.tests.utils import FrappeTestCase
from making_tax_digital.api.mtd.fraud_prevention.ip_chain_analyzer import IPChainAnalyzer
from making_tax_digital.api.mtd.fraud_prevention.server_public_ip_resolver import ServerPublicIPResolver

class TestIPChainAnalyzer(FrappeTestCase):
    def test_is_public_ip_check_with_public_ipv4_returns_true(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertTrue(analyzer.is_public_ip("203.187.228.36"))

    def test_is_public_ip_check_with_private_ipv4_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip("192.168.0.1"))
        self.assertFalse(analyzer.is_public_ip("10.0.0.1"))
        self.assertFalse(analyzer.is_public_ip("172.16.5.4"))  # 172.16.0.0 - 172.31.255.255

    def test_is_public_ip_check_with_loopback_ipv4_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip("127.0.0.1"))  

    def test_is_public_ip_check_with_link_local_ipv4_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip("169.254.10.20"))   

    def test_is_public_ip_check_with_public_ipv6_returns_true(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertTrue(analyzer.is_public_ip("2001:4860:4860::8888"))

    def test_is_public_ip_check_with_private_ipv6_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip("fd00::1"))

    def test_is_public_ip_check_with_link_local_ipv6_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip("fe80::1"))

    def test_is_public_ip_check_with_loop_back_ipv6_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip("::1"))

    def test_is_public_ip_check_invalid_ips_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip("999.999.999.999"))
        self.assertFalse(analyzer.is_public_ip("abcd"))
        self.assertFalse(analyzer.is_public_ip(""))

    def test_is_public_ip_check_with_empty_string_and_white_spaces_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip(""))
        self.assertFalse(analyzer.is_public_ip("     "))
        self.assertFalse(analyzer.is_public_ip("\n"))
        self.assertFalse(analyzer.is_public_ip("\t"))

    def test_is_public_ip_check_with_none_returns_false(self):
        analyzer = TestIPChainAnalyzerFactory.create()
        self.assertFalse(analyzer.is_public_ip(None))

    def test_get_xff_ip_list_check_multiple_ips_with_spaces_returns_clean_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for="1.1.1.1, 2.2.2.2 ,  3.3.3.3"
        )
        self.assertEqual(analyzer.get_xff_ip_list(), ["1.1.1.1", "2.2.2.2", "3.3.3.3"])

    def test_get_xff_ip_list_check_single_ip_returns_single_element_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for="4.4.4.4"
        )
        self.assertEqual(analyzer.get_xff_ip_list(), ["4.4.4.4"])

    def test_get_xff_ip_list_check_empty_string_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for=""
        )
        self.assertEqual(analyzer.get_xff_ip_list(), [])

    def test_get_xff_ip_list_check_none_value_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for=None
        )
        self.assertEqual(analyzer.get_xff_ip_list(), [])

    def test_get_xff_ip_list_check_lowercase_header_key_returns_correct_list(self):
        headers = {
            "x-forwarded-for": "5.5.5.5, 6.6.6.6"
        }
        analyzer = TestIPChainAnalyzerFactory.create_with_headers(headers)
        self.assertEqual(analyzer.get_xff_ip_list(), ["5.5.5.5", "6.6.6.6"])

    def test_get_xff_ip_list_check_extra_commas_returns_list_ignoring_blanks(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for="7.7.7.7,,8.8.8.8,"
        )
        self.assertEqual(analyzer.get_xff_ip_list(), ["7.7.7.7", "8.8.8.8"])

    def test_get_forwarded_for_ip_list_check_single_ipv4_returns_single_element_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for=192.0.2.60'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["192.0.2.60"])

    def test_get_forwarded_for_ip_list_check_multiple_ipv4_entries_returns_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for=192.0.2.60, for=198.51.100.17'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["192.0.2.60", "198.51.100.17"])

    def test_get_forwarded_for_ip_list_check_quoted_ipv4_returns_unquoted_ip(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for="192.0.2.60"'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["192.0.2.60"])

    def test_get_forwarded_for_ip_list_check_ipv6_returns_unbracketed_ipv6(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for="[2001:db8:cafe::17]"'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["2001:db8:cafe::17"])

    def test_get_forwarded_for_ip_list_check_ipv6_with_port_returns_clean_ip(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for="[2001:db8:cafe::17]:4711"'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["2001:db8:cafe::17"])

    def test_get_forwarded_for_ip_list_check_multiple_forwarded_with_ipv6_and_port_returns_clean_ipv6_ips(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='by=_proxy1;for="[2001:db8:cafe::17]:4711", by=_proxy2;for="[2001:db8::2]:8080"'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["2001:db8:cafe::17", "2001:db8::2"])


    def test_get_forwarded_for_ip_list_check_quoted_ipv6_returns_unquoted_unbracketed_ipv6(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for="[\t2001:db8::1]"'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["2001:db8::1"])

    def test_get_forwarded_for_ip_list_check_multiple_entries_with_by_and_for_returns_list_of_for_ips(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='by=_proxy1;for=203.0.113.60, by=_proxy2;for="[2001:db8::2]"'
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), ["203.0.113.60", "2001:db8::2"])

    def test_get_forwarded_for_ip_list_check_malformed_entry_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='by=203.0.113.43'  # no "for=" field
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), [])

    def test_get_forwarded_for_ip_list_check_empty_header_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded=''
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), [])

    def test_get_forwarded_for_ip_list_check_none_header_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded=None
        )
        self.assertEqual(analyzer.get_forwarded_for_ip_list(), [])   

    def test_get_full_ip_chain_check_only_xff_present_returns_xff_and_remote_addr(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='1.2.3.4, 5.6.7.8',
            remote_addr='9.9.9.9'
        )
        self.assertEqual(analyzer.get_ip_chain_from_xff_or_forwarded(), ['1.2.3.4', '5.6.7.8', '9.9.9.9'])

    def test_get_full_ip_chain_check_only_forwarded_present_returns_forwarded_and_remote_addr(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for=1.2.3.4, for=5.6.7.8',
            remote_addr='9.9.9.9'
        )
        self.assertEqual(analyzer.get_ip_chain_from_xff_or_forwarded(), ['1.2.3.4', '5.6.7.8', '9.9.9.9'])

    def test_get_full_ip_chain_check_xff_and_forwarded_both_present_xff_should_get_priority(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='1.2.3.4',
            forwarded='for=5.6.7.8',
            remote_addr='9.9.9.9'
        )
        self.assertEqual(analyzer.get_ip_chain_from_xff_or_forwarded(), ['1.2.3.4', '9.9.9.9'])

    def test_get_full_ip_chain_check_remote_addr_already_in_xff_should_not_be_duplicated(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='1.2.3.4, 9.9.9.9',
            remote_addr='9.9.9.9'
        )
        self.assertEqual(analyzer.get_ip_chain_from_xff_or_forwarded(), ['1.2.3.4', '9.9.9.9'])
   
    def test_get_full_ip_chain_check_no_headers_returns_only_remote_addr(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            remote_addr='9.9.9.9'
        )
        self.assertEqual(analyzer.get_ip_chain_from_xff_or_forwarded(), ['9.9.9.9'])

    def test_get_full_ip_chain_check_empty_xff_falls_back_to_forwarded(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='',
            forwarded='for=5.6.7.8',
            remote_addr='9.9.9.9'
        )
        self.assertEqual(analyzer.get_ip_chain_from_xff_or_forwarded(), ['5.6.7.8', '9.9.9.9'])

    def test_get_full_ip_chain_no_xff_no_forwarded_no_remote_addr_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for=None,
            forwarded=None,
            remote_addr=None
        )
        self.assertEqual(analyzer.get_ip_chain_from_xff_or_forwarded(), [])

    def test_get_ip_chain_containing_only_public_ip_check_xff_mixed_private_and_public_returns_only_public(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='192.168.1.1, 8.8.8.8, 10.0.0.1',
            remote_addr='9.9.9.9'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_ip_chain_containing_only_public_ip(), ['8.8.8.8', '9.9.9.9', server_public_ip])
   
    def test_get_ip_chain_containing_only_public_ip_check_all_private_ips_returns_only_public_remote_addr(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='192.168.0.1, 10.0.0.2',
            remote_addr='8.8.4.4'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_ip_chain_containing_only_public_ip(), ['8.8.4.4', server_public_ip])

    def test_get_ip_chain_containing_only_public_ip_check_all_private_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='10.0.0.1, 172.16.0.1',
            remote_addr='192.168.1.1'
        )
        self.assertEqual(analyzer.get_ip_chain_containing_only_public_ip(), [])

    def test_get_ip_chain_containing_only_public_ip_check_only_remote_addr_public_returns_remote_addr(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            remote_addr='1.2.3.4'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_ip_chain_containing_only_public_ip(), ['1.2.3.4', server_public_ip])

    def test_get_ip_chain_containing_only_public_ip_check_ipv6_mixed_returns_only_public(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for="[fd00::1]", for="[2001:4860:4860::8888]"',
            remote_addr='fe80::1'  # link-local
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_ip_chain_containing_only_public_ip(), ['2001:4860:4860::8888', server_public_ip])

    def test_get_ip_chain_containing_only_public_ip_check_invalid_ips_returns_only_valid_public(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='invalid_ip, 8.8.8.8',
            remote_addr='1.1.1.1'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_ip_chain_containing_only_public_ip(), ['8.8.8.8', '1.1.1.1', server_public_ip])

    def test_get_ip_chain_containing_only_public_ip_no_xff_no_forwarded_no_remote_addr_returns_empty_list(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for=None,
            forwarded=None,
            remote_addr=None
        )
        self.assertEqual(analyzer.get_ip_chain_containing_only_public_ip(), [])

    def test_get_client_public_ip_check_mixed_private_and_public_xff_returns_first_public(self):
        analyzer = TestIPChainAnalyzerFactory.create(
             x_forwarded_for='10.0.0.1, 192.168.0.5, 8.8.8.8, 9.9.9.9',
            remote_addr='1.2.3.4'
        )
        self.assertEqual(analyzer.get_client_public_ip(), '8.8.8.8')

    def test_get_client_public_ip_check_all_private_returns_none(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='10.0.0.1, 192.168.1.1',
            remote_addr='172.16.0.1'
        )
        self.assertIsNone(analyzer.get_client_public_ip())

    def test_get_client_public_ip_check_forwarded_ipv6_returns_first_public_ipv6(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for="[2001:4860:4860::8888]", for="[fd00::1]"',
            remote_addr='::1'
        )
        self.assertEqual(analyzer.get_client_public_ip(), '2001:4860:4860::8888')

    def test_get_client_public_ip_check_invalid_ip_in_chain_returns_first_valid_public(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='not-an-ip, 1.1.1.1',
            remote_addr='2.2.2.2'
        )
        self.assertEqual(analyzer.get_client_public_ip(), '1.1.1.1')

    def test_get_server_public_ip_check_xff_mixed_returns_server_public_ip(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='192.168.0.1, 8.8.8.8',
            remote_addr='9.9.9.9'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_server_public_ip(), server_public_ip)

    def test_get_server_public_ip_check_single_public_ip_returns_server_public_ip(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='10.0.0.1, 192.168.0.1',
            remote_addr='8.8.8.8'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_server_public_ip(), server_public_ip)

    def test_get_server_public_ip_check_all_private_returns_server_public_ip(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='10.0.0.1, 192.168.1.1',
            remote_addr='172.16.0.1'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_server_public_ip(), server_public_ip)

    def test_get_server_public_ip_check_ipv6_mixed_returns_server_public_ip(self):
        analyzer = TestIPChainAnalyzerFactory.create(
            forwarded='for="[2001:4860:4860::8888]", for="[fd00::1]"',
            remote_addr='2a02:db8::1'
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_server_public_ip(), server_public_ip)

    def test_get_server_public_ip_when_request_header_has_server_ip_should_return_it_instead_of_resolving_server_ip(self):
        """
        If client request headers are having server public ip then give it priority instead of resolving server public ip again.
        """
        analyzer = TestIPChainAnalyzerFactory.create(
            x_forwarded_for='10.0.0.1, 192.168.1.1',
            remote_addr='172.16.0.1',
            server_ip_resolved_by_client='18.170.31.13' # Client resolved server public IP
        )
        server_public_ip = ServerPublicIPResolver.get_public_ip()
        self.assertEqual(analyzer.get_server_public_ip(), '18.170.31.13')
        self.assertNotEqual(analyzer.get_server_public_ip(), server_public_ip)

class TestIPChainAnalyzerFactory:
    @staticmethod
    def create(
        x_forwarded_for: str = None,
        forwarded: str = None,
        remote_addr: str = "8.8.8.8",
        server_ip_resolved_by_client: str = None
    ) -> IPChainAnalyzer:
        headers = {}
        if x_forwarded_for is not None:
            headers["X-Forwarded-For"] = x_forwarded_for
        if forwarded is not None:
            headers["Forwarded"] = forwarded
        if server_ip_resolved_by_client is not None:
            headers[IPChainAnalyzer.CUSTOM_CLIENT_HEADER_VENDOR_PUBLIC_IP] = server_ip_resolved_by_client
        return IPChainAnalyzer(headers=headers, remote_addr=remote_addr)
    
    @staticmethod
    def create_with_headers(
        headers: dict,
        remote_addr: str = "8.8.8.8"
    ) -> IPChainAnalyzer:
        return IPChainAnalyzer(headers=headers, remote_addr=remote_addr)