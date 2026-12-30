"""Which server reads which outlet: nothing read twice, nothing left out, never with another login."""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import run
from core import logins, notify

ACTIVE = [{"id": 1, "label": "main", "client_id": None}, {"id": 2, "label": "third", "client_id": None}, {"id": 3, "label": "second", "client_id": None},
          {"id": 4, "label": "own", "client_id": 9}]
STORES = [{"outlet_id": i, "res_id": str(i), "account_id": a} for i, a in enumerate((1, 2, 3, 3, None, 99, 4))]  # 99: switched off


def cursor(*answers):
    cur = mock.MagicMock()
    cur.fetchall.side_effect = list(answers)
    return cur


def kept(*ids):
    return [s["outlet_id"] for s in logins.keep_mine(cursor(ACTIVE), "zomato", [{"id": i} for i in ids], STORES, "test")]


class WhoReadsWhat(unittest.TestCase):
    def test_two_servers_share_every_outlet_out_once(self):
        a, b = kept(1, 2), kept(3)
        self.assertEqual(a, [0, 1, 4, 5])  # also the outlets no working login owns
        self.assertEqual(b, [2, 3])
        self.assertFalse(set(a) & set(b))

    def test_one_server_with_every_login_reads_all(self):
        self.assertEqual(kept(1, 2, 3, 4), list(range(7)))

    def test_named_outlets_are_not_dropped(self):
        with mock.patch.dict(os.environ, {"ONLY_RES_IDS": "2"}):
            self.assertEqual(kept(1), list(range(7)))

    def test_shared_logins_count_only_for_login_and_outlets(self):
        with mock.patch.dict(os.environ, {"ACCOUNTS": "zomato:main,swiggy:sw", "SHARED_ACCOUNTS": "zomato:second"}):
            main = [("zomato", "main"), ("swiggy", "sw")]
            self.assertEqual(run.configured_accounts("orders"), main)
            for task in ("session", "outlets"):
                self.assertEqual(run.configured_accounts(task), main + [("zomato", "second")])

    def test_health_names_a_login_nobody_reads_and_one_read_twice(self):
        now = datetime.now(timezone.utc)
        def ran(server, label, hours=1):
            return {"server": server, "task": "orders", "label": label, "ran_at": now - timedelta(hours=hours)}
        have = [{"label": "second", "n": 5}, {"label": "main", "n": 7}]
        self.assertEqual(logins.problems(cursor([ran("A", "main"), ran("B", "second")], have), now), [])
        self.assertIn("no server read login 'second'", logins.problems(cursor([ran("A", "main"), ran("B", "second", 50)], have), now)[0])
        self.assertIn("read by 2 servers", logins.problems(cursor([ran("A", "main"), ran("B", "main"), ran("B", "second")], have), now)[0])

    def test_a_missing_table_does_not_stop_a_job(self):
        with mock.patch.object(logins.db, "transaction", side_effect=RuntimeError("no table")):
            logins.record("zomato", "orders", ["main"])

    def test_alerts_wait_for_another_sender_and_then_leave_it(self):
        cur = mock.MagicMock()
        with mock.patch.object(notify.time, "sleep"):
            cur.fetchone.side_effect = [{"ok": False}, {"ok": True}]
            self.assertTrue(notify._my_turn(cur))
            cur.fetchone.side_effect = None
            cur.fetchone.return_value = {"ok": False}
            self.assertFalse(notify._my_turn(cur, 6))


if __name__ == "__main__":
    unittest.main()
