import json
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.competition.models import MarketRestaurant

from . import markets, swiggy, zomato

CARD = json.loads((Path(__file__).parent / "test_data" / "swiggy_restaurant_card.json").read_text())["574401"]
SPOT = {"lat": 28.6461, "lng": 77.3666, "city_id": "10459", "city": "Noida 1"}


def _rows(*names_ids):
    return [{"res_id": i, "name": n, "rating": 4.0, "distance_km": d, "delivery_time": "30-35 mins", "area": "A", "address": "", "ratings": "",
             "cost_for_two": "", "cuisines": [], "serviceable": True, "closed_note": "", "locality": "", "city_id": ""} for i, n, d in names_ids]


class SwiggySearchCard(SimpleTestCase):
    def test_reads_a_real_restaurant_card(self):
        r = swiggy.parse_restaurant_card(CARD)
        self.assertEqual(r["res_id"], "574401")
        self.assertEqual(r["name"], "Kake Da Hotel since 1931")
        self.assertEqual(r["area"], "Indirapuram")
        self.assertIn("windsor park", r["address"])
        self.assertEqual(r["rating"], 4.2)
        self.assertEqual(r["ratings"], "3.8K+")
        self.assertIn("North Indian", r["cuisines"])
        self.assertTrue(r["serviceable"])
        self.assertTrue(r["distance_km"])
        self.assertIn("RX_THUMBNAIL/IMAGES/VENDOR/2026/2/7/ce422778-4ed6-4729-a3e3-e7925d94feb9_574401.JPG", r["image"])
        self.assertTrue(r["image"].startswith("https://media-assets.swiggy.com/"))

    def test_garbage_is_skipped_not_raised(self):
        for bad in ("", "abc", "ﾋ\x06\x05", CARD[:40]):
            self.assertIsNone(swiggy.parse_restaurant_card(bad))


class SwiggyAdapter(SimpleTestCase):
    def test_names_puts_the_nearest_matching_branch_first(self):
        rows = _rows(("1", "Other Place", 0.5), ("395126", "Kake Da Hotel Since 1931", 17.5), ("574401", "Kake Da Hotel since 1931", 1.5))
        with mock.patch.object(swiggy, "search_restaurants", return_value=rows):
            self.assertEqual(markets.Swiggy.names(SPOT, "Kake Da Hotel")[0][0], "574401")

    def test_falls_back_to_suggest_when_search_fails(self):
        sug = [{"res_id": "395126", "name": "Kake Da Hotel", "rating": 4.1, "delivery_time": "", "area": ""}]
        with mock.patch.object(swiggy, "search_restaurants", side_effect=swiggy.SwiggyAppError("boom")), \
                mock.patch.object(swiggy, "suggest", return_value=sug):
            self.assertEqual(markets.Swiggy.names(SPOT, "Kake"), [("395126", "Kake Da Hotel")])
            q, total, rows = markets.Swiggy.search(SPOT, "Kake")
            self.assertEqual([r["res_id"] for r in rows], ["395126"])

    def test_falls_back_when_search_finds_nothing(self):
        sug = [{"res_id": "7", "name": "Biryani Blues", "rating": 4.2, "delivery_time": "", "area": ""}]
        with mock.patch.object(swiggy, "search_restaurants", return_value=[]), mock.patch.object(swiggy, "suggest", return_value=sug):
            self.assertEqual(markets.Swiggy.search(SPOT, "biryani")[2][0]["res_id"], "7")

    def test_search_caps_the_list(self):
        rows = _rows(*[(str(i), f"R{i}", 1.0) for i in range(100)])
        with mock.patch.object(swiggy, "search_restaurants", return_value=rows):
            self.assertEqual(len(markets.Swiggy.search(SPOT, "x")[2]), 40)


