import json
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from moj_tauron.api import make_snapshot
from moj_tauron.vendor_tauron import parsers, ParseError
from moj_tauron.vendor_tauron.models import BalanceBreakdown

F = Path(__file__).parent / 'fixtures'

class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.p = parsers.parse_payers((F/'dashboard.html').read_text())[0]
        self.b = parsers.parse_balances(json.loads((F/'invoice_list.json').read_text())['ResultHtml'])[0][0]
    def test_fixture(self):
        s = make_snapshot(self.p, self.b)
        self.assertEqual(s.balance, Decimal('150.96'))
        self.assertEqual(s.payable, Decimal('150.96'))
        self.assertEqual(s.overdue, Decimal('0'))
        self.assertEqual(s.due, date(2026,12,21))
        self.assertEqual(s.next_amount, Decimal('150.96'))
    def test_missing_breakdown(self):
        s = make_snapshot(self.p, replace(self.b, combined=None, overdue=None))
        self.assertIsNone(s.payable)
        self.assertIsNone(s.overdue)
    def test_unverified_credit_sign(self):
        s = make_snapshot(self.p, replace(self.b, total=Decimal('-12.34')))
        self.assertIsNone(s.credit)
        self.assertIsNone(s.payable)
    def test_credit_from_portal_style_breakdown(self):
        # Synthetic example, not real customer data.
        z = Decimal("0")
        amount = Decimal("42.37")
        credit_section = BalanceBreakdown(-amount, z, amount)
        zero_section = BalanceBreakdown(z, z, z)
        b = replace(self.b, total=amount, overdue=credit_section,
                    current=zero_section, combined=credit_section,
                    headline_has_plus=True, headline_credit=True)
        s = make_snapshot(self.p, b)
        self.assertEqual(s.balance, amount)
        self.assertEqual(s.credit, amount)
        self.assertEqual(s.payable, z)
        self.assertEqual(s.overdue, z)
        self.assertEqual(s.current, z)

    def test_conflicting_credit_indicator(self):
        s = make_snapshot(self.p, replace(self.b, headline_credit=True))
        self.assertIsNone(s.payable)
        self.assertIsNone(s.credit)
        self.assertIsNone(s.overdue)

    def test_inconsistent_breakdown(self):
        b = replace(self.b, combined=replace(self.b.combined, total=Decimal("1")))
        s = make_snapshot(self.p, b)
        self.assertIsNone(s.payable)
        self.assertIsNone(s.credit)

    def test_unmarked_credit_is_unknown(self):
        amount = Decimal("42.37")
        z = Decimal("0")
        section = BalanceBreakdown(-amount, z, amount)
        b = replace(self.b, total=amount, overdue=section,
                    current=BalanceBreakdown(z,z,z), combined=section)
        s = make_snapshot(self.p, b)
        self.assertIsNone(s.credit)
        self.assertIsNone(s.payable)

    def test_parser_credit_indicator_and_unicode_minus(self):
        html = ('<div class="invoice-row">Numer adresata: 12345678'
                '<div class="amount-column"><span class="amount">+ 42,37 zł</span>'
                '<div>Nadpłata</div></div></div>')
        b = parsers.parse_balances(html)[0][0]
        self.assertTrue(b.headline_has_plus)
        self.assertTrue(b.headline_credit)
        self.assertEqual(b.total, Decimal("42.37"))
        self.assertEqual(parsers.parse_pln("−42,37 zł"), Decimal("-42.37"))

    def test_payer_mismatch(self):
        with self.assertRaises(ParseError):
            make_snapshot(self.p, replace(self.b, payer_number='999'))
