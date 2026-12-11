"""Order history parsing. The rows below are made up (no customer data). Run from collector/:
    ./.venv/bin/python -m unittest tests.test_orders
"""

import sys
import unittest
from unittest import mock
from datetime import date, datetime
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zomato import orders  # noqa: E402

HEAD = "Restaurant ID,Order ID,Order Placed At,Order Status,Items in order,Bill subtotal,Total,Cancellation / Rejection reason,Customer ID,Customer Phone"
CSV = "\n".join([
    HEAD,
    '111,9001,"09:15 PM, November 10 2026",Delivered,"1 x Butter Chicken, 2 x Garlic Naan, 1 x Dal, Makhani (Large)",1530,1155,,555,9999999999',
    '111,9002,"06:26 PM, November 10 2026",Delivered,1 x Malai Tikka,640,545,,556,9999999998',
    '111,9003,"12:24 AM, November 10 2026",Rejected,2 x Malai Tikka,1280,1000,Restaurant is closed,557,9999999997',
    '222,9004,"07:00 PM, November 10 2026",Delivered,1 x Other Store Item,100,100,,558,9999999996',
    '111,9005,"not a time",Delivered,1 x Bad Row,100,100,,559,9999999995',
    '111,9006,"01:00 PM, November 10 2026",Delivered,,100,100,,560,9999999994',
])


class Parsing(unittest.TestCase):
    def test_items_and_quantities(self):
        self.assertEqual(orders.parse_items("1 x Butter Chicken, 2 x Garlic Naan"), [("Butter Chicken", 1), ("Garlic Naan", 2)])
        self.assertEqual(orders.parse_items("1 x Dal, Makhani (Large), 1 x Rice"), [("Dal, Makhani (Large)", 1), ("Rice", 1)])
        self.assertEqual(orders.parse_items("1 x Naan, 2 x Naan"), [("Naan", 3)])
        self.assertEqual(orders.parse_items(""), [])

    def test_time_is_india_time(self):
        t = orders.parse_time("09:15 PM, November 10 2026")
        self.assertEqual((t.hour, t.minute, t.utcoffset().total_seconds()), (21, 15, 19800))
        self.assertIsNone(orders.parse_time("nonsense"))

    def test_report_rows_keep_no_customer_fields(self):
        rows = orders.parse_report(CSV, {"111": 7})
        self.assertEqual({r["order_id"] for r in rows}, {"9001", "9002", "9003"})  # other store, bad time and empty items skipped
        for r in rows:
            self.assertFalse({"Customer ID", "Customer Phone", "customer", "phone"} & set(r))
            self.assertNotIn("9999999", " ".join(str(v) for v in r.values()))
        multi = [r for r in rows if r["order_id"] == "9001"]
        self.assertEqual([(r["item"], r["qty"], r["unit_price"]) for r in multi],
                         [("Butter Chicken", 1, None), ("Garlic Naan", 2, None), ("Dal, Makhani (Large)", 1, None)])
        single = next(r for r in rows if r["order_id"] == "9002")
        self.assertEqual((single["unit_price"], single["subtotal"], single["total"]), (D("640.00"), D("640"), D("545")))
        late = next(r for r in rows if r["order_id"] == "9003")
        self.assertEqual((late["status"], late["reason"], late["order_date"]), ("Rejected", "Restaurant is closed", date(2026, 11, 9)))
        self.assertEqual(late["unit_price"], D("640.00"))  # 1280 / 2

    def test_windows_cover_the_range_once(self):
        spans = orders.windows(date(2026, 11, 1), date(2026, 11, 16))
        self.assertEqual(spans[0][0], date(2026, 11, 1))
        self.assertEqual(spans[-1][1], date(2026, 11, 16))
        days = [(b - a).days + 1 for a, b in spans]
        self.assertEqual(sum(days), 16)
        self.assertTrue(all(d <= orders.CHUNK_DAYS for d in days))

    def test_user_ids(self):
        import os
        os.environ["ORDER_USER_IDS"] = "main:381, bad:x ,other:77"
        self.assertEqual(orders.user_ids(), {"main": "381", "other": "77"})
        os.environ.pop("ORDER_USER_IDS")


class StaleToken(unittest.TestCase):
    """Zomato's gateway answers 419 when the saved CSRF token is stale: ask for a new one once, otherwise report an expired login."""

    def setUp(self):
        orders._TOKENS.clear()

    @staticmethod
    def reply(status, data=None, content=b""):
        r = mock.Mock(status_code=status, ok=status < 400, content=content, text="{}")
        r.json.return_value = data or {}
        return r

    def test_a_fresh_token_is_asked_for_and_the_request_retried(self):
        posts = [self.reply(419), self.reply(200, {"csrf": "NEW"}), self.reply(200, {"download_link": "https://files.example/x.csv"})]
        with mock.patch("requests.post", side_effect=posts) as post, mock.patch("requests.get", return_value=self.reply(200, content=CSV.encode())):
            text = orders._download({"csrf": "old", "__Host-zmxcsrft": "old"}, "1", "111", date(2026, 11, 10), date(2026, 11, 10))
        self.assertEqual(text, CSV)
        self.assertEqual(post.call_args_list[2].kwargs["headers"]["x-zomato-csrft"], "NEW")
        self.assertEqual(orders._TOKENS["old"], "NEW")

    def test_no_new_token_means_an_expired_login(self):
        posts = [self.reply(419), self.reply(200, {})]
        with mock.patch("requests.post", side_effect=posts):
            with self.assertRaises(PermissionError):
                orders._download({"csrf": "old"}, "1", "111", date(2026, 11, 10), date(2026, 11, 10))


