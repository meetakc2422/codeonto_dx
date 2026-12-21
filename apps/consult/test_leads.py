from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from apps.competition.models import MarketRestaurant
from apps.competition.zomato import ZomatoAppError
from apps.consult import leads_api, pitch
from apps.consult.tests import Base

URL = "/api/staff/consultations/leads"
SPOT = {"lat": 28.5, "lng": 77.2, "city_id": 1}


def menu_of(res_id, addon=False, dishes=12, orders="2.5K+"):
    items = [{"id": f"{res_id}-{i}", "name": f"Dish {i}", "has_photo": False, "desc": "", "addon": addon, "price": 200, "tags": [], "section": "S", "category": "S", "in_stock": True, "veg": True, "reorder_score": None, "popularity": None} for i in range(dishes)]
    return {"name": f"R{res_id}", "rating": 4.1, "votes": "", "offers": [], "combos": [], "items": items, "info": {"orders_12m": orders}}


class OrdersTests(SimpleTestCase):
    def test_the_rounded_totals_sort_as_numbers(self):
        self.assertEqual([leads_api.orders_number(x) for x in ("43K+", "1.2 lakh+", "900+", "")], [43000, 120000, 900, 0])


class LeadApiTests(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("boss", password="x", is_staff=True))
        for name, value in (("configured", lambda: True), ("menu", lambda spot, res_id: menu_of(res_id))):
            p = patch.object(leads_api.MARKETS["zomato"], name, staticmethod(value))
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(leads_api.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def test_menus_are_read_a_few_at_a_time_and_flagged(self):
        got = self.api.post(URL, {"spot": SPOT, "res_ids": [str(i) for i in range(1, 8)]}, format="json").data
        self.assertEqual((len(got["rows"]), got["left"]), (leads_api.READS, ["6", "7"]))
        row = got["rows"][0]
        self.assertEqual((row["flag"], row["orders"], row["gaps"][0]), ("weak", 2500, "12 without add-ons"))
        self.assertEqual(MarketRestaurant.objects.count(), leads_api.READS)

    def test_a_short_menu_is_not_judged(self):
        with patch.object(leads_api.MARKETS["zomato"], "menu", staticmethod(lambda spot, res_id: menu_of(res_id, dishes=3))):
            got = self.api.post(URL, {"spot": SPOT, "res_ids": ["9"]}, format="json").data
        self.assertIsNone(got["rows"][0]["flag"])

    def test_a_block_stops_the_batch(self):
        def blocked(spot, res_id):
            raise ZomatoAppError("Zomato blocked this server's IP (403 Access Denied).")
        with patch.object(leads_api.MARKETS["zomato"], "menu", staticmethod(blocked)):
            res = self.api.post(URL, {"spot": SPOT, "res_ids": ["1", "2"]}, format="json")
        self.assertGreaterEqual(res.status_code, 400)

    def test_only_staff(self):
        self.api.force_authenticate(get_user_model().objects.create_user("owner", password="x"))
        self.assertEqual(self.api.post(URL, {"spot": SPOT, "res_ids": ["1"]}, format="json").status_code, 403)


PITCH = "/api/staff/consultations/pitch"


class PitchApiTests(LeadApiTests):
    # the parent's tests run once, above
    test_menus_are_read_a_few_at_a_time_and_flagged = test_a_short_menu_is_not_judged = test_a_block_stops_the_batch = test_only_staff = None

    def read(self):
        self.api.post(URL, {"spot": SPOT, "res_ids": ["1", "2", "3"]}, format="json")

    def ask(self, **data):
        info = {"cuisines": ["Biryani"], "cost_text": "₹400 for two", "address": "Plot 1 <Main> & Co"}
        with patch.object(leads_api.MARKETS["zomato"], "profile", staticmethod(lambda spot, res_id: info)):
            return self.api.post(PITCH, {"spot": SPOT, "res_id": "1", "rivals": ["2", "3"], **data}, format="json")

    def test_a_pdf_is_made_from_the_menus_already_read(self):
        self.read()
        res = self.ask()
        self.assertEqual((res.status_code, res["Content-Type"], res.content[:4]), (200, "application/pdf", b"%PDF"))
        self.assertIn("R1-SocialSpork.pdf", res["Content-Disposition"])

    def test_unread_menus_and_no_rivals_are_refused(self):
        self.assertEqual(self.ask().status_code, 400)
        self.read()
        self.assertEqual(self.ask(rivals=["1"]).status_code, 400)

    def test_the_report_never_says_score_or_needs_work(self):
        self.read()
        said = []
        real = pitch.Paragraph
        with patch.object(pitch, "Paragraph", lambda text, style: said.append(text) or real(text, style)):
            self.ask()
        text = " ".join(said).lower()
        self.assertIn("gaps on your menu", text)
        self.assertNotIn("score", text)
        self.assertNotIn("needs work", text)