class ZomatoResInfo(SimpleTestCase):
    """The restaurant info page: cuisines and the weekly timings, as the app lays them out for display."""

    ANSWER = {"results": [
        {"v4_image_text_snippet_type_3": {"items": [{"title": {"text": "Test Kitchen"}, "subtitle1": {"text": "Mughlai · Chinese · Beverages · ₹350 for one"},
                                                       "subtitle2": {"text": "Lane 3, Saket, New Delhi"}}]}},
        {"accordion_snippet_type_14": {"title": {"text": "<regular-300|{green-500|Open now}> • Closes 11:59 pm"}, "expanded_state": {"subtitle_list": [
            {"subtitle1": {"text": "Monday"}, "subtitle2": {"text": "12:00 am - 1:00 am"}},
            {"subtitle1": {"text": " "}, "subtitle2": {"text": "11:30 am - 11:59 pm"}},
            {"subtitle1": {"text": "Tuesday"}, "subtitle2": {"text": "11:30 am - 11:59 pm"}}]}}},
        {"v4_image_text_snippet_type_3": {"items": [{"top_title": {"text": "Provides both delivery & dining"}}]}},
        {"text_snippet_type_5": {"title": {"text": "GST Number"}, "subtitle1": {"text": "07XXXXXXXXXX1ZH"}}}]}

    def test_cuisines_price_and_address(self):
        r = zomato.parse_res_info(self.ANSWER)
        self.assertEqual((r["name"], r["cuisines"], r["cost_text"]), ("Test Kitchen", ["Mughlai", "Chinese", "Beverages"], "₹350 for one"))
        self.assertEqual(r["address"], "Lane 3, Saket, New Delhi")
        self.assertTrue(r["delivery_and_dining"])

    def test_open_status_has_no_markup(self):
        self.assertEqual(zomato.parse_res_info(self.ANSWER)["open_text"], "Open now • Closes 11:59 pm")

    def test_a_second_slot_belongs_to_the_day_above(self):
        t = zomato.parse_res_info(self.ANSWER)["timings"]
        self.assertEqual(t, [{"day": "Monday", "slots": ["12:00 am - 1:00 am", "11:30 am - 11:59 pm"]}, {"day": "Tuesday", "slots": ["11:30 am - 11:59 pm"]}])

    def test_legal_and_tax_details_are_not_kept(self):
        self.assertNotIn("07XXXXXXXXXX1ZH", str(zomato.parse_res_info(self.ANSWER)))

    def test_an_empty_answer_gives_empty_fields(self):
        r = zomato.parse_res_info({})
        self.assertEqual((r["cuisines"], r["timings"], r["open_text"]), ([], [], ""))


class UpstreamErrorTests(SimpleTestCase):
    def test_a_platform_failure_shows_one_plain_sentence_and_no_internals(self):
        from .errors import FRIENDLY, upstream_error

        res = upstream_error(Exception("HTTPSConnectionPool(host='api.zomato.com', port=443): Max retries exceeded; set GOOGLE_API_KEY in .env"))
        self.assertEqual(res.status_code, 502)
        self.assertEqual(res.data["detail"], FRIENDLY)
        self.assertNotIn("zomato.com", str(res.data))
        self.assertNotIn(".env", str(res.data))


import httpx  # noqa: E402

from . import errors  # noqa: E402


def _resp(status, text="{}", headers=None):
    return httpx.Response(status, text=text, headers=headers or {}, request=httpx.Request("POST", "https://example.test"))


class ZomatoCallIsRobust(SimpleTestCase):
    """Zomato's answers change without warning: none of these may crash a page."""

    def setUp(self):
        patcher = mock.patch.object(zomato, "_headers", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)
        slept = mock.patch.object(errors.time, "sleep")
        slept.start()
        self.addCleanup(slept.stop)

    def post(self):
        return zomato.post("x", {}, 28.6, 77.3)

    def test_an_answer_that_is_not_json_is_our_error_not_a_crash(self):
        with mock.patch.object(zomato.httpx, "post", return_value=_resp(200, "<html>Access Denied</html>")):
            with self.assertRaises(zomato.ZomatoAppError):
                self.post()

    def test_one_network_failure_is_retried(self):
        calls = [httpx.ConnectTimeout("slow"), _resp(200, '{"ok": 1}')]
        with mock.patch.object(zomato.httpx, "post", side_effect=calls) as post:
            self.assertEqual(self.post(), {"ok": 1})
        self.assertEqual(post.call_count, 2)

    def test_a_busy_answer_is_retried_once_then_reported(self):
        with mock.patch.object(zomato.httpx, "post", return_value=_resp(503)) as post:
            with self.assertRaises(zomato.ZomatoAppError):
                self.post()
        self.assertEqual(post.call_count, 2)

    def test_a_refused_session_is_not_retried(self):
        with mock.patch.object(zomato.httpx, "post", return_value=_resp(401)) as post:
            with self.assertRaises(zomato.ZomatoAppError):
                self.post()
        self.assertEqual(post.call_count, 1)

    def test_two_network_failures_give_our_error(self):
        with mock.patch.object(zomato.httpx, "post", side_effect=httpx.ConnectTimeout("slow")):
            with self.assertRaises(zomato.ZomatoAppError):
                self.post()


