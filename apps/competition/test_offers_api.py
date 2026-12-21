from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from .models import ExpectedOffer, OfferChange, MenuWatch, OutletOffers, PartnerOffer

User = get_user_model()


class DiscountsApi(TestCase):
    def setUp(self):
        client = Client.objects.create(name="Acme")
        self.outlet = BrandOutlet.objects.create(brand=Brand.objects.create(client=client, name="Kendo", industry=Industry.objects.first()), outlet_name="Sector 29")
        self.staff, self.other = User.objects.create_user("s", password="x", is_staff=True), User.objects.create_user("o", password="x")
        OutletOffers.objects.create(outlet=self.outlet, platform="zomato", res_id="1", checked_at=timezone.now(),
                                    offers=[{"text": "Flat ₹100 OFF", "code": "SAVE100"}])

    def api(self, user):
        c = APIClient()
        c.force_login(user)
        return c

    def test_only_picked_restaurants_are_listed_once_some_are_picked(self):
        other = BrandOutlet.objects.create(brand=self.outlet.brand, outlet_name="Sector 50")
        OutletOffers.objects.create(outlet=other, platform="zomato", res_id="2", checked_at=timezone.now(), offers=[])
        listed = lambda: {r["outlet_id"] for r in self.api(self.staff).get("/api/staff/discounts").json()["rows"]}
        self.assertEqual(listed(), {self.outlet.id, other.id})
        MenuWatch.objects.create(outlet=other)
        self.assertEqual(listed(), {other.id})
        d = self.api(self.staff).get("/api/staff/discounts").json()
        self.assertEqual([[o["id"] for o in b["outlets"]] for b in d["brands"]], [[other.id]])
        self.api(self.staff).post("/api/staff/discounts/bulk", {"brand_id": self.outlet.brand_id, "platforms": ["zomato"], "coupons": ["SAVE1"], "mode": "add"}, format="json")
        self.assertEqual(set(ExpectedOffer.objects.values_list("outlet_id", flat=True)), {other.id})

    def test_staff_only(self):
        self.assertEqual(self.api(self.other).get("/api/staff/discounts").status_code, 403)
        self.assertEqual(self.api(self.staff).get("/api/staff/discounts").status_code, 200)

    def test_missing_expected_is_flagged_and_running_one_is_not(self):
        a = self.api(self.staff)
        self.assertEqual(a.post("/api/staff/discounts", {"outlet_id": self.outlet.id, "platform": "zomato", "from_running": True}, format="json").json()["added"], 1)
        a.post("/api/staff/discounts", {"outlet_id": self.outlet.id, "platform": "zomato", "code": "welcome50"}, format="json")
        d = a.get("/api/staff/discounts").json()
        row = next(r for r in d["rows"] if r["platform"] == "zomato")
        self.assertEqual(row["missing"], 1)
        self.assertEqual([e["code"] for e in row["expected"] if e["missing"]], ["welcome50"])
        self.assertEqual(d["summary"]["missing"], 1)

    def test_bank_and_card_offers_are_left_out(self):
        OutletOffers.objects.filter(outlet=self.outlet).update(offers=[
            {"text": "Flat ₹100 OFF", "code": "SAVE100"}, {"text": "20% OFF UPTO ₹125", "code": "BOBDC125"}, {"text": "10% off with HDFC Bank cards", "code": ""}])
        ExpectedOffer.objects.create(outlet=self.outlet, platform="zomato", key="BOBDC125", code="BOBDC125", text="20% OFF")
        OfferChange.objects.create(outlet=self.outlet, platform="zomato", kind="removed", code="VISAPLATINUMCC", text="10% OFF", seen_at=timezone.now())
        d = self.api(self.staff).get("/api/staff/discounts").json()
        row = next(r for r in d["rows"] if r["platform"] == "zomato")
        self.assertEqual([x["code"] for x in row["offers"]], ["SAVE100"])
        self.assertEqual(row["expected"], [])
        self.assertEqual(row["missing"], 0)
        self.assertEqual(d["changes"], [])

    def test_a_partner_discount_not_on_the_menu_page_is_marked_but_not_counted_as_missing(self):
        PartnerOffer.objects.create(outlet=self.outlet, platform="zomato", subscription_id="a", tag="SAVE100", discount_pct=10, showing=True)
        PartnerOffer.objects.create(outlet=self.outlet, platform="zomato", subscription_id="b", tag="SWIGGYIT", discount_pct=60, showing=False)
        PartnerOffer.objects.create(outlet=self.outlet, platform="zomato", subscription_id="c", tag="LATER", discount_pct=20)  # not judged: not on now
        d = self.api(self.staff).get("/api/staff/discounts").json()
        row = next(r for r in d["rows"] if r["platform"] == "zomato")
        self.assertEqual({p["tag"]: p["showing"] for p in row["partner"]}, {"SAVE100": True, "SWIGGYIT": False, "LATER": None})
        self.assertEqual((row["missing"], d["summary"]["missing"]), (0, 0))  # information only: the menu page shows just a few offers

    def test_each_row_carries_the_platform_id_of_the_listing(self):
        row = next(r for r in self.api(self.staff).get("/api/staff/discounts").json()["rows"] if r["platform"] == "zomato")
        self.assertEqual(row["res_id"], "1")  # the listing the collector read (OutletOffers.res_id), when the outlet has no id of its own

    def test_discounts_set_on_the_partner_dashboard_are_listed_with_the_outlet(self):
        PartnerOffer.objects.create(outlet=self.outlet, platform="zomato", subscription_id="s1", tag="FEAST", discount_pct=70, discount_cap=130, min_order=179)
        PartnerOffer.objects.create(outlet=self.outlet, platform="zomato", subscription_id="s2", discount_pct=10, is_active=False)  # ended: not shown
        PartnerOffer.objects.create(outlet=self.outlet, platform="zomato", subscription_id="s3", discount_pct=15000, discount_cap=0, min_order=399)
        row = next(r for r in self.api(self.staff).get("/api/staff/discounts").json()["rows"] if r["platform"] == "zomato")
        self.assertEqual([p["text"] for p in row["partner"]], ["70% OFF up to ₹130 above ₹179", "Flat ₹150 off above ₹399"])

    def test_switching_off_stops_it_counting_as_missing(self):
        e = ExpectedOffer.objects.create(outlet=self.outlet, platform="zomato", key="WELCOME50", code="WELCOME50")
        self.assertEqual(self.api(self.staff).post(f"/api/staff/discounts/expected/{e.id}", {"is_active": False}, format="json").status_code, 200)
        row = next(r for r in self.api(self.staff).get("/api/staff/discounts").json()["rows"] if r["platform"] == "zomato")
        self.assertEqual(row["missing"], 0)

    def test_one_brand_shows_only_its_own_outlets_and_changes(self):
        other = BrandOutlet.objects.create(brand=Brand.objects.create(client=self.outlet.brand.client, name="Other", industry=self.outlet.brand.industry),
                                           outlet_name="Elsewhere")
        OutletOffers.objects.create(outlet=other, platform="zomato", res_id="2", checked_at=timezone.now(), offers=[])
        for o in (self.outlet, other):
            OfferChange.objects.create(outlet=o, platform="zomato", kind="added", code=f"C{o.id}", seen_at=timezone.now())
        d = self.api(self.staff).get(f"/api/staff/discounts?brand={self.outlet.brand_id}").json()
        self.assertEqual(({r["outlet_id"] for r in d["rows"]}, [c["code"] for c in d["changes"]]), ({self.outlet.id}, [f"C{self.outlet.id}"]))
        self.assertEqual(len(self.api(self.staff).get("/api/staff/discounts").json()["changes"]), 2)

    def test_coupons_are_set_for_every_outlet_of_a_brand_at_once(self):
        second = BrandOutlet.objects.create(brand=self.outlet.brand, outlet_name="Second")
        OutletOffers.objects.create(outlet=second, platform="swiggy", res_id="3", checked_at=timezone.now(), offers=[])
        send = lambda mode, coupons, **kw: self.api(self.staff).post("/api/staff/discounts/bulk", {
            "brand_id": self.outlet.brand_id, "platforms": ["zomato", "swiggy"], "coupons": coupons, "mode": mode, **kw}, format="json").json()
        codes = lambda: sorted(ExpectedOffer.objects.values_list("key", flat=True))
        got = send("add", ["welcome50", "Items starting at 99", "welcome50"])
        self.assertEqual((got["listings"], got["added"]), (2, 4))  # each outlet only on the app it is on
        self.assertEqual(send("replace", ["NEW10"]), {"listings": 2, "added": 2, "removed": 4})
        self.assertEqual(send("remove", ["new10"], outlet_id=second.id)["removed"], 1)
        self.assertEqual(codes(), ["NEW10"])
        self.assertEqual(self.api(self.other).post("/api/staff/discounts/bulk", {}, format="json").status_code, 403)

    def test_a_percentage_means_any_offer_of_that_size(self):
        OutletOffers.objects.update(offers=[{"text": "50% OFF up to ₹100", "code": "ABC"}, {"text": "150% OFF", "code": ""}])
        self.api(self.staff).post("/api/staff/discounts/bulk", {"outlet_id": self.outlet.id, "platforms": ["zomato"], "coupons": ["50% off", "70%", "50% OFF up to ₹100", "50% OFF up to ₹200"], "mode": "add"}, format="json")
        row = self.api(self.staff).get("/api/staff/discounts").json()["rows"][0]
        self.assertEqual({e["code"] or e["text"]: e["missing"] for e in row["expected"]},
                         {"50%": False, "70%": True, "50% OFF up to ₹100": False, "50% OFF up to ₹200": True})  # a full line also pins the cap

    def test_changes_are_listed(self):
        OfferChange.objects.create(outlet=self.outlet, platform="zomato", kind="removed", code="SAVE100", seen_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.api(self.staff).get("/api/staff/discounts").json()["changes"][0]["code"], "SAVE100")
