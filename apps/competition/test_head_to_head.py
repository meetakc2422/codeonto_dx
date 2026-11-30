from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from . import head_to_head
from .models import MarketRestaurant


def item(i, name, price, veg=False, photo=True, desc="A long enough description for this dish", cat="Mains", stock=True):
    return {"id": i, "name": name, "section": cat, "category": cat, "price": price, "offer_price": None, "offer_text": "", "min_price": price, "max_price": price,
            "veg": veg, "tags": [], "reorder_score": None, "popularity": 0.5, "in_stock": stock, "has_photo": photo, "image": "", "desc": desc, "alias": ""}


US = [item(1, "Butter Chicken", 400), item(2, "Chicken Biryani", 350), item(3, "Paneer Tikka", 300, veg=True), item(4, "Dal Makhani", 250, veg=True),
      item(5, "Mutton Seekh Kebab", 450, photo=False, desc="")]
THEM = [item(11, "Butter Chicken", 360), item(12, "Chicken Biryani", 390), item(13, "Paneer Tikka", 280, veg=True), item(14, "Dal Makhani", 250, veg=True),
        item(15, "Tandoori Platter", 700)]


def rest(res_id, name, items, rating, offers=(), cost="₹650 for one"):
    return MarketRestaurant(platform="zomato", res_id=res_id, name=name, rating=rating, votes="1K+", items=items, offers=[{"text": t, "code": ""} for t in offers],
                            info={"cost_text": cost, "cuisines": ["North Indian"]})


class Build(TestCase):
    def setUp(self):
        self.us = rest("1", "Tandoor", US, 4.0, offers=["Flat 10% off"])
        self.them = rest("2", "Rival", THEM, 4.4, offers=["30% OFF up to ₹50", "Free delivery"], cost="₹500 for one")

    def built(self):
        return head_to_head.build(self.us, head_to_head._insights(self.us), self.them, head_to_head._insights(self.them))

    def test_matching_dishes_are_paired_with_the_price_gap(self):
        d = self.built()
        by = {p["dish"]: p for p in d["pairs"]}
        self.assertEqual(by["Butter Chicken"]["diff"], -40)    # they are cheaper
        self.assertEqual(by["Chicken Biryani"]["diff"], 40)    # they are pricier
        self.assertEqual(by["Dal Makhani"]["diff"], 0)
        self.assertNotIn("Mutton Seekh Kebab", by)             # nothing like it on their menu
        self.assertEqual(d["pair_count"], 4)
        self.assertEqual(d["pairs"][0]["dish"], "Butter Chicken")  # biggest gaps first (ties by order)

    def test_the_two_sides_carry_the_key_figures(self):
        d = self.built()
        self.assertEqual((d["us"]["rating"], d["them"]["rating"]), (4.0, 4.4))
        self.assertEqual((d["us"]["items"], d["them"]["items"]), (5, 5))
        self.assertEqual(d["them"]["cost"], 500)
        self.assertEqual(d["us"]["photo_pct"], 80)
        self.assertEqual(d["them"]["offers"], 2)
        self.assertEqual(d["them"]["offer_list"][0], "30% OFF up to ₹50")

    def test_the_verdict_says_who_is_ahead_from_our_side(self):
        texts = [x["text"] for x in self.built()["verdict"]]
        self.assertTrue(any("cheaper on 2 and pricier on 1" in t for t in texts))
        rating = next(x for x in self.built()["verdict"] if "rating" in x["text"])
        self.assertEqual(rating["tone"], "bad")  # their rating is higher than ours

    def test_the_menu_mix_counts_dish_types_for_both(self):
        mix = self.built()["mix"]
        self.assertTrue(mix and all({"type", "ours", "theirs"} <= set(m) for m in mix))
        self.assertEqual(sum(m["ours"] for m in mix), 5)


class HeadToHeadEndpoint(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Us", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Main", city="Delhi")
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def get(self, rows):
        c = APIClient()
        c.force_authenticate(self.user)
        with mock.patch.object(head_to_head, "_restaurants", return_value=rows):
            return c.get(f"/api/brands/{self.brand.id}/competition/{self.outlet.id}/zomato/restaurants/2/head-to-head")

    def test_it_returns_the_comparison(self):
        us, them = rest("1", "Tandoor", US, 4.0), rest("2", "Rival", THEM, 4.4)
        r = self.get([("Tandoor", us, True), ("Rival", them, False)])
        self.assertEqual(r.status_code, 200)
        self.assertEqual({"us", "them", "pairs", "pair_count", "mix", "verdict"}, set(r.json()))

    def test_it_says_so_when_we_do_not_know_which_restaurant_is_ours(self):
        r = self.get([("Rival", rest("2", "Rival", THEM, 4.4), False)])
        self.assertEqual(r.status_code, 404)
        self.assertIn("This is us", r.json()["detail"])

    def test_it_says_so_when_their_menu_was_never_read(self):
        r = self.get([("Tandoor", rest("1", "Tandoor", US, 4.0), True), ("Rival", rest("2", "Rival", [], 4.4), False)])
        self.assertEqual(r.status_code, 404)