class UnexpectedFailuresOnCompetitionPages(SimpleTestCase):
    """Anything unexpected on a competition page is a plain 502 and is logged in full; the rest of the API behaves as before."""

    class Req:
        def __init__(self, path):
            self.path, self.method = path, "GET"

    def test_an_unexpected_error_on_a_competition_page_is_a_plain_502(self):
        from config.exception_handler import handler

        with self.assertLogs("config.exception_handler", level="ERROR") as logs:
            res = handler(KeyError("name"), {"request": self.Req("/api/brands/1/competition/2/zomato/cuisines")})
        self.assertEqual(res.status_code, 502)
        self.assertEqual(res.data["detail"], errors.FRIENDLY)
        self.assertIn("competition request failed", logs.output[0])

    def test_other_pages_keep_djangos_normal_behaviour(self):
        from config.exception_handler import handler

        self.assertIsNone(handler(KeyError("name"), {"request": self.Req("/api/brands/1/kpis")}))

    def test_login_and_not_found_answers_pass_through(self):
        from django.http import Http404

        from config.exception_handler import handler

        res = handler(Http404("nope"), {"request": self.Req("/api/brands/1/competition/2/zomato/cuisines")})
        self.assertEqual(res.status_code, 404)

    def test_it_is_wired_in(self):
        from django.conf import settings

        self.assertEqual(settings.REST_FRAMEWORK["EXCEPTION_HANDLER"], "config.exception_handler.handler")


class SuggestedCompetitorsTests(__import__("django.test", fromlist=["SimpleTestCase"]).SimpleTestCase):
    """Which nearby restaurants are suggested as competitors."""

    @staticmethod
    def _r(rid, name, rating=4.2, km=1.0):
        return {"res_id": rid, "name": name, "rating": rating, "distance_km": km, "delivery_time": "30 min", "offer": ""}

    def test_most_cuisines_in_common_comes_first_then_closest(self):
        from .market_api import pick_suggestions
        found = {"Biryani": [self._r("1", "A", km=3), self._r("2", "B", km=1), self._r("3", "C", km=2)],
                 "Mughlai": [self._r("3", "C", km=2), self._r("2", "B", km=1)]}
        got = pick_suggestions(found, ours=None, tracked=set())
        self.assertEqual([c["name"] for c in got], ["B", "C", "A"])  # B and C serve both; B is closer
        self.assertEqual(got[0]["cuisines"], ["Biryani", "Mughlai"])

    def test_only_places_sharing_a_cuisine_tag_are_kept(self):
        """The Coffee list holds anywhere that sells coffee: a momo shop or a juice bar is left out by its own tags, a café tagged Cafe is kept."""
        from .market_api import pick_suggestions
        found = {"Coffee": [self._r("m", "Momo Shop"), self._r("j", "Juice Bar"), self._r("c", "Cafe"), self._r("u", "Unread")],
                 "Shake": [self._r("s", "Shake Bar"), self._r("x", "Not checked")]}
        tags = {"m": ["Chinese", "Momos"], "j": ["Juices", "Beverages", "North Indian"], "c": ["Cafe", "Desserts"], "u": None, "s": ["Shakes"]}
        got = pick_suggestions(found, None, set(), cuisines_of=tags, our_cuisines=["Coffee", "Tea", "Shake"], limit=10)
        self.assertEqual(sorted(c["name"] for c in got), ["Cafe", "Shake Bar", "Unread"])  # unread tags aren't held against it; unchecked ones are left out
        self.assertEqual(next(c for c in got if c["name"] == "Cafe")["own_cuisines"], ["Cafe", "Desserts"])

    def test_checked_matches_come_before_unread_ones(self):
        from .market_api import pick_suggestions
        found = {"Coffee": [self._r("u", "Unread", km=0.5), self._r("c", "Cafe", km=2)]}
        got = pick_suggestions(found, None, set(), cuisines_of={"u": None, "c": ["Cafe"]}, our_cuisines=["Coffee"])
        self.assertEqual([c["name"] for c in got], ["Cafe", "Unread"])

    def test_without_the_check_nothing_is_left_out_for_cuisine(self):
        from .market_api import pick_suggestions
        found = {"Coffee": [self._r("m", "Momo Shop")]}
        self.assertEqual(len(pick_suggestions(found, None, set())), 1)
        self.assertEqual(len(pick_suggestions(found, None, set(), cuisines_of=None, our_cuisines=["Coffee"])), 1)

    def test_shares_cuisine_counts_synonyms_only(self):
        from .market_api import shares_cuisine
        self.assertTrue(shares_cuisine(["Coffee"], ["Café"]))
        self.assertTrue(shares_cuisine(["Shake"], ["Milkshakes"]))
        self.assertFalse(shares_cuisine(["Coffee", "Tea", "Shake"], ["Juices", "Beverages"]))
        self.assertFalse(shares_cuisine(["Coffee"], []))

    def test_leaves_out_ourselves_tracked_ones_and_poorly_rated(self):
        from .market_api import pick_suggestions
        found = {"Burger": [self._r("us", "Us"), self._r("t", "Tracked"), self._r("bad", "Bad", rating=2.1), self._r("ok", "Fine"), self._r("n", "Unrated", rating=None)]}
        got = pick_suggestions(found, ours="us", tracked={"t"})
        self.assertEqual(sorted(c["name"] for c in got), ["Fine", "Unrated"])

    def test_at_most_four(self):
        from .market_api import pick_suggestions
        found = {"Pizza": [self._r(str(i), f"R{i}", km=i) for i in range(1, 9)]}
        self.assertEqual([c["name"] for c in pick_suggestions(found, None, set())], ["R1", "R2", "R3", "R4"])

    def test_nearby_beats_far_even_with_fewer_cuisines_in_common(self):
        from .market_api import pick_suggestions
        found = {"Chinese": [self._r("far", "Far", km=6.9), self._r("near", "Near", km=2.7)], "Asian": [self._r("far", "Far", km=6.9)]}
        self.assertEqual([c["name"] for c in pick_suggestions(found, None, set())], ["Near", "Far"])  # Far matches two, but is over 5 km


