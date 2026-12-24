"""Rejected / timed-out orders: reading the dashboard's order list entries (made-up order, same shape as the real response)."""

import sys
import unittest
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


if __name__ == "__main__":
    unittest.main()
