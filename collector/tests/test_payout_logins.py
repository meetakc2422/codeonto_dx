"""Zomato payouts: an expired login stops only its own stores; the other logins' stores are still read."""

import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zomato import payouts  # noqa: E402

GOOD, DEAD = 1, 2
STORES = [{"outlet_id": i, "res_id": 100 + i, "account_id": DEAD if i % 2 else GOOD, "brand": "B", "outlet_name": f"O{i}"}
          for i in range(1, 9)]


class FakeCursor:
    def __init__(self):
        self.last = ""

    def execute(self, sql, *a):
        self.last = sql

    def fetchall(self):
        return STORES if "FROM brand_outlets" in self.last else []


@contextmanager
def fake_transaction():
    yield FakeCursor()


class PayoutLogins(unittest.TestCase):
    def setUp(self):
        accounts = {"good": {"id": GOOD, "label": "good"}, "dead": {"id": DEAD, "label": "dead"}}
        mock.patch.object(payouts.db, "transaction", fake_transaction).start()
        mock.patch.object(payouts.db, "get_account", lambda cur, p, a: accounts[a]).start()
        mock.patch.object(payouts.db, "load_credentials", lambda a: a["id"]).start()
        mock.patch.object(payouts, "_cookies", lambda c: c).start()
        mock.patch.object(payouts.alerts, "incident").start()
        mock.patch.object(payouts.time, "sleep").start()
        self.asked = []

        def fetch_cycles(cookies, res_id, start, end):
            self.asked.append(res_id)
            if cookies == DEAD:
                raise PermissionError("Zomato session expired")
            return []

        mock.patch.object(payouts, "fetch_cycles", fetch_cycles).start()
        mock.patch.object(payouts, "fetch_month", return_value=None).start()  # no network
        self.addCleanup(mock.patch.stopall)

    def test_an_expired_login_does_not_stop_the_other_logins_stores(self):
        ok = payouts.run_all(["good", "dead"], headless=True)
        good = {str(100 + s["outlet_id"]) for s in STORES if s["account_id"] == GOOD}
        self.assertTrue(good <= set(self.asked))  # every store of the working login was read
        self.assertFalse(ok)  # the run still reports the failure
        payouts.alerts.incident.assert_called_once()  # one alert for the dead login, not one per store


if __name__ == "__main__":
    unittest.main()


class RateLimitPause(unittest.TestCase):
    """A 429 pauses the whole run and it carries on; only after RATE_PAUSES pauses does it stop."""

    def setUp(self):
        accounts = {"good": {"id": GOOD, "label": "good"}}
        stores = [{**s, "account_id": GOOD} for s in STORES]

        class Cursor(FakeCursor):
            def fetchall(self_):
                return stores if "FROM brand_outlets" in self_.last else []

        @contextmanager
        def transaction():
            yield Cursor()

        mock.patch.object(payouts.db, "transaction", transaction).start()
        mock.patch.object(payouts.db, "get_account", lambda cur, p, a: accounts[a]).start()
        mock.patch.object(payouts.db, "load_credentials", lambda a: a["id"]).start()
        mock.patch.object(payouts, "_cookies", lambda c: c).start()
        mock.patch.object(payouts.alerts, "incident").start()
        mock.patch.object(payouts.time, "sleep").start()
        mock.patch.object(payouts, "RATE_PAUSE_MIN", 0).start()  # no real waiting in a test
        mock.patch.object(payouts, "fetch_month", return_value=None).start()
        self.addCleanup(mock.patch.stopall)
        self.done = set()

    def run_with(self, limited_calls):
        calls = {"n": 0}

        def fetch_cycles(cookies, res_id, start, end):
            calls["n"] += 1
            if calls["n"] <= limited_calls:
                raise payouts.RateLimited("Zomato rate limit (429) on finance")
            self.done.add(res_id)
            return []

        mock.patch.object(payouts, "fetch_cycles", fetch_cycles).start()
        return payouts.run_all(["good"], headless=True)

    def test_a_429_pauses_and_every_store_is_still_read(self):
        ok = self.run_with(limited_calls=2)
        self.assertEqual(self.done, {str(100 + s["outlet_id"]) for s in STORES})
        self.assertTrue(ok)
        payouts.alerts.incident.assert_not_called()

    def test_it_stops_only_when_the_limit_outlasts_every_pause(self):
        ok = self.run_with(limited_calls=10_000)
        self.assertFalse(ok)
        self.assertEqual(self.done, set())
        payouts.alerts.incident.assert_called_once()  # one alert, not one per worker


class PaidPayoutChanged(unittest.TestCase):
    """A payout we hold as paid and checked is skipped, unless the platform now shows it differently: then it is read again and ops are told."""

    def cycle(self, status="PAID", net="6157.19"):
        from datetime import date
        from decimal import Decimal
        return {"start_date": date(2026, 11, 30), "end_date": date(2026, 12, 6), "status": status, "net_payout": Decimal(net)}

    def test_the_same_paid_payout_is_not_a_change(self):
        self.assertIsNone(payouts.paid_cycle_changed("G", "6157.40", self.cycle()))  # rounding

    def test_a_new_amount_or_status_is(self):
        self.assertIn("paid 6000 in our copy, now 6157.19 on the platform", payouts.paid_cycle_changed("G", "6000", self.cycle()))
        self.assertIn("was paid, now ON HOLD on the platform", payouts.paid_cycle_changed("G", "6157.19", self.cycle("ON HOLD")))

    def test_changes_are_sent_in_one_email(self):
        with mock.patch.object(payouts.alerts, "incident") as incident:
            payouts.report_paid_changes("zomato", [])
            incident.assert_not_called()
            payouts.report_paid_changes("zomato", ["a", "b"])
            incident.assert_called_once()