class SuggestionsOrganicAndAds(SimpleTestCase):
    def _r(self, rid, name, ad=False, km=1.0):
        return {"res_id": rid, "name": name, "rating": 4.2, "distance_km": km, "delivery_time": "", "offer": "", "is_ad": ad}

    def test_organic_and_paid_are_kept_apart(self):
        from .market_api import pick_suggestions
        found = {"Biryani": [self._r("1", "Organic"), self._r("2", "Payer", ad=True)], "Mughlai": [self._r("1", "Organic"), self._r("2", "Payer", ad=True)]}
        self.assertEqual([c["name"] for c in pick_suggestions(found, None, set(), ads=False)], ["Organic"])
        paid = pick_suggestions(found, None, set(), ads=True)
        self.assertEqual([c["name"] for c in paid], ["Payer"])
        self.assertTrue(paid[0]["is_ad"])

    def test_a_restaurant_that_is_organic_somewhere_stays_organic_but_is_flagged(self):
        from .market_api import pick_suggestions
        found = {"Biryani": [self._r("1", "Both")], "Mughlai": [self._r("1", "Both", ad=True)]}
        got = pick_suggestions(found, None, set(), ads=False)
        self.assertEqual([c["name"] for c in got], ["Both"])
        self.assertTrue(got[0]["also_ad"])
        self.assertFalse(got[0]["is_ad"])
        self.assertEqual(pick_suggestions(found, None, set(), ads=True), [])

    def test_without_the_filter_everything_is_kept_as_before(self):
        from .market_api import pick_suggestions
        found = {"Biryani": [self._r("1", "A"), self._r("2", "B", ad=True)]}
        self.assertEqual(sorted(c["name"] for c in pick_suggestions(found, None, set())), ["A", "B"])


class SuggestionsPrice(SimpleTestCase):
    def _r(self, rid, name, km=1.0):
        return {"res_id": rid, "name": name, "rating": 4.2, "distance_km": km, "delivery_time": "", "offer": "", "is_ad": False}

    def test_price_is_read_from_the_text(self):
        from .market_api import price_number
        self.assertEqual(price_number("₹650 for one"), 650)
        self.assertEqual(price_number("₹1,200 for two"), 600)  # always per person, so a listing in 'for two' compares with one in 'for one'
        self.assertEqual(price_number("₹1,300 for TWO"), 650)
        self.assertIsNone(price_number(""))
        self.assertIsNone(price_number("Closed"))

    def test_a_similarly_priced_place_comes_before_a_much_cheaper_one(self):
        from .market_api import pick_suggestions
        # both serve the same cuisine at the same distance; the snack shop costs a third of ours
        found = {"North Indian": [self._r("snack", "Snack Shop"), self._r("dine", "Dine In")]}
        got = pick_suggestions(found, None, set(), cost_of={"snack": 220, "dine": 700}, our_cost=650)
        self.assertEqual([c["name"] for c in got], ["Dine In", "Snack Shop"])

    def test_unknown_prices_change_nothing(self):
        from .market_api import pick_suggestions
        found = {"North Indian": [self._r("a", "A", km=2), self._r("b", "B", km=1)]}
        self.assertEqual([c["name"] for c in pick_suggestions(found, None, set(), cost_of={}, our_cost=650)], ["B", "A"])
        self.assertEqual([c["name"] for c in pick_suggestions(found, None, set(), cost_of={"a": 650}, our_cost=None)], ["B", "A"])

    def test_nearby_still_beats_price(self):
        from .market_api import pick_suggestions
        found = {"North Indian": [self._r("far", "Far", km=6.5), self._r("near", "Near", km=1)]}
        got = pick_suggestions(found, None, set(), cost_of={"far": 650, "near": 200}, our_cost=650)
        self.assertEqual([c["name"] for c in got], ["Near", "Far"])  # over 5 km is still last, whatever the price


