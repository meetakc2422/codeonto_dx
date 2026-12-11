"""Numbers that look wrong, emailed once each before they reach a client. Run from collector/:
    ./.venv/bin/python -m unittest tests.test_odd_data
"""

import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import odd_data as odd  # noqa: E402

TODAY = date(2026, 12, 11)


def history(sales=10000.0, orders=25.0, days=28, **recent):
    """28 normal days before the checked ones, then the given {days_ago: (sales, orders)}."""
    out = {TODAY - timedelta(days=odd.RECENT_DAYS + 1 + i): {"sales": sales, "orders": orders} for i in range(days)}
    for ago, (s, o) in recent.items():
        out[TODAY - timedelta(days=int(ago[1:]))] = {"sales": s, "orders": o}
    return out


class Sales(unittest.TestCase):
    def find(self, days):
        return odd.sales_findings({("zomato", 1): days}, {1: "Greedy's · Dwarka"}, TODAY)

    def test_a_normal_day_is_quiet(self):
        self.assertEqual(self.find(history(d1=(11000.0, 27.0))), [])

    def test_far_above_or_below_normal_is_flagged(self):
        self.assertIn("5.0× its usual ₹10,000", self.find(history(d1=(50000.0, 120.0)))[0]["what"])
        self.assertIn("only 10% of its usual", self.find(history(d2=(1000.0, 3.0)))[0]["what"])

    def test_inconsistent_or_negative_figures_are_flagged(self):
        self.assertIn("orders but no sales", self.find(history(d1=(0.0, 12.0)))[0]["what"])
        self.assertIn("but no orders", self.find(history(d1=(900.0, 0.0)))[0]["what"])
        self.assertIn("negative", self.find(history(d1=(-50.0, 2.0)))[0]["what"])

    def test_small_or_new_outlets_are_not_judged(self):
        self.assertEqual(self.find(history(sales=1500.0, orders=4.0, d1=(9000.0, 20.0))), [])  # usual is too small to judge
        self.assertEqual(self.find(history(days=5, d1=(90000.0, 200.0))), [])  # not enough history yet

    def test_a_day_without_data_is_left_to_the_gap_email(self):
        self.assertEqual(self.find(history()), [])


class Same(unittest.TestCase):
    def test_two_outlets_with_the_very_same_day_are_flagged(self):
        day = {TODAY - timedelta(days=1): {"sales": 23456.5, "orders": 61.0}}
        found = odd.same_findings({("swiggy", 1): day, ("swiggy", 2): dict(day), ("zomato", 3): dict(day)},
                                  {1: "A · One", 2: "A · Two", 3: "A · Three"}, TODAY)
        self.assertEqual(len(found), 1)  # the Zomato outlet is another app: not the same report
        self.assertEqual(found[0]["outlet"], "A · One = A · Two")

    def test_a_few_orders_alike_is_chance(self):
        day = {TODAY - timedelta(days=1): {"sales": 500.0, "orders": 2.0}}
        self.assertEqual(odd.same_findings({("swiggy", 1): day, ("swiggy", 2): dict(day)}, {1: "a", 2: "b"}, TODAY), [])


class EmailedOnce(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        mock.patch.object(odd, "SEEN_FILE", Path(self.tmp.name) / "seen.json").start()

        @contextmanager
        def transaction():
            yield None

        mock.patch.object(odd.db, "transaction", transaction).start()
        self.findings = [{"key": "pay:zomato:1955:2026-11-30:2026-12-06:payout_mismatch", "kind": "Payouts that don't add up",
                          "platform": "zomato", "outlet": "Greedy's · Jalvayu Towers", "what": "30 Nov to 06 Dec: payout doesn't match its orders"}]
        mock.patch.object(odd, "find_all", lambda cur, today: list(self.findings)).start()
        self.send = mock.patch.object(odd.alerts, "send_email", return_value=True).start()
        mock.patch.dict("os.environ", {"ALERT_OPS_EMAILS": "ops@example.com"}).start()
        self.addCleanup(mock.patch.stopall)

    def test_a_finding_is_sent_once_and_a_new_one_later(self):
        self.assertTrue(odd.run_all([]))
        self.assertTrue(odd.run_all([]))
        self.assertEqual(self.send.call_count, 1)
        self.findings.append({**self.findings[0], "key": "sales:zomato:1955:2026-12-10", "kind": "Sales far off the outlet's normal", "what": "10 Dec: x"})
        odd.run_all([])
        self.assertEqual(self.send.call_count, 2)
        self.assertIn("1 number(s) look wrong", self.send.call_args[0][1])

    def test_a_failed_email_is_tried_again(self):
        self.send.return_value = False
        self.assertFalse(odd.run_all([]))
        self.send.return_value = True
        odd.run_all([])
        self.assertEqual(self.send.call_count, 2)
