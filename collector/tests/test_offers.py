"""Live offers: telling one offer from another, and what counts as added or removed."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.offers import clean, diff, key  # noqa: E402
from swiggy.offers import parse as swiggy_parse  # noqa: E402

try:
    from zomato.offers import parse as zomato_parse  # noqa: E402
except ImportError:  # menu_proxy needs requests, which only the collector's venv has
    zomato_parse = None


def o(text="", code=""):
    return {"text": text, "code": code}


class Keys(unittest.TestCase):
    def test_code_wins_and_ignores_case(self):
        self.assertEqual(key(o("Flat ₹100 OFF", "save100")), key(o("another wording", "SAVE100")))

    def test_without_a_code_the_text_is_the_key(self):
        self.assertEqual(key(o("Items  starting at ₹99")), key(o("items starting at ₹99")))

    def test_bank_and_card_offers_are_left_out(self):
        bank = [o("20% OFF UPTO ₹125", "BOBDC125"), o("15% OFF", "SBIVISADC100"), o("10% OFF", "VISAPLATINUMCC"), o("10% off with HDFC Bank cards")]
        mine = [o("Flat ₹220 OFF above ₹699", "FEAST40ON49"), o("50% off boba", "BOBA50"), o("40% OFF up to ₹65 above ₹49")]
        self.assertEqual(clean(bank + mine), mine)

    def test_clean_drops_blanks_and_repeats(self):
        self.assertEqual(clean([o("A", "X1"), o("A again", "x1"), o(), o("B")]), [o("A", "X1"), o("B")])


class Diff(unittest.TestCase):
    def test_removed_and_added(self):
        added, removed = diff([o("A", "X1"), o("B", "X2")], [o("B", "X2"), o("C", "X3")])
        self.assertEqual([x["code"] for x in added], ["X3"])
        self.assertEqual([x["code"] for x in removed], ["X1"])

    def test_no_change(self):
        self.assertEqual(diff([o("A", "X1")], [o("A changed words", "X1")]), ([], []))

    def test_everything_gone(self):
        self.assertEqual(len(diff([o("A", "X1"), o("B")], [])[1]), 2)


class SwiggyParse(unittest.TestCase):
    def test_header_offers_with_codes(self):
        resp = {"success": {"cards": [{"card": {"card": {"@type": "type.googleapis.com/swiggy.presentation.food.v2.CompactMenuHeader",
                "offers": {"offers": [{"info": {"header": "60% OFF UPTO ₹120", "description": "ABOVE ₹199", "couponCode": "USE TRYNEW"}},
                                      {"info": {"header": "Free delivery", "description": "", "couponCode": ""}}]}}}}]}}
        self.assertEqual(swiggy_parse(resp), [o("60% OFF UPTO ₹120 ABOVE ₹199", "TRYNEW"), o("Free delivery")])

    def test_no_header_means_no_offers(self):
        self.assertEqual(swiggy_parse({"success": {"cards": []}}), [])


class Alert(unittest.TestCase):
    def test_a_missing_expected_offer_is_mailed_once_and_not_repeated_as_removed(self):
        from unittest import mock

        from core import offers

        gone = o("Flat ₹100 OFF", "SAVE100")
        with mock.patch.object(offers.alerts, "send_email") as send:
            offers.alert("zomato", [{"name": "Tandoor · Sector 29", "added": [], "removed": [gone], "missing": [gone]}])
        body = send.call_args[0][2]
        self.assertEqual(body.count("SAVE100"), 1)
        self.assertIn("Not running", body)
        self.assertIn("1 missing or removed", body)


class Pacing(unittest.TestCase):
    def test_every_call_waits_at_least_the_pause_after_the_previous_one_even_when_seeding(self):
        import os
        from unittest import mock

        from core import offers

        stamps = []
        targets = [{"outlet_id": i, "name": f"o{i}", "res_id": str(i)} for i in range(3)]

        def read(t):
            stamps.append(time.monotonic())
            return [o("A", "X1")]

        with mock.patch.dict(os.environ, {"OFFERS_SEED": "1"}), mock.patch.object(offers, "PAUSE_SEC", 0.2), \
                mock.patch.object(offers, "targets", return_value=targets), mock.patch.object(offers, "save", return_value=([], [], True)), \
                mock.patch.object(offers, "seed", return_value=0):
            offers.run("zomato", read)
        self.assertEqual(len(stamps), 3)
        self.assertTrue(all(b - a >= 0.19 for a, b in zip(stamps, stamps[1:])), stamps)


class Locate(unittest.TestCase):
    ROW = {"outlet_id": 7, "brand": "Mamagoto", "outlet_name": "Khan Market", "area": "", "city": "", "pin_lat": None, "pin_lng": None, "pin_name": None, "pin_address": None}

    def locate(self, row, spot):
        from unittest import mock

        from core import offers

        calls = []
        with mock.patch.object(offers.db, "transaction") as tx:
            got = offers.locate("zomato", row, lambda *a: calls.append(("pin", a[:2])) or spot, lambda q: calls.append(("text", q)) or spot)
        return got, calls, tx

    def test_google_pin_is_used_first_and_the_spot_is_saved(self):
        spot = {"lat": 28.6, "lng": 77.2, "city_id": 1, "serviceable": True}
        got, calls, tx = self.locate({**self.ROW, "pin_lat": 28.6, "pin_lng": 77.2, "city": "Delhi"}, spot)
        self.assertEqual((got, calls), (spot, [("pin", (28.6, 77.2))]))
        tx.assert_called_once()

    def test_without_a_pin_it_searches_area_and_city(self):
        got, calls, _ = self.locate({**self.ROW, "city": "Delhi"}, {"lat": 1.0, "lng": 2.0, "serviceable": True})
        self.assertEqual(calls, [("text", "Khan Market Delhi")])

    def test_nothing_to_search_by_or_not_served_saves_nothing(self):
        got, calls, tx = self.locate(self.ROW, {"serviceable": True})
        self.assertEqual((got, calls), (None, []))
        got, _, tx = self.locate({**self.ROW, "city": "Delhi"}, {"lat": 1.0, "lng": 2.0, "serviceable": False})
        self.assertIsNone(got)
        tx.assert_not_called()


@unittest.skipIf(zomato_parse is None, "collector venv not active")
class ZomatoParse(unittest.TestCase):
    def test_code_line_attaches_to_the_offer_before_it(self):
        promo = [{"text": "Flat ₹100 OFF above ₹399"}, {"text": "Use code WELCOME100 | Min order"}, {"text": "Items starting at ₹99"}]
        promo = [{"title": {"text": p["text"]}} for p in promo]
        self.assertEqual(zomato_parse({"promo": promo}), [o("Flat ₹100 OFF above ₹399", "WELCOME100"), o("Items starting at ₹99")])


if __name__ == "__main__":
    unittest.main()


class ZomatoPageOffers(unittest.TestCase):
    def test_lines_seen_on_a_real_page_are_kept_and_badges_are_not(self):
        from zomato import offers as z
        texts = ["Free Delivery", "Offers at Cake 'O' Clocks", "Restaurant coupons", "Items at 50% off", "Offer will be applied automatically. No promo code required.",
                 "Gold exclusive offer", "Free delivery above ₹99", "renew Gold to unlock", "50% OFF", "Special Price"]
        resp = {"promo": {"offers": [{"text": t} for t in texts]}}
        self.assertEqual([o["text"] for o in z.parse(resp)], ["Items at 50% off", "Free delivery above ₹99"])