class AddCostsTests(TestCase):
    """Prices come from the restaurant's info page, kept for a week: a kept one is reused, a missing one is read once and kept."""

    class FakeMarket:
        code = "zomato"
        Error = Exception

        def __init__(self):
            self.asked = []

        def profile(self, place, res_id):
            self.asked.append(res_id)
            if res_id == "broken":
                raise self.Error("no answer")
            return {"cuisines": ["North Indian"], "cost_text": "₹450 for one", "address": "x", "open_text": "", "timings": []}

    def test_kept_prices_are_reused_missing_ones_read_and_failures_ignored(self):
        from django.utils import timezone
        from .market_api import _add_costs
        MarketRestaurant.objects.create(platform="zomato", res_id="kept", name="Kept", info={"cost_text": "₹700 for one", "profile_at": timezone.now().isoformat()})
        m = self.FakeMarket()
        rows = [{"res_id": "kept", "name": "Kept"}, {"res_id": "new", "name": "New"}, {"res_id": "broken", "name": "Broken"}]
        _add_costs(m, {"lat": 1, "lng": 1}, rows)
        self.assertEqual(sorted(m.asked), ["broken", "new"])  # the kept one was not asked again
        self.assertEqual((rows[0]["cost"], rows[1]["cost"]), (700, 450))
        self.assertNotIn("cost", rows[2])
        self.assertEqual(MarketRestaurant.objects.get(res_id="new").info["cost_text"], "₹450 for one")  # kept for next time


class AddCostsLimitTests(TestCase):
    """The suggestions read only a few info pages per visit, the first ones first, and don't wait past their budget."""

    class SlowMarket(AddCostsTests.FakeMarket):
        def profile(self, place, res_id):
            if res_id == "slow":
                import time
                time.sleep(1.5)
            return super().profile(place, res_id)

    def test_reads_at_most_max_reads_in_order(self):
        from .market_api import _add_costs
        m = AddCostsTests.FakeMarket()
        rows = [{"res_id": str(n), "name": str(n)} for n in range(5)]
        _add_costs(m, {"lat": 1, "lng": 1}, rows, max_reads=2)
        self.assertEqual(sorted(m.asked), ["0", "1"])
        self.assertEqual([r.get("own_cuisines") for r in rows[:3]], [["North Indian"], ["North Indian"], None])

    def test_a_slow_page_is_left_after_the_budget(self):
        import time
        from .market_api import _add_costs
        rows = [{"res_id": "fast", "name": "F"}, {"res_id": "slow", "name": "S"}]
        t = time.monotonic()
        _add_costs(self.SlowMarket(), {"lat": 1, "lng": 1}, rows, budget=0.3)
        self.assertLess(time.monotonic() - t, 1.2)
        self.assertIn("own_cuisines", rows[0])
        self.assertNotIn("own_cuisines", rows[1])


class UpstreamErrorForStaffTests(SimpleTestCase):
    def test_clients_get_the_plain_sentence_and_staff_also_get_the_reason(self):
        from .errors import FRIENDLY, upstream_error

        e = zomato.ZomatoAppError("Zomato blocked this server's IP (403 Access Denied).")
        self.assertEqual(upstream_error(e).data["detail"], FRIENDLY)
        staff = upstream_error(e, staff=True)
        self.assertEqual(staff.status_code, 502)
        self.assertTrue(staff.data["detail"].startswith(FRIENDLY))
        self.assertIn("Zomato blocked this server's IP", staff.data["detail"])


