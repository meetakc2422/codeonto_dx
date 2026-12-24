from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet

from .models import ReplyService


class ReplyServicePickerTests(TestCase):
    def setUp(self):
        ind = Industry.objects.first()
        a, b = Client.objects.create(name="Alpha"), Client.objects.create(name="Beta")
        burger = Brand.objects.create(client=a, name="Louis Burger", industry=ind)
        lulu = Brand.objects.create(client=b, name="Fat Lulu", industry=ind)
        for brand, area, res in ((burger, "Sector 59", "111"), (burger, "Khan Market", "222"), (lulu, "Sector 29", "333")):
            BrandOutlet.objects.create(brand=brand, outlet_name=area, area=area, city="Delhi", zomato=ZomatoOutlet.objects.create(res_id=res))
        BrandOutlet.objects.create(brand=lulu, outlet_name="No Zomato", area="Saket")  # not on Zomato: never offered
        ReplyService.objects.create(res_id="222", mode="ai")
        self.web = APIClient()

    def test_staff_get_outlets_to_pick_with_listed_ones_marked(self):
        self.web.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))
        d = self.web.get("/api/staff/reply-service").json()
        self.assertEqual([(o["client"], o["brand"], o["place"], o["res_id"], o["listed"]) for o in d["outlets"]],
                         [("Alpha", "Louis Burger", "Khan Market", "222", True), ("Alpha", "Louis Burger", "Sector 59", "111", False),
                          ("Beta", "Fat Lulu", "Sector 29", "333", False)])
        r = self.web.post("/api/staff/reply-service", {"res_ids": ["111", "333"], "mode": "ai", "max_per_day": 60, "hold_risky": True}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(set(ReplyService.objects.values_list("res_id", flat=True)), {"111", "222", "333"})
        self.assertEqual(ReplyService.objects.get(res_id="111").sign_off, "Warm regards,\nTeam {brand}")  # default when not sent
        self.web.post("/api/staff/reply-service", {"res_ids": ["333"], "mode": "ai", "sign_off": ""}, format="json")
        self.assertEqual(ReplyService.objects.get(res_id="333").sign_off, "")  # empty = no sign-off

    def test_contact_line_for_low_ratings_is_saved_tidied_and_cleared(self):
        self.web.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))
        r = self.web.post("/api/staff/reply-service", {"res_ids": ["222"], "mode": "ai", "low_rating_contact": "  Call us on 98100 00000\n or write to care@x.in "}, format="json")
        self.assertEqual(r.json()["saved"][0]["low_rating_contact"], "Call us on 98100 00000 or write to care@x.in")
        self.assertEqual(ReplyService.objects.get(res_id="222").low_rating_contact, "Call us on 98100 00000 or write to care@x.in")
        self.web.post("/api/staff/reply-service", {"res_ids": ["222"], "mode": "ai"}, format="json")
        self.assertEqual(ReplyService.objects.get(res_id="222").low_rating_contact, "")

    def test_not_for_clients(self):
        self.web.force_authenticate(get_user_model().objects.create_user("c", password="x"))
        self.assertEqual(self.web.get("/api/staff/reply-service").status_code, 403)


class SwiggyReplyServiceTests(TestCase):
    """The same staff page switches Swiggy outlets on, by Swiggy restaurant id, apart from Zomato's rows."""

    def setUp(self):
        from apps.outlets.models import SwiggyOutlet

        brand = Brand.objects.create(client=Client.objects.create(name="Alpha"), name="Louis Burger", industry=Industry.objects.first())
        BrandOutlet.objects.create(brand=brand, outlet_name="A", area="Sector 59", city="Delhi", zomato=ZomatoOutlet.objects.create(res_id="111"),
                                   swiggy=SwiggyOutlet.objects.create(swiggy_id="915278"))
        BrandOutlet.objects.create(brand=brand, outlet_name="B", area="Saket", zomato=ZomatoOutlet.objects.create(res_id="222"))  # not on Swiggy
        self.web = APIClient()
        self.web.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))

    def test_the_picker_offers_only_swiggy_mapped_outlets_by_their_swiggy_id(self):
        d = self.web.get("/api/staff/reply-service", {"platform": "swiggy"}).json()
        self.assertEqual([o["res_id"] for o in d["outlets"]], ["915278"])
        self.assertEqual(sorted(o["res_id"] for o in self.web.get("/api/staff/reply-service").json()["outlets"]), ["111", "222"])  # Zomato unchanged

    def test_switching_on_a_swiggy_outlet_makes_a_swiggy_row_only(self):
        r = self.web.post("/api/staff/reply-service", {"platform": "swiggy", "res_ids": ["915278"], "mode": "ai"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(list(ReplyService.objects.values_list("platform", "res_id", "mode")), [("swiggy", "915278", "ai")])
        self.assertEqual(self.web.get("/api/staff/reply-service").json()["rows"], [])  # not listed under Zomato
        self.assertEqual(len(self.web.get("/api/staff/reply-service", {"platform": "swiggy"}).json()["rows"]), 1)

    def test_a_zomato_id_is_not_accepted_as_a_swiggy_one(self):
        r = self.web.post("/api/staff/reply-service", {"platform": "swiggy", "res_ids": ["111"], "mode": "ai"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(ReplyService.objects.exists())
