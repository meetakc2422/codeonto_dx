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

    def test_not_for_clients(self):
        self.web.force_authenticate(get_user_model().objects.create_user("c", password="x"))
        self.assertEqual(self.web.get("/api/staff/reply-service").status_code, 403)