class ZomatoSearchWithOnlyRestaurantHints(SimpleTestCase):
    """A restaurant name typed when Zomato's only suggestion is that restaurant: it is shown (marked), never dropped, and never crashes."""

    HINT = {"name": "Milano Ice Cream", "kind": "", "res_id": "20283473", "search": {"x": 1}}
    SPOT = {"lat": 17.4, "lng": 78.4}

    def test_a_name_match_is_shown_even_with_no_dish_or_cuisine_suggestion(self):
        with mock.patch.object(zomato, "suggest", return_value=[self.HINT]):
            query, total, rows = markets.Zomato.search(self.SPOT, "Milano ice cream")
        self.assertEqual(query, "Milano ice cream")
        self.assertEqual([(r["name"], r["suggested"]) for r in rows], [("Milano Ice Cream", True)])

    def test_the_lists_own_details_win_when_the_restaurant_is_in_the_list(self):
        dish = {"name": "More results", "kind": "", "res_id": None, "search": {"y": 1}}
        real = {"res_id": "20283473", "name": "Milano Ice Cream", "rating": 4.2, "distance_km": 1.1, "is_ad": False, "offers": []}
        other = {"res_id": "9", "name": "Other", "rating": 4.0, "distance_km": 2.0, "is_ad": False, "offers": []}
        with mock.patch.object(zomato, "suggest", return_value=[self.HINT, dish]), \
             mock.patch.object(zomato, "search_restaurants", return_value={"total": 2, "has_more": False, "postback": None, "restaurants": [other, real]}):
            _, _, rows = markets.Zomato.search(self.SPOT, "Milano ice cream")
        self.assertEqual([r["name"] for r in rows], ["Other", "Milano Ice Cream"])  # the list's order, the name match not repeated
        self.assertNotIn("suggested", rows[1])

    def test_name_matches_come_after_the_real_results(self):
        dish = {"name": "Mughlai", "kind": "See all restaurants", "res_id": None, "search": {"y": 1}}
        real = {"res_id": "1", "name": "Baba's", "rating": 4.4, "distance_km": 9.2, "is_ad": True, "offers": []}
        stale = {"name": "Mughlai Junction", "kind": "", "res_id": "307485", "search": {"z": 1}}
        with mock.patch.object(zomato, "suggest", return_value=[dish, stale]), \
             mock.patch.object(zomato, "search_restaurants", return_value={"total": 1, "has_more": False, "postback": None, "restaurants": [real]}):
            _, _, rows = markets.Zomato.search(self.SPOT, "Mughlai")
        self.assertEqual([r["name"] for r in rows], ["Baba's", "Mughlai Junction"])

    def test_no_suggestions_at_all_gives_nothing_found(self):
        with mock.patch.object(zomato, "suggest", return_value=[]):
            _, _, rows = markets.Zomato.search(self.SPOT, "zzzz")
        self.assertEqual(rows, [])


class ZomatoNameMatchNotPushedOff(SimpleTestCase):
    def test_a_full_list_still_leaves_room_for_the_restaurant_that_was_typed(self):
        dish = {"name": "Ice Cream", "kind": "See all restaurants", "res_id": None, "search": {"y": 1}}
        hint = {"name": "Natural Ice Creams", "kind": "", "res_id": "777", "search": {"x": 1}}
        full = [{"res_id": str(i), "name": f"R{i}", "rating": 4.0, "distance_km": 1.0, "is_ad": False, "offers": []} for i in range(10)]
        with mock.patch.object(zomato, "suggest", return_value=[dish, hint]), \
             mock.patch.object(zomato, "search_restaurants", return_value={"total": 90, "has_more": True, "postback": "p", "restaurants": full}):
            _, _, rows = markets.Zomato.search({"lat": 1, "lng": 2}, "natural ice cream")
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[-1]["name"], "Natural Ice Creams")