class HeadToHeadMany(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Us", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Main", city="Delhi")
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def get(self, rows, ids="2,3"):
        c = APIClient()
        c.force_authenticate(self.user)
        with mock.patch.object(head_to_head, "_restaurants", return_value=rows):
            return c.get(f"/api/brands/{self.brand.id}/competition/{self.outlet.id}/zomato/head-to-head", {"res_ids": ids})

    def test_several_competitors_come_back_together(self):
        us = rest("1", "Tandoor", US, 4.0)
        r = self.get([("Tandoor", us, True), ("A", rest("2", "Rival A", THEM, 4.4), False), ("B", rest("3", "Rival B", THEM, 3.8), False)])
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["us"]["name"], "Tandoor")
        self.assertEqual([x["them"]["name"] for x in d["rivals"]], ["Rival A", "Rival B"])
        self.assertTrue(all("pairs" in x and "verdict" in x and "us" not in x for x in d["rivals"]))
        self.assertEqual(d["skipped"], [])

    def test_a_competitor_whose_menu_was_never_read_is_skipped_and_named(self):
        r = self.get([("Tandoor", rest("1", "Tandoor", US, 4.0), True), ("A", rest("2", "Rival A", THEM, 4.4), False), ("B", rest("3", "Rival B", [], 3.8), False)])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["skipped"], ["Rival B"])
        self.assertEqual(len(r.json()["rivals"]), 1)

    def test_nothing_picked_or_nothing_readable_is_a_plain_message(self):
        self.assertEqual(self.get([], ids="").status_code, 400)
        self.assertEqual(self.get([("Tandoor", rest("1", "Tandoor", US, 4.0), True), ("B", rest("3", "Rival B", [], 3.8), False)]).status_code, 404)

    def test_no_known_restaurant_of_ours_is_a_plain_message(self):
        r = self.get([("A", rest("2", "Rival A", THEM, 4.4), False)])
        self.assertEqual(r.status_code, 404)
        self.assertIn("This is us", r.json()["detail"])


class Hygiene(SimpleTestCase):
    def test_variants_judged_on_common_dishes_only(self):
        from .head_to_head import apply_variants
        dishes_ = ["A", "B", "C", "D"]
        var = lambda them: [{"dish": d, "ours": d in ("A", "B"), "theirs": t} for d, t in zip(dishes_, them)]
        side = lambda: {"photo_pct": 60, "desc_pct": 60, "hygiene": {"duplicates": 0}}
        us = side()
        b1 = {"them": side(), "_var": var([True, True, True, True]), "verdict": []}
        b2 = {"them": side(), "_var": var([True, False, False, False])[:3] , "verdict": []}  # only A, B, C in common with b1
        apply_variants(us, [b1, b2])
        self.assertEqual(us["hygiene"]["common_dishes"], 3)
        self.assertEqual(us["hygiene"]["variant_pct"], 67)
        self.assertEqual(b1["them"]["hygiene"]["variant_pct"], 100)
        self.assertEqual(b2["them"]["hygiene"]["variant_pct"], 33)
        self.assertEqual(b1["them"]["hygiene"]["score"], round(60 * .5 + 60 * .25 + 100 * .25))
        self.assertTrue(any("hygiene" in v["text"] for v in b1["verdict"]))

    def test_too_few_common_dishes_leaves_variants_out(self):
        from .head_to_head import apply_variants
        us = {"photo_pct": 50, "desc_pct": 100, "hygiene": {"duplicates": 0}}
        b = {"them": {"photo_pct": 50, "desc_pct": 100, "hygiene": {"duplicates": 0}}, "_var": [{"dish": "A", "ours": True, "theirs": False}], "verdict": []}
        apply_variants(us, [b])
        self.assertIsNone(us["hygiene"]["variant_pct"])
        self.assertEqual(us["hygiene"]["score"], 67)  # photos 50 and descriptions 100, weighted 2:1

    def test_hygiene_counts_repeats(self):
        from .head_to_head import _hygiene
        h = _hygiene([{"name": "A"}, {"name": "a"}, {"name": "B"}], {"no_photo": ["A"], "no_desc": []})
        self.assertEqual(h["duplicates"], 1)
        self.assertEqual(_hygiene([], {}), {})
