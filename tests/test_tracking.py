import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from moj_tauron.tracking import observe, document_key
from moj_tauron.history import open_invoices
from moj_tauron.vendor_tauron import ParseError

class TrackingTests(unittest.TestCase):
    def test_baseline_and_restart(self):
        a=(document_key("fake-a"),"2026-01-01","12")
        b=(document_key("fake-b"),"2026-01-02","20")
        seen,new=observe(None,[a])
        self.assertEqual(new,[])
        seen,new=observe(seen,[a,b])
        self.assertEqual(new,[b])
        seen,new=observe(list(seen),[])
        self.assertEqual(new,[])
        self.assertEqual(observe(seen,[a,b])[1],[])

    def test_open_positions(self):
        r=SimpleNamespace(type="Faktura",amount_to_pay=Decimal("12"),due_date=date(2026,1,2),issue_date=date(2026,1,1),number="fake")
        c=SimpleNamespace(get_open_invoices=lambda *a,**kw:[r])
        s=open_invoices(c,"fake",date(2025,1,1),date(2026,1,3),datetime.now(timezone.utc))
        self.assertEqual(s.count,1)
        self.assertEqual(s.overdue_count,1)
        self.assertEqual(s.amount,Decimal("12"))
        self.assertEqual(s.next_due,date(2026,1,2))

    def test_empty_open_positions(self):
        c=SimpleNamespace(get_open_invoices=lambda *a,**kw:[])
        s=open_invoices(c,"fake",date(2025,1,1),date(2026,1,3),datetime.now(timezone.utc))
        self.assertEqual(s.count,0)
        self.assertIsNone(s.next_due)

    def test_invalid_open_position(self):
        r=SimpleNamespace(type="Faktura",amount_to_pay=Decimal("12"),due_date=None,issue_date=None,number="fake")
        c=SimpleNamespace(get_open_invoices=lambda *a,**kw:[r])
        with self.assertRaises(ParseError):
            open_invoices(c,"fake",date(2025,1,1),date(2026,1,3),datetime.now(timezone.utc))
