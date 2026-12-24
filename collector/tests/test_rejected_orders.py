"""Rejected / timed-out orders: reading the dashboard's order list entries (made-up order, same shape as the real response)."""

import sys
import unittest
import unittest.mock
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zomato import rejected_orders as ro  # noqa: E402

TODAY = date(2026, 12, 22)


def snippet(status="REJECTED", when="10:56 AM | 22 December", items="2 x Aloo Paratha (2pcs)", amount="₹420.00", reason="Rejected by customer", oid=8900000001):
    cell = lambda t, c="grey-700": {"text": f"<regular-200|{{{c}|{t}}}>", "isMarkdown": True}
    return {"id": oid, "primaryTag": {"label": {"text": f"<semibold-200|{{white-500|{status}}}>"}}, "topRightText": cell(when),
            "infoList": [{"leftText": cell(f"ID: {oid}"), "rightText": cell("By A Customer")},
                         {"leftText": cell(items), "rightText": cell(amount)},
                         {"leftText": cell(reason, "red-600")}]}


class ParseTests(unittest.TestCase):
    def test_styled_text_is_unwrapped(self):
        self.assertEqual(ro.plain({"text": "<regular-200|{grey-700|By Anirudh Singh}>"}), "By Anirudh Singh")
        self.assertEqual(ro.plain("plain text"), "plain text")
        self.assertEqual(ro.plain(None), "")

    def test_a_rejected_order(self):
        o = ro.parse_order(snippet(), TODAY)
        self.assertEqual((o["order_id"], o["state"], o["items"], str(o["amount"]), o["reason"]), ("8900000001", "rejected", "2 x Aloo Paratha (2pcs)", "420.00", "Rejected by customer"))
        self.assertEqual((o["placed_at"].hour, o["placed_at"].minute, o["placed_at"].day, o["placed_at"].month), (10, 56, 22, 12))
        self.assertEqual(o["placed_at"].utcoffset().total_seconds(), 5.5 * 3600)

    def test_a_timed_out_order(self):
        self.assertEqual(ro.parse_order(snippet(status="TIMEOUT", reason="Not accepted in time"), TODAY)["state"], "timeout")
        self.assertEqual(ro.parse_order(snippet(status="TIMED OUT"), TODAY)["state"], "timeout")

    def test_afternoon_and_midnight_times(self):
        self.assertEqual(ro.parse_time("2:31 PM | 22 December", TODAY).hour, 14)
        self.assertEqual(ro.parse_time("12:05 AM | 22 December", TODAY).hour, 0)

    def test_an_order_without_an_amount_or_reason_still_reads(self):
        s = snippet()
        s["infoList"] = s["infoList"][:2]
        s["infoList"][1].pop("rightText")
        o = ro.parse_order(s, TODAY)
        self.assertIsNone(o["amount"])
        self.assertEqual(o["reason"], "")

    def test_unreadable_entries_are_skipped(self):
        self.assertIsNone(ro.parse_order({"id": 1}, TODAY))
        self.assertIsNone(ro.parse_order(snippet(when="sometime"), TODAY))

    def test_around_new_year_a_late_december_order_is_last_year(self):
        at = ro.parse_time("11:50 PM | 31 December", date(2027, 1, 1))
        self.assertEqual((at.year, at.month, at.day), (2026, 12, 31))



class AskingTests(unittest.TestCase):
    """Zomato as it answered on 23 Dec 2026: more than 5 outlets at once get no list, only orderHistoryUnavailableConfig."""

    def setUp(self):
        self.asked = []
        self.rejected = {"7": 111, "12": 222, "18": 333}
        self.dead = set()

        def page(cookies, ids, day, postback):
            self.asked.append(len(ids))
            if len(ids) > 5 or self.dead & set(ids):
                return {"hasMore": False, "orderHistoryUnavailableConfig": {"title": "x"}, "outletFilterData": {}}
            return {"hasMore": False, "snippets": [snippet(oid=self.rejected[i]) for i in ids if i in self.rejected]}
        for name, fake in (("_fetch_page", page), ("pause", lambda: None)):
            patcher = unittest.mock.patch.object(ro, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.ids = [str(i) for i in range(1, 19)]

    def listed(self, groups):
        return sorted(o["order_id"] for got, _ in groups for o in got)

    def test_a_refused_group_is_not_no_orders(self):
        with self.assertRaises(ro.Unavailable):
            ro.fetch_orders({}, self.ids, TODAY)

    def test_a_refused_group_is_halved_until_it_is_answered(self):
        groups = ro.fetch_group({}, self.ids, TODAY)
        self.assertEqual(self.listed(groups), ["111", "222", "333"])
        self.assertEqual(sorted(i for _, g in groups for i in g), sorted(self.ids))

    def test_groups_of_ten_still_find_every_order(self):
        got = []
        for i in range(0, 18, 10):
            got += self.listed(ro.fetch_group({}, self.ids[i:i + 10], TODAY))
        self.assertEqual(sorted(got), ["111", "222", "333"])
        self.assertEqual(self.asked, [10, 5, 5, 8, 4, 4])

    def test_one_outlet_zomato_never_shows_does_not_hide_the_others(self):
        self.dead = {"8"}
        with self.assertLogs(ro.log, "ERROR") as logs:
            self.assertEqual(self.listed(ro.fetch_group({}, ["7", "8", "12"], TODAY)), ["111", "222"])
        self.assertIn("8", logs.output[0])

    def test_whose_order_it_is(self):
        self.assertEqual(ro.find_outlets({}, ["11", "12", "13"], TODAY, {"222"}), {"222": "12"})


if __name__ == "__main__":
    unittest.main()
