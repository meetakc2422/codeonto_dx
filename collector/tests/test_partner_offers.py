import sys
import unittest
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.offers import _on_now
from swiggy.partner_offers import parse

IST = timezone(timedelta(hours=5, minutes=30))
ANSWER = {"data": {"ssdSubscriptionDetails": {"ssdSubscriptionDetails": [{
    "startDate": "2026-12-01", "endDate": "2026-12-31", "tag": "FEAST", "restaurantIds": [20681, 573651], "userSegment": "ALL", "status": "ACTIVE",
    "itemGroupIds": [], "templateInfo": [{"restaurantId": 20681, "subscriptionId": "s1", "templateId": "t"}, {"restaurantId": 573651, "subscriptionId": "s2", "templateId": "t"}],
    "timeSlots": [{"dayOfWeek": "MONDAY", "startTime": {"hours": 11, "minutes": 0}, "endTime": {"hours": 23, "minutes": 0}}],
    "ssdDiscountConfiguration": {"mov": 179, "discountCap": 130, "discountPercentage": 70}}]}}}


class Parse(unittest.TestCase):
    def test_one_row_per_outlet_with_its_own_subscription_id(self):
        rows = parse(ANSWER)
        self.assertEqual([(r["rid"], r["subscription_id"]) for r in rows], [("20681", "s1"), ("573651", "s2")])
        r = rows[0]
        self.assertEqual((r["discount_pct"], r["discount_cap"], r["min_order"], r["start_date"], r["end_date"]), (70.0, 130.0, 179.0, date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(r["slots"], [{"day": "MONDAY", "from": 660, "to": 1380}])
        self.assertFalse(r["for_items"])

    def test_the_segment_arrives_as_a_list_and_a_flat_amount_as_a_big_number(self):
        real = {"data": {"ssdSubscriptionDetails": {"ssdSubscriptionDetails": [{
            "startDate": "2026-12-07", "endDate": "2026-12-24", "tag": "XENOFUSIONQRT", "restaurantIds": [506322], "userSegment": ["All Users"],
            "status": "ACTIVE", "itemGroupIds": [], "templateInfo": [], "timeSlots": [],
            "ssdDiscountConfiguration": {"mov": 399, "discountCap": 0, "discountPercentage": 15000.0}}]}}}
        (r,) = parse(real)
        self.assertEqual((r["user_segment"], r["discount_pct"], r["slots"]), ("All Users", 15000.0, []))

    def test_an_empty_or_odd_answer_gives_nothing(self):
        self.assertEqual(parse({}), [])
        self.assertEqual(parse({"data": {"ssdSubscriptionDetails": None}}), [])


class Slots(unittest.TestCase):
    slots = [{"day": "MONDAY", "from": 660, "to": 1380}]

    def test_inside_the_slot(self):
        self.assertTrue(_on_now(self.slots, datetime(2026, 12, 21, 12, 0, tzinfo=IST)))  # a Monday

    def test_outside_the_hours_or_on_another_day(self):
        self.assertFalse(_on_now(self.slots, datetime(2026, 12, 21, 9, 0, tzinfo=IST)))
        self.assertFalse(_on_now(self.slots, datetime(2026, 12, 22, 12, 0, tzinfo=IST)))

    def test_no_slots_means_always(self):
        self.assertTrue(_on_now([], datetime(2026, 12, 21, 3, 0, tzinfo=IST)))

    def test_a_day_format_we_cannot_read_is_never_judged(self):
        self.assertIsNone(_on_now([{"day": 2, "from": 0, "to": 600}], datetime(2026, 12, 21, 12, 0, tzinfo=IST)))


if __name__ == "__main__":
    unittest.main()