class ZomatoSearchShowMore(SimpleTestCase):
    DISH = {"name": "Biryani", "kind": "Dish", "res_id": None, "search": {"y": 1}}
    SPOT = {"lat": 17.4, "lng": 78.4}

    @staticmethod
    def pages(count, size=6):
        """A stand-in for Zomato: `count` pages of `size` restaurants; a page is only given with the token of the one before."""
        def search_restaurants(spot, q, page=1, search=None, postback=None, **_):
            assert postback == (None if page == 1 else f"p{page - 1}"), (page, postback)
            rows = [{"res_id": str(i), "name": f"R{i}", "rating": 4.0, "distance_km": 1.0, "is_ad": False, "offers": []} for i in range((page - 1) * size, page * size)]
            return {"total": count * size, "has_more": page < count, "postback": f"p{page}", "restaurants": rows}
        return search_restaurants

    def read_all(self, hints, kind=None):
        with mock.patch.object(zomato, "suggest", return_value=hints), mock.patch.object(zomato, "search_restaurants", side_effect=self.pages(5)):
            after = {}
            _, _, rows = markets.Zomato.search(self.SPOT, "biryani", kind, after=after)
            batches, cursor = [rows], after or None
            while cursor:
                rows, cursor = markets.Zomato.more(self.SPOT, cursor)
                batches.append(rows)
        return batches

    def test_each_batch_carries_on_where_the_last_stopped_until_the_list_ends(self):
        for kind in (None, "dish"):
            batches = self.read_all([self.DISH], kind)
            self.assertEqual([len(b) for b in batches], [10, 10, 10])
            self.assertEqual([r["res_id"] for b in batches for r in b], [str(i) for i in range(30)])

    def test_results_pushed_off_by_a_name_match_come_next_and_the_match_is_not_repeated(self):
        hint = {"name": "R25", "kind": "", "res_id": "25", "search": {"x": 1}}
        far = {"name": "Far Away", "kind": "", "res_id": "999", "search": {"x": 2}}
        batches = self.read_all([self.DISH, hint, far])
        ids = [r["res_id"] for b in batches for r in b]
        self.assertEqual(ids[:10], [str(i) for i in range(8)] + ["25", "999"])
        self.assertEqual(ids[10:12], ["8", "9"])
        self.assertEqual(sorted(ids, key=int), [str(i) for i in range(30)] + ["999"])

    def test_a_restaurant_name_search_has_no_more(self):
        hint = {"name": "R1", "kind": "", "res_id": "1", "search": {"x": 1}}
        self.assertEqual(len(self.read_all([self.DISH, hint], "restaurant")), 1)


class SwiggySearchLikeTheCustomerApp(SimpleTestCase):
    def test_a_restaurant_the_dropdown_names_comes_first_even_when_the_list_lacks_it(self):
        card = lambda i, n: {"res_id": i, "name": n, "rating": 4.5, "distance_km": 11.1, "delivery_time": "20-25 mins", "area": "", "image": "", "cuisines": [], "cost_for_two": ""}
        hint = {"res_id": "5", "name": "Milano Ice Cream", "type": "RESTAURANT", "rating": 4.5, "delivery_time": "", "area": ""}
        dish = {"res_id": "9", "name": "Ice cream", "type": "DISH", "rating": None, "delivery_time": "", "area": ""}

        def nearby(spot, text, suggestion=None):
            return [card("1", "Cream Stone")] if text == "milano ice cream" else [card("5", "Milano Ice Cream")]
        with mock.patch.object(markets.Swiggy, "_nearby", side_effect=nearby), mock.patch.object(swiggy, "suggest", return_value=[hint, dish]):
            _, _, rows = markets.Swiggy.search({"lat": 1, "lng": 2}, "milano ice cream")
        self.assertEqual([r["name"] for r in rows], ["Milano Ice Cream", "Cream Stone"])
        self.assertEqual(rows[0]["distance_km"], 11.1)  # the full card, not just the dropdown's name


class SwiggyRestaurantInsideAnotherWidget(SimpleTestCase):
    @staticmethod
    def pb(*fields):
        """Protobuf bytes from (field number, str | bytes), the way the app packs them."""
        def varint(n):
            out = b""
            while True:
                out += bytes([n & 0x7F | (0x80 if n > 0x7F else 0)])
                n >>= 7
                if not n:
                    return out
        out = b""
        for f, v in fields:
            v = v.encode() if isinstance(v, str) else v
            out += varint(f << 3 | 2) + varint(len(v)) + v
        return out

    def test_the_nearest_branch_inside_a_dish_group_is_read(self):
        sla = self.pb((16, "20-25 MINS"), (17, "0.4 km"), (7, "SERVICEABLE"))
        branch = self.pb((1, "208175"), (2, "Milano Ice Cream"), (7, "Shri Krishna Temple Road, Indira Nagar"), (9, "Indiranagar"),
                         (11, "200 FOR TWO"), (12, "Ice Cream"), (18, "4.6"), (19, "10K+"), (22, sla))
        card = self.pb((1, self.pb((2, self.pb((5, branch)), ), (3, "View more outlets"))))
        value = "".join(chr(0xFF00 + b) if b >= 0x80 else chr(b) for b in card)
        got = swiggy.find_restaurants(value)
        self.assertEqual([(r["res_id"], r["area"], r["distance_km"], r["rating"], r["ratings"]) for r in got], [("208175", "Indiranagar", 0.4, 4.6, "10K+")])


    def test_dishes_and_banners_shaped_like_restaurants_are_not_read(self):
        dish = self.pb((1, "9912"), (2, "Original Whopper Chicken(XL size Bun)"), (11, "350 FOR TWO"), (18, "4.2"))
        banner = self.pb((1, "5501"), (2, "rng/md/carousel/production/v58dvs05"), (7, "swiggy://externalWidget?x=1"), (9, "let us know"), (22, self.pb((16, "30-35 MINS"))))
        card = self.pb((1, self.pb((2, dish), (3, banner))))
        value = "".join(chr(0xFF00 + b) if b >= 0x80 else chr(b) for b in card)
        self.assertEqual(swiggy.find_restaurants(value), [])


