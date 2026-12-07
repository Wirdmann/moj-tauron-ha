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

    def test_monthly_and_missing_months(self):
        rows = [SimpleNamespace(date=date(2026,1,1),amount=Decimal("30")),
                SimpleNamespace(date=date(2026,1,2),amount=Decimal("10")),
                SimpleNamespace(date=date(2026,3,1),amount=Decimal("7"))]
        s = summarize(rows,start=date(2025,1,1),end=date(2026,3,7),synced=datetime.now(timezone.utc),
                      date_of=lambda r:r.date,amount_of=lambda r:r.amount,status_of=lambda r:None)
        self.assertEqual(s.month_total,Decimal("7"))
        self.assertEqual(s.previous_month_total,Decimal("0"))
        self.assertEqual(s.monthly_average,Decimal("20.00"))
        self.assertEqual(dict(s.monthly)["2026-01"],"40")
        self.assertNotIn("2026-04",dict(s.monthly))

    def test_energy_missing_not_zero(self):
        from moj_tauron.history import energy
        client = SimpleNamespace(get_monthly_consumption=lambda *a,**kw: [
            SimpleNamespace(year=2026,month=1,consumption=Decimal("0")),
            SimpleNamespace(year=2026,month=2,consumption=Decimal("15"))])
        e = energy(client,"fake",date(2025,1,1),date(2026,3,1),datetime.now(timezone.utc))
        self.assertIsNone(e.month_total)
        self.assertEqual(e.previous_month_total,Decimal("15"))
        self.assertEqual(e.year_reported,Decimal("15"))
        self.assertIsNone(e.previous_year_reported)
        self.assertEqual(e.months_reported,2)

    def test_energy_duplicate_rejected(self):
        from moj_tauron.history import energy
        r = SimpleNamespace(year=2026,month=1,consumption=Decimal("15"))
        client = SimpleNamespace(get_monthly_consumption=lambda *a,**kw: [r,r])
        with self.assertRaises(ParseError):
            energy(client,"fake",date(2025,1,1),date(2026,3,1),datetime.now(timezone.utc))
