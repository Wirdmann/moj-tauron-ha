import unittest
from decimal import Decimal
from unittest.mock import patch
from types import SimpleNamespace
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from requests.adapters import BaseAdapter
from moj_tauron.secure_client import ReadOnlySession, SecureTauronClient, SecurityError, checked_url, energy_get_url, blocked_url_details
from moj_tauron.vendor_tauron import parsers, ParseError

BASE = 'https://moj.tauron.pl'
LOGIN = 'https://logowanie.tauron.pl/realms/ext/protocol/cas/login'
ACTION = 'https://logowanie.tauron.pl/realms/ext/login-actions/authenticate'

class FakeAdapter(BaseAdapter):
    def __init__(self, routes):
        self.routes = routes
        self.calls = []
    def send(self, request, **kwargs):
        self.calls.append((request.method, request.url))
        status, headers, body = self.routes[(request.method, request.url)]
        r = requests.Response()
        r.status_code = status
        r.headers.update(headers)
        r.url = request.url
        r.request = request
        r._content = body.encode()
        r._content_consumed = True
        return r
    def close(self):
        pass

class SecurityTests(unittest.TestCase):
    def client(self, routes):
        c = SecureTauronClient('test@example.invalid', 'fake-password')
        a = FakeAdapter(routes)
        c.session.mount('https://', a)
        self.addCleanup(c.close)
        return c, a

    def test_allowed(self):
        checked_url('GET', BASE + '/Home/Pages/Pulpit')
        checked_url('POST', BASE + '/api/sitecore/EbokInvoiceList/LoadMoreInvoicesProducts')
        checked_url('POST', ACTION)

    def test_energy_known_relative_routes(self):
        for path in ("/api/sitecore/EnergyConsumption/Monthly",
                     "api/sitecore/EnergyConsumption/Monthly",
                     "/api/sitecore/energyconsumption/monthly/#chart"):
            self.assertEqual(energy_get_url(path), BASE + "/api/sitecore/EnergyConsumption/Monthly")
        self.assertEqual(energy_get_url("historia-odczytow-licznika-prad/szczegoly?cid=fake#tab"),
                         BASE + "/Home/Pages/historia-odczytow-licznika-prad/szczegoly?cid=fake")

    def test_energy_unknown_routes_still_blocked(self):
        for path in ("https://evil.invalid/api/sitecore/EnergyConsumption/Monthly",
                     "http://moj.tauron.pl/api/sitecore/EnergyConsumption/Monthly",
                     "https://user@moj.tauron.pl/api/sitecore/EnergyConsumption/Monthly",
                     "/api/sitecore/EnergyConsumption/Export", "/unknown"):
            with self.subTest(path=path), self.assertRaises(SecurityError):
                energy_get_url(path)

    def test_diagnostic_never_exposes_unknown_path_or_query(self):
        self.assertEqual(blocked_url_details(BASE + "/private-fake?token=fake#secret"),
                         ("portal", "unknown", True))

    def test_direct_monthly_uses_authenticated_payer_and_fixed_endpoint(self):
        y = datetime.now(ZoneInfo("Europe/Warsaw")).year - 1
        url = (BASE + "/api/sitecore/EnergyConsumption/Monthly"
               + f"?billingNumber=12345678&yearToYear=true&from={y}-01-01&to={y}-12-31")
        body = '[{"Year":%d,"Month":1,"ConsumptionTotal":42}]' % y
        c,a = self.client({("GET",url):(200,{},body)})
        c._logged_in = True
        with patch.object(c,"get_payer",return_value=SimpleNamespace(number="12345678",medium="Prąd")) as payer:
            rows = c.get_monthly_consumption("12345678",years=[y])
        payer.assert_called_once_with("12345678")
        self.assertEqual(a.calls,[("GET",url)])
        self.assertEqual(rows[0].consumption,Decimal("42"))

    def test_direct_monthly_rejects_non_electric_payer(self):
        c,a = self.client({})
        c._logged_in = True
        y = datetime.now(ZoneInfo("Europe/Warsaw")).year
        with patch.object(c,"get_payer",return_value=SimpleNamespace(number="12345678",medium="Gaz")):
            with self.assertRaises(ParseError):
                c.get_monthly_consumption("12345678",years=[y])
        self.assertEqual(a.calls,[])

    def test_direct_monthly_rejects_wrong_year(self):
        c,a = self.client({})
        c._logged_in = True
        y = datetime.now(ZoneInfo("Europe/Warsaw")).year
        with patch.object(c,"get_payer",return_value=SimpleNamespace(number="12345678",medium="Prąd")), patch.object(c,"_get_json",return_value=[{"Year":y-1,"Month":1,"ConsumptionTotal":42}]):
            with self.assertRaises(ParseError):
                c.get_monthly_consumption("12345678",years=[y])
        self.assertEqual(a.calls,[])

    def test_bad_origins(self):
        for url in ('http://moj.tauron.pl/', 'https://moj.tauron.pl.evil.invalid/',
                    'https://evil.invalid/', 'https://user@moj.tauron.pl/',
                    'https://moj.tauron.pl:444/', 'https://moj.tauron.pl/#x'):
            with self.subTest(url=url), self.assertRaises(SecurityError):
                checked_url('GET', url)

    def test_write_and_unknown_endpoints(self):
        for method, path in [('POST','/api/sitecore/EbokShortListPP/SetName'),
                             ('GET','/api/sitecore/Home/LogOut'),
                             ('GET','/api/sitecore/EbokArchiveDocuments/GetDocumentImage'),
                             ('POST','/Home/Pages/Pulpit'), ('GET','/unknown')]:
            with self.subTest(path=path), self.assertRaises(SecurityError):
                checked_url(method, BASE + path)

    def test_normal_login(self):
        c,a = self.client({('GET',BASE+'/'):(302,{'Location':LOGIN},''),
            ('GET',LOGIN):(200,{},f'<form id="kc-form-login" action="{ACTION}"></form>'),
            ('POST',ACTION):(302,{'Location':BASE+'/?ticket=fake'},''),
            ('GET',BASE+'/?ticket=fake'):(200,{},'ok')})
        c.login()
        self.assertTrue(c._logged_in)
        self.assertEqual(len(a.calls),4)

    def test_login_via_gateway(self):
        gateway = 'https://logowanie.tauron.pl/login'
        c,a = self.client({('GET',BASE+'/'):(302,{'Location':gateway},''),
            ('GET',gateway):(302,{'Location':LOGIN},''),
            ('GET',LOGIN):(200,{},f'<form id="kc-form-login" action="{ACTION}"></form>'),
            ('POST',ACTION):(302,{'Location':BASE+'/?ticket=fake'},''),
            ('GET',BASE+'/?ticket=fake'):(200,{},'ok')})
        c.login()
        self.assertTrue(c._logged_in)
        self.assertEqual(len(a.calls),5)

    def test_gateway_post_and_other_login_paths_blocked(self):
        for method,path in [('POST','/login'), ('GET','/unknown'), ('POST','/realms/ext/protocol/cas/login')]:
            with self.subTest(method=method,path=path), self.assertRaises(SecurityError):
                checked_url(method,'https://logowanie.tauron.pl'+path)

    def test_malicious_form(self):
        c,a = self.client({('GET',BASE+'/'):(302,{'Location':LOGIN},''),
            ('GET',LOGIN):(200,{},'<form id="kc-form-login" action="https://evil.invalid/"></form>')})
        with self.assertRaises(SecurityError): c.login()
        self.assertEqual(len(a.calls),2)

    def test_redirect_to_foreign_domain(self):
        c,a = self.client({('GET',BASE+'/'):(302,{'Location':'https://evil.invalid/'},'')})
        with self.assertRaises(SecurityError): c.login()
        self.assertEqual(len(a.calls),1)

    def test_redirect_repeating_post(self):
        c,a = self.client({('GET',BASE+'/'):(302,{'Location':LOGIN},''),
            ('GET',LOGIN):(200,{},f'<form id="kc-form-login" action="{ACTION}"></form>'),
            ('POST',ACTION):(307,{'Location':ACTION},'')})
        with self.assertRaises(SecurityError): c.login()
        self.assertEqual(len(a.calls),3)

    def test_tls_and_proxy(self):
        c,a = self.client({})
        for kwargs in ({'verify':False}, {'proxies':{'https':'http://evil.invalid'}}):
            with self.assertRaises(SecurityError): c.session.get(BASE+'/',**kwargs)
        self.assertEqual(a.calls,[])

    def test_memory_only(self):
        c,a = self.client({})
        self.assertIsNone(c.session_file)
        c.session.cookies.set('test','fake')
        c.close()
        self.assertFalse(c.session.cookies)

    def test_missing_balance_fails(self):
        # A recognized payer row with the monetary field missing.
        html='<div class="invoice-row">Numer adresata: 12345678</div>'
        with self.assertRaises(ParseError): parsers.parse_balances(html)

    def test_valid_balance(self):
        html='<div class="invoice-row">Numer adresata: 12345678<div class="amount-column"><span class="amount">150,96 zł</span></div></div>'
        self.assertEqual(parsers.parse_balances(html)[0][0].total,Decimal('150.96'))

if __name__ == '__main__': unittest.main()
