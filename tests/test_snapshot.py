import json
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from moj_tauron.api import make_snapshot
from moj_tauron.vendor_tauron import parsers, ParseError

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
    def test_payer_mismatch(self):
        with self.assertRaises(ParseError):
            make_snapshot(self.p, replace(self.b, payer_number='999'))
