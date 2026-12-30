"""EazyDiner offers next to District's: linking an outlet, reading it, keeping the last reading when a read fails."""

from datetime import timedelta
from io import BytesIO
from unittest import mock

import requests
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.alerts import slot_report
from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet

from . import eazydiner
from .models import EazyDinerOutlet

DATA = {"data": {"restaurant_details": {"name": "Chelvies Coffee"}, "offers": {
    "deals": [{"title": "25% Off On  Entire Bill.", "inventory": 6}, {"title": "", "inventory": 1}],
    "walk_in_offers": [{"title": "Flat ₹300 Off on ₹3699", "inventory": None}], "payment_offers": {"data": [{"name": "Bank"}]}}}}
LINK = "https://www.eazydiner.com/delhi-ncr/chelvies-coffee-connaught-place-694373"


def answer(data=DATA, status=200):
    r = requests.Response()
    r.status_code = status
    r.json = lambda: data
    return r


class EazyDinerTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(client=Client.objects.create(name="C"), name="Chelvies", industry=Industry.objects.first())
        self.outlet = self.make("CP", "1")
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        self.url = f"/api/brands/{self.brand.id}/dining/eazydiner"

    def make(self, area, rid):
        return BrandOutlet.objects.create(brand=self.brand, outlet_name=area, area=area, zomato=ZomatoOutlet.objects.create(pk=rid, is_dining=True))

    def link(self, url=LINK, outlet=None):
        return self.api.post(self.url, {"outlet_id": (outlet or self.outlet).id, "url": url}, format="json")

    def test_only_a_restaurants_page_is_accepted(self):
        self.assertEqual(eazydiner.code_of(LINK + "?x=1"), "delhi-ncr/chelvies-coffee-connaught-place-694373")
        for bad in ("https://evil.com/delhi-ncr/a-694373", "https://www.eazydiner.com/delhi-ncr/restaurants", "https://www.eazydiner.com/../x-694373", "https://www.eazydiner.com.evil.com/a/b-694373"):
            self.assertIsNone(eazydiner.code_of(bad), bad)
        self.assertEqual(self.link("https://evil.com/a/b-123").status_code, 400)

    @mock.patch.object(eazydiner.requests, "get")
    def test_linking_reads_at_once_and_shows_on_the_page_the_excel_and_the_report(self, get):
        get.return_value = answer()
        got = self.link().json()["eazydiner"]
        self.assertEqual((got["name"], got["offers"]), ("Chelvies Coffee", [{"kind": "booking", "title": "25% Off On Entire Bill.", "left": 6}, {"kind": "walkin", "title": "Flat ₹300 Off on ₹3699", "left": None}]))
        self.assertNotIn("Authorization", get.call_args.kwargs["headers"])
        self.assertEqual(self.api.get(f"/api/brands/{self.brand.id}/dining").json()["outlets"][0]["eazydiner"]["name"], "Chelvies Coffee")
        for app, sheets in (("", ["Past days", "Upcoming offers", "EazyDiner offers"]), ("district", ["Past days", "Upcoming offers"]), ("eazydiner", ["EazyDiner offers"])):
            r = self.api.get(f"/api/brands/{self.brand.id}/dining/export", {"platform": app})
            self.assertEqual(load_workbook(BytesIO(r.content)).sheetnames, sheets)
        c = slot_report.compose(timezone.now(), (self.brand.id,))
        self.assertEqual(eazydiner.titles(c["rows"][0]["eazy"], "booking"), ["25% Off On Entire Bill. (6 left)"])
        self.assertTrue(slot_report.build_pdf(c).startswith(b"%PDF"))
        self.assertIsNone(slot_report.compose(timezone.now() + timedelta(hours=4), (self.brand.id,))["rows"][0]["eazy"])  # too old to quote
        self.assertIsNone(self.link("").json()["eazydiner"])
        self.assertFalse(EazyDinerOutlet.objects.exists())

    @mock.patch.object(eazydiner.requests, "get")
    def test_a_failed_reading_keeps_the_offers_but_a_new_link_does_not(self, get):
        get.return_value = answer()
        self.link()
        get.return_value = answer(status=403)
        got = self.link().json()["eazydiner"]
        self.assertEqual((got["error"], len(got["offers"])), ("EazyDiner answered 403", 2))
        get.return_value = answer({"data": []})
        got = self.link(LINK.replace("694373", "999999")).json()["eazydiner"]
        self.assertEqual((got["error"], got["offers"], got["read_at"]), ("EazyDiner has no restaurant at this link", [], None))
        get.side_effect = requests.ConnectionError()
        self.assertIn("could not be read", self.link().json()["eazydiner"]["error"])

    @mock.patch.object(eazydiner.time, "sleep")
    @mock.patch.object(eazydiner.requests, "get")
    def test_each_outlet_is_read_every_15_minutes_a_third_at_a_time(self, get, sleep):
        get.return_value = answer()
        for i in range(10):
            EazyDinerOutlet.objects.create(outlet=self.make(f"P{i}", str(10 + i)), code=f"delhi-ncr/p-{100 + i}")
        eazydiner.run()
        self.assertEqual(get.call_count, 8)
        eazydiner.run()
        eazydiner.run()
        self.assertEqual(get.call_count, 10)
        eazydiner.run(timezone.now() + timedelta(minutes=10))
        self.assertEqual(get.call_count, 10)
        eazydiner.run(timezone.now() + timedelta(minutes=15))
        self.assertEqual(get.call_count, 18)
        for i in range(35):
            EazyDinerOutlet.objects.create(outlet=self.make(f"Q{i}", str(100 + i)), code=f"delhi-ncr/q-{200 + i}")
        eazydiner.run()
        self.assertEqual(get.call_count, 34)  # 45 linked: 16 a run, and the ones never read go first
        self.assertEqual(EazyDinerOutlet.objects.filter(tried_at=None).count(), 19)

    @mock.patch.object(eazydiner.time, "sleep")
    @mock.patch.object(eazydiner.requests, "get")
    def test_it_stops_when_eazydiner_keeps_refusing(self, get, sleep):
        get.return_value = answer(status=403)
        for i in range(6):
            EazyDinerOutlet.objects.create(outlet=self.make(f"P{i}", str(10 + i)), code=f"delhi-ncr/p-{100 + i}")
        self.assertIn("stopped for now", eazydiner.run()[-1])
        self.assertEqual(get.call_count, 3)

    def test_staff_only(self):
        self.api.force_authenticate(get_user_model().objects.create_user("owner", password="x"))
        self.assertIn(self.link().status_code, (403, 404))
