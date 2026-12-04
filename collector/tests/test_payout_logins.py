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
