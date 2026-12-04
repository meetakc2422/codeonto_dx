"""Swiggy payouts: an expired login is named and stops only its own stores; one refused store stops nothing."""

import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from swiggy import payouts  # noqa: E402

GOOD, DEAD = 1, 2
STORES = [{"outlet_id": i, "res_id": 100 + i, "account_id": DEAD if i % 2 else GOOD, "brand": "B", "outlet_name": f"O{i}"}
          for i in range(1, 41)]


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


class SwiggyPayoutLogins(unittest.TestCase):
    def setUp(self):
        accounts = {"good": {"id": GOOD, "label": "good"}, "dead": {"id": DEAD, "label": "dead"}}
        mock.patch.object(payouts, "config").start()
        mock.patch.object(payouts, "WORKERS", 1).start()
        mock.patch.object(payouts.db, "transaction", fake_transaction).start()
        mock.patch.object(payouts.db, "get_account", lambda cur, p, a: accounts[a]).start()
        mock.patch.object(payouts.db, "load_credentials", lambda a: {"access_token": a["id"]}).start()
        self.expired = mock.patch("core.db.mark_session_expired").start()
        self.alert = mock.patch.object(payouts.alerts, "incident").start()
        self.asked, self.refuse = [], lambda token, res_id: token == DEAD

        def fetch_cycles(token, res_id, start, end):
            self.asked.append(res_id)
            if self.refuse(token, res_id):
                raise PermissionError("Swiggy session expired")
            return []

        mock.patch.object(payouts, "fetch_cycles", fetch_cycles).start()
        self.addCleanup(mock.patch.stopall)

    def test_an_expired_login_is_flagged_and_named_and_the_other_login_finishes(self):
        ok = payouts.run_all(["good", "dead"], headless=True)
        good = {s["res_id"] for s in STORES if s["account_id"] == GOOD}
        self.assertTrue(good <= set(self.asked))
        self.assertLess(len(set(self.asked) - good), len(good))  # the dead login's later stores are not asked
        self.assertFalse(ok)
        self.expired.assert_called_once()
        self.assertEqual(self.expired.call_args.args[0], DEAD)
        self.alert.assert_called_once()
        self.assertIn("dead", self.alert.call_args.args[0])

    def test_one_refused_store_does_not_expire_its_login(self):
        self.refuse = lambda token, res_id: res_id == 101
        self.assertTrue(payouts.run_all(["good", "dead"], headless=True))
        self.assertEqual(set(self.asked), {s["res_id"] for s in STORES})
        self.expired.assert_not_called()
        self.alert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
