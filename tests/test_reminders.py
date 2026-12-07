import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from moj_tauron.reminders import plan_reminders, payment_notification
from moj_tauron.const import NOTIFICATION_OPTIONS

class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
        self.today = date(2026, 12, 7)
        self.options = dict.fromkeys(NOTIFICATION_OPTIONS, True)

    def data(self, days=7, payable="20", overdue="20", stamp=None):
        stamp = stamp or self.now
        opened = SimpleNamespace(synced=stamp, count=1,
            reminder_positions=(("fake-hash",self.today+timedelta(days=days)),))
        return SimpleNamespace(synced=stamp, open_invoices=opened,
            payable=Decimal(payable), overdue=Decimal(overdue))

    def plan(self, data, seen=(), today=None, options=None):
        return plan_reminders(data,self.now,today or self.today,
                              self.options if options is None else options,seen)

    def test_disabled_and_zero(self):
        self.assertEqual(self.plan(self.data(),options={})[1],{})
        self.assertEqual(self.plan(self.data(payable="0"))[1],{})
        self.assertEqual(self.plan(self.data(payable="-20"))[1],{})

    def test_thresholds_and_restart(self):
        d=self.data()
        seen,g=self.plan(d)
        self.assertEqual(g,{"7":1})
        self.assertEqual(self.plan(d,list(seen))[1],{})
        seen,g=self.plan(d,seen,self.today+timedelta(days=4))
        self.assertEqual(g,{"3":1})
        seen,g=self.plan(d,seen,self.today+timedelta(days=6))
        self.assertEqual(g,{"1":1})
        self.assertEqual(self.plan(d,seen,self.today+timedelta(days=8))[1],{"overdue":1})

    def test_catchup_urgent_only(self):
        seen,g=self.plan(self.data(days=0))
        self.assertEqual(g,{"1":1})
        self.assertEqual(self.plan(self.data(days=0),seen)[1],{})

    def test_stale_missing_incomplete(self):
        self.assertEqual(self.plan(self.data(stamp=self.now-timedelta(hours=8)))[1],{})
        d=self.data(); d.open_invoices=None
        self.assertEqual(self.plan(d)[1],{})
        d=self.data(); d.open_invoices.count=2
        self.assertEqual(self.plan(d)[1],{})
        d=self.data(); d.payable=None
        self.assertEqual(self.plan(d)[1],{})

    def test_overdue_requires_validated_overdue(self):
        self.assertEqual(self.plan(self.data(days=-1,overdue="0"))[1],{})
        d=self.data(days=-1)
        seen,g=self.plan(d)
        self.assertEqual(g,{"overdue":1})
        self.assertEqual(self.plan(d,seen)[1],{})

    def test_multiple_positions(self):
        d=self.data(days=3)
        d.open_invoices.count=2
        d.open_invoices.reminder_positions += (("another",self.today+timedelta(days=7)),)
        self.assertEqual(self.plan(d)[1],{"3":1,"7":1})


class PaymentNotificationTests(unittest.TestCase):
    setUp = ReminderTests.setUp
    data = ReminderTests.data
    def snapshot(self, payable="20", days=3, stamp=None):
        d = self.data(days=days, payable=payable, overdue="0", stamp=stamp)
        d.current = Decimal(payable)
        d.credit = Decimal(0)
        d.open_invoices.amount = Decimal(payable)
        d.open_invoices.next_due = self.today + timedelta(days=days)
        if payable == "0":
            d.open_invoices.count = 0
            d.open_invoices.reminder_positions = ()
            d.open_invoices.next_due = None
        return d

    def maintain(self, data, groups=None, existing=None):
        return payment_notification(data,self.now,self.today,groups or {},existing)

    def test_paid_and_credit_clear(self):
        d=self.snapshot("0")
        self.assertEqual(self.maintain(d,existing="old"),("dismiss",None))
        d.credit=Decimal("10")
        self.assertEqual(self.maintain(d,existing="old"),("dismiss",None))

    def test_partial_payment_updates_existing(self):
        action,message=self.maintain(self.snapshot("20"),{"3":1})
        self.assertEqual(action,"create")
        action,new=self.maintain(self.snapshot("12"),existing=message)
        self.assertEqual(action,"create")
        self.assertIn("12.00 zł",new)
        self.assertEqual(self.maintain(self.snapshot("12"),existing=new),(None,None))

    def test_manual_dismiss_not_recreated_without_new_threshold(self):
        self.assertEqual(self.maintain(self.snapshot()),(None,None))
        self.assertEqual(self.maintain(self.snapshot(),{"3":1})[0],"create")

    def test_stale_zero_does_not_clear(self):
        self.assertEqual(self.maintain(self.snapshot("0",stamp=self.now-timedelta(hours=8)),existing="old"),(None,None))

    def test_missing_or_inconsistent_zero_does_not_clear(self):
        d=self.snapshot("0")
        d.open_invoices=None
        self.assertEqual(self.maintain(d,existing="old"),(None,None))
        d=self.snapshot("0")
        d.current=Decimal("12")
        self.assertEqual(self.maintain(d,existing="old"),(None,None))
        d=self.snapshot("0")
        d.open_invoices.amount=Decimal("12")
        self.assertEqual(self.maintain(d,existing="old"),(None,None))
        d=self.snapshot("0")
        d.overdue=None
        self.assertEqual(self.maintain(d,existing="old"),(None,None))

    def test_zero_with_open_positions_keeps_alert(self):
        d=self.snapshot("20")
        d.payable=d.current=Decimal(0)
        self.assertEqual(self.maintain(d,existing="old"),(None,None))

    def test_paid_position_removed_while_other_remains(self):
        d=self.snapshot("12",days=10)
        action,message=self.maintain(d,existing="old with two positions")
        self.assertEqual(action,"create")
        self.assertIn("Liczba pozycji faktur do zapłaty: 1.",message)
        self.assertIn("za 10 dni",message)