class Harness:
    """Runs the Zomato orders job against 30 fake stores and reports which ids Zomato was asked for."""

    def run_all(self, refused_ids, count=30, batch=10, have=frozenset(), force=False, env=None):
        stores = [{"outlet_id": i, "res_id": 1000 + i, "account_id": 1, "brand": "B", "outlet_name": f"S{i}"} for i in range(count)]
        asked = []

        def download(cookies, uid, ids, a, b):
            asked.append(ids.split(","))
            if any(int(x) in refused_ids for x in ids.split(",")):
                raise PermissionError("Zomato refused the order history request (403)")
            return "ok"

        cur = mock.MagicMock()
        cur.fetchall.return_value = stores
        txn = mock.MagicMock()
        txn.__enter__.return_value = cur
        with mock.patch.object(orders.db, "transaction", return_value=txn), \
             mock.patch.object(orders.db, "get_account", return_value={"id": 1, "label": "main"}), \
             mock.patch.object(orders.db, "load_credentials", return_value={}), \
             mock.patch.object(orders.db, "mark_session_expired") as expired, \
             mock.patch.object(orders, "_cookies", return_value={"csrf": "x"}), \
             mock.patch.object(orders, "config", return_value={}), \
             mock.patch.object(orders, "user_ids", return_value={"main": "1"}), \
             mock.patch.object(orders, "BATCH", batch), mock.patch.object(orders.time, "sleep"), \
             mock.patch.object(orders.alerts, "incident"), \
             mock.patch.object(orders, "_download", side_effect=download), \
             mock.patch.object(orders, "parse_report", side_effect=lambda text, outlets: [{"res": r} for r in outlets]), \
             mock.patch.object(orders, "outlets_with_yesterday", return_value=set(have)), \
             mock.patch.dict(orders.os.environ, env or {}), \
             mock.patch.object(orders, "save", side_effect=lambda rows: len(rows)):
            result = orders.run_all(["main"], force=force)
        reached = {int(x) for ids in asked for x in ids}
        self.result = result
        return reached, expired


class RefusedStores(Harness, unittest.TestCase):
    """A few stores Zomato refuses (a wrong id, a store the login cannot open) must not stop the stores after them.
    Before: three refusals in a row ended the whole login's run, so every store listed after them stopped updating."""

    def test_three_refused_stores_in_the_middle_do_not_stop_the_stores_after_them(self):
        reached, expired = self.run_all({1010, 1011, 1012})
        self.assertTrue({1020, 1025, 1029} <= reached)   # the stores listed after the refused ones were still asked
        expired.assert_not_called()                      # the login answered for the others: it is fine

    def test_a_login_nothing_answers_for_is_still_flagged_expired(self):
        _, expired = self.run_all(set(range(1000, 1030)))
        expired.assert_called_once()


class OnlyWhatIsMissing(Harness, unittest.TestCase):
    """The job runs again through the morning: a run only asks for the stores that do not have yesterday yet."""

    def test_stores_that_already_have_yesterday_are_left_alone(self):
        reached, _ = self.run_all(set(), have=set(range(0, 20)))
        self.assertEqual(reached, {1000 + i for i in range(20, 30)})

    def test_nothing_is_asked_once_every_store_has_yesterday(self):
        reached, _ = self.run_all(set(), have=set(range(30)))
        self.assertEqual(reached, set())
        self.assertTrue(self.result)

    def test_force_and_backfill_read_every_store(self):
        self.assertEqual(len(self.run_all(set(), have=set(range(30)), force=True)[0]), 30)
        self.assertEqual(len(self.run_all(set(), have=set(range(30)), env={"BACKFILL_FROM": "2026-12-05"})[0]), 30)

    def test_pending_keeps_stores_not_in_have(self):
        stores = [{"outlet_id": i} for i in range(5)]
        self.assertEqual([s["outlet_id"] for s in orders.pending(stores, {1, 3})], [0, 2, 4])

    def test_yesterday_counts_only_when_read_after_that_day_ended(self):
        from datetime import datetime
        now = datetime(2026, 12, 9, 8, 0, tzinfo=orders.IST)
        day, ended = orders.yesterday_cutoff(now)
        self.assertEqual(str(day), "2026-12-08")
        self.assertEqual(ended, datetime(2026, 12, 9, 5, 0, tzinfo=orders.IST))   # the service day runs 5 am to 5 am


if __name__ == "__main__":
    unittest.main()
