import unittest
from unittest.mock import patch
from types import SimpleNamespace
from moj_tauron.vendor_tauron import TauronClient, ParseError, parsers

def row(number, table):
    return (f'<div class="invoice-row">Numer adresata: {number}'
            '<div class="amount-column"><span class="amount">0,00 zł</span></div></div>'
            f'<div class="row-table-container">{table}</div>')

class EmptyOpenInvoiceTests(unittest.TestCase):
    def setUp(self):
        self.client = TauronClient("fake@example.invalid", "fake")
        self.addCleanup(self.client.session.close)

    def read(self, html, response=None):
        with patch.object(self.client,"get_payer",return_value=SimpleNamespace(number="12345678")), \
             patch.object(self.client,"_invoice_rows",return_value=parsers.parse_balances(html)), \
             patch.object(self.client,"_get_json",return_value=response) as api:
            result = self.client.get_open_invoices("12345678")
            return result, api.call_count

    def test_explicit_empty_without_api(self):
        self.assertEqual(self.read(row("12345678","<p>Brak faktur</p>")),([],0))

    def test_unknown_without_context(self):
        with self.assertRaises(ParseError):
            self.read(row("12345678","<p>Trwa ładowanie</p>"))

    def test_other_payer_marker_not_used(self):
        with self.assertRaises(ParseError):
            self.read(row("12345678","") + row("87654321","<p>Brak faktur</p>"))

    def test_missing_table_not_empty(self):
        with self.assertRaises(ParseError):
            self.read('<div class="invoice-row">Numer adresata: 12345678'
                      '<div class="amount-column"><span class="amount">0,00 zł</span></div></div>')

    def test_explicit_zero_api(self):
        html = row("12345678",'<div data-invoices data-contractor-number="12345678" data-contractor-number-checksum="fake"></div>')
        self.assertEqual(self.read(html,{"status":"OK","totalCount":0,"html":None}),([],1))
        with self.assertRaises(ParseError):
            self.read(html,{"status":"OK","totalCount":1,"html":None})

    def test_invalid_api_counts(self):
        html = row("12345678",'<div data-invoices data-contractor-number="12345678" data-contractor-number-checksum="fake"></div>')
        for count in (True, False, "0", -1, 1001, None):
            with self.subTest(count=count), self.assertRaises(ParseError):
                self.read(html,{"status":"OK","totalCount":count,"html":""})

    def test_positive_api_invoice(self):
        html = row("12345678",'<div data-invoices data-contractor-number="12345678" data-contractor-number-checksum="fake"></div>')
        body = ('<tr><td><a>FAKE/01</a><div>Faktura</div></td>'
                '<td>01.12.2026</td><td>-</td><td>21.12.2026</td>'
                '<td><span class="amount">123,45 zł</span></td></tr>')
        result, calls = self.read(html,{"status":"OK","totalCount":1,"html":body})
        self.assertEqual(calls,1)
        self.assertEqual(len(result),1)
        self.assertEqual(str(result[0].amount_to_pay),"123.45")
        self.assertEqual(result[0].due_date.isoformat(),"2026-12-21")

    def test_nonempty_count_with_empty_html(self):
        html = row("12345678",'<div data-invoices data-contractor-number="12345678" data-contractor-number-checksum="fake"></div>')
        with self.assertRaises(ParseError):
            self.read(html,{"status":"OK","totalCount":1,"html":""})
