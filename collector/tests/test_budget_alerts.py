"""Weekly ad budget warnings: from actual spend only, once per level per week, WhatsApp / email only."""

import sys
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import notify  # noqa: E402


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=()):
        self.params = params

    def fetchall(self):
        return self.rows


def row(outlet, spent, budget=10000):
    return {"outlet_id": outlet, "platform": "zomato", "weekly_amount": Decimal(budget), "spent": Decimal(spent), "upto": date(2026, 12, 3)}


class BudgetAlerts(unittest.TestCase):
    def test_80_percent_and_used_are_separate_and_below_that_is_silent(self):
        cur = Cursor([row(1, 7999), row(2, 8100), row(3, 10500)])
        got = notify._budget_events(cur, datetime(2026, 12, 4, 6, tzinfo=timezone.utc))
        self.assertEqual(cur.params, (date(2026, 11, 30), date(2026, 12, 4)))
        self.assertEqual([e["ref"] for e in got], ["budget:2:zomato:2026-11-30:near", "budget:3:zomato:2026-11-30:used"])
        text = got[0]["text"]({"brand": "B", "area": "Kondapur", "outlet_name": ""})
        self.assertEqual(text, "B · Kondapur · Zomato ads: 80% of weekly budget used, ₹8,100 of ₹10,000 as of 03 Dec")
        self.assertTrue(all(e["no_push"] and e["kind"] == "ads" for e in got))


if __name__ == "__main__":
    unittest.main()