class ZomatoSearchAreas(TestCase):
    def test_short_address(self):
        from .market_api import _short_address
        self.assertEqual(_short_address("Shop 4, Road No 36, Jubilee Hills, Hyderabad"), "Jubilee Hills, Hyderabad")
        self.assertEqual(_short_address("Okhla, Delhi"), "Okhla, Delhi")
        self.assertEqual(_short_address(""), "")

    def test_a_read_address_is_kept_and_not_read_twice(self):
        from .market_api import _add_areas
        from .models import MarketRestaurant

        class M:
            code, Error = "zomato", RuntimeError
            calls = 0

            @classmethod
            def profile(cls, place, res_id):
                cls.calls += 1
                return {"cuisines": [], "cost_text": "", "address": "Shop 1, Road 2, Indiranagar, Bengaluru", "open_text": "", "timings": []}
        rows = [{"res_id": "7", "name": "Milano", "area": ""}]
        _add_areas(M, {}, rows)
        self.assertEqual(rows[0]["area"], "Indiranagar, Bengaluru")
        again = [{"res_id": "7", "name": "Milano", "area": ""}]
        _add_areas(M, {}, again)
        self.assertEqual((again[0]["area"], M.calls), ("Indiranagar, Bengaluru", 1))
        self.assertIn("Indiranagar", MarketRestaurant.objects.get(platform="zomato", res_id="7").info["address"])


class DishMatchingIceCream(SimpleTestCase):
    def test_a_one_kilo_tub_is_never_matched_with_a_named_flavour(self):
        from .market_export import _match
        tub = {"name": "Ice Cream (1Kg, 2 Flavours)", "veg": True}
        anjeer = {"name": "Anjeer Ice Cream", "veg": True}
        self.assertEqual(_match(anjeer, [tub])[0], None)
        self.assertEqual(_match(tub, [anjeer])[0], None)

    def test_the_same_flavour_still_matches(self):
        from .market_export import _match
        self.assertEqual(_match({"name": "Anjeer Ice Cream", "veg": True}, [{"name": "Anjeer Ice Cream (100 ml)", "veg": True}])[0]["name"], "Anjeer Ice Cream (100 ml)")


class OpenRestaurantRequest(SimpleTestCase):
    """The pieces of the app's 'tap a restaurant in search' request, built the way the app builds them."""

    def test_the_boost_field_matches_what_the_app_sent(self):
        from apps.competition.management.commands.inspect_zomato_similar import b64
        sent = b64({"boost_chain_ids": [20288973], "interstitial_res_name": "Frozen Fun - Gelato Ice Cream".replace(" ", "+"), "serviceability_reason_code": 2})
        self.assertEqual(sent, "eyJib29zdF9jaGFpbl9pZHMiOlsyMDI4ODk3M10sImludGVyc3RpdGlhbF9yZXNfbmFtZSI6IkZyb3plbitGdW4rLStHZWxhdG8rSWNlK0NyZWFtIiwic2VydmljZWFiaWxpdHlfcmVhc29uX2NvZGUiOjJ9")

    def test_the_delivery_filter_matches_what_the_app_sent(self):
        import json
        from apps.competition.management.commands.inspect_zomato_similar import b64
        self.assertEqual(b64([json.dumps({"context": "delivery"}, separators=(",", ":"))]), "WyJ7XCJjb250ZXh0XCI6XCJkZWxpdmVyeVwifSJd")

    def test_the_chain_id_comes_from_the_recent_search_hook(self):
        from apps.competition.management.commands.inspect_zomato_similar import chain_of
        card = {"secondary_click_actions": [{"type": "api_call_on_tap", "api_call_on_tap": {
            "url": "gateway/search/v1/recent_search", "postback_params": '{"city_id":"1","context":"delivery","entity_id":"122","entity_type":"chain","name":"Tandoor Affaire Since 1999"}'}}]}
        self.assertEqual(chain_of(card), "122")
        self.assertIsNone(chain_of({"secondary_click_actions": []}))
