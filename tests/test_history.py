from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import unittest
from moj_tauron.history import collect_pages, summarize
from moj_tauron.vendor_tauron import ParseError

class HistoryTests(unittest.TestCase):
    def test_complete_pages(self):
        rows = [SimpleNamespace(id=str(i)) for i in range(60)]
        self.assertEqual(collect_pages(lambda offset,limit: SimpleNamespace(total=60,items=rows[offset:offset+limit]),lambda r:r.id),rows)

    def test_repeated_page(self):
        rows = [SimpleNamespace(id="fake")]
        with self.assertRaises(ParseError):
            collect_pages(lambda **kw: SimpleNamespace(total=2,items=rows),lambda r:r.id)

    def test_incomplete_page(self):
        with self.assertRaises(ParseError):
            collect_pages(lambda **kw: SimpleNamespace(total=2,items=[]),lambda r:r.id)

    def test_summary_separates_years(self):
        rows = [SimpleNamespace(date=date(2025,12,31),amount=Decimal("10.25")),
                SimpleNamespace(date=date(2026,1,1),amount=Decimal("20.75"))]
        s = summarize(rows,start=date(2025,1,1),end=date(2026,3,1),synced=datetime.now(timezone.utc),
                      date_of=lambda r:r.date,amount_of=lambda r:r.amount,status_of=lambda r:None)
        self.assertEqual(s.year_total,Decimal("20.75"))
        self.assertEqual(s.previous_year_total,Decimal("10.25"))
        self.assertEqual(s.latest_amount,Decimal("20.75"))
