"""Dining slots on WhatsApp several times a day (slot_report.py)."""

import tempfile
from datetime import date, datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.metrics.models import DiningOfferSnapshot as Offer
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet

from . import internal_reports as ir, slot_report as sr
from .models import InternalReport, InternalReportRecipient
from .notify import IST

DAY = date(2026, 12, 24)


def at(h, m=0):
    return datetime(2026, 12, 24, h, m, tzinfo=IST)


@override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp())
class SlotReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ind = Industry.objects.first()
        make = lambda brand, area, rid: BrandOutlet.objects.create(brand=brand, outlet_name=area, area=area, zomato=ZomatoOutlet.objects.create(pk=rid, is_dining=True))
        cls.coffee = Brand.objects.create(client=Client.objects.create(name="Coffee Co"), name="Coffee", industry=ind)
        cls.other = Brand.objects.create(client=Client.objects.create(name="Other Co"), name="Other", industry=ind)
        demo = Brand.objects.create(client=Client.objects.create(name="Demo", is_demo=True), name="Demo", industry=ind)
        cls.a, cls.b, cls.c, cls.d = make(cls.coffee, "Civil Lines", "1"), make(cls.coffee, "Indiranagar", "2"), make(cls.other, "Mall", "3"), make(demo, "D", "4")
        ir.reports()
        cls.report = InternalReport.objects.get(slug=sr.SLUG)
        cls.person = InternalReportRecipient.objects.create(report=cls.report, name="Akash", phone="919800000001")
        cls.person.brands.set([cls.coffee])

    def read(self, rid, when, lunch=None, dinner=None, day=DAY, offer="FLAT 10% OFF"):
        for meal, left in (("Lunch", lunch), ("Dinner", dinner)):
            if left is not None:
                Offer.objects.create(res_id=rid, taken_at=when, for_date=day, meal_time=meal, offer=offer, slots_left=left)

    def both(self, when):
        self.read("1", at(10), 20, 20)
        self.read("1", when, 18, 15)
        self.read("2", at(10), 30, 30)
        self.read("2", when, 30, 26)

    def on(self):
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)

    def test_left_and_booked_per_outlet_and_in_total(self):
        self.both(at(14, 55))
        self.read("1", at(14, 55), 99, day=DAY + timedelta(1))  # tomorrow's slots are not today's
        Offer.objects.create(res_id="1", taken_at=at(14, 55), for_date=DAY, meal_time="Lunch", offer="FLAT 5% OFF", slots_left=None)  # no booking needed
        p = sr.compose(at(15), (self.coffee.id,))["params"]
        self.assertEqual(p[:3], ["Coffee, 24 Dec, 2:55 pm", "48 slots left, 2 booked, 2 outlets open", "41 slots left, 9 booked, 2 outlets open"])
        self.assertIn("Civil Lines: lunch 18 left, 2 booked; dinner 15 left, 5 booked", p[3])

    def test_a_meal_that_is_over_is_closed_and_keeps_its_bookings(self):
        self.read("1", at(14), 20, 20)
        self.read("1", at(17), 12, 20)
        self.read("1", at(19, 50), None, 11)
        p = sr.compose(at(20), (self.coffee.id,))["params"]
        self.assertEqual(p[1:3], ["0 slots left, 8 booked, no outlets open", "11 slots left, 9 booked, 1 outlet open"])
        self.assertIn("Not read lately, so not counted: Indiranagar", p[3])

    def test_an_offer_that_went_today_is_0_and_one_that_went_before_today_is_not_shown(self):
        self.read("1", at(10) - timedelta(2), 20, 20)  # seen two days ago for today: lunch was removed since, with nothing booked
        self.read("1", at(10), None, 20)
        self.read("1", at(14, 55), 5, 5, day=DAY + timedelta(1))
        self.read("2", at(10) - timedelta(2), 20)  # lunch went before today too, but 7 are booked
        self.read("2", at(10) - timedelta(1), 13)
        self.read("2", at(14, 55), None, 12)
        a, b = sr.outlets_now(at(15), (self.coffee.id,))
        self.assertEqual({k: (m["left"], m["booked"], m["open"]) for k, m in a["meals"].items()}, {"Dinner": (0, 0, False)})
        self.assertEqual({k: (m["left"], m["booked"], m["open"]) for k, m in b["meals"].items()}, {"Lunch": (0, 7, False), "Dinner": (12, 0, True)})
        c = sr.compose(at(15), (self.coffee.id,))
        self.assertEqual(c["params"][1:3], ["0 slots left, 7 booked, no outlets open", "12 slots left, 0 booked, 1 outlet open"])
        self.assertTrue(sr.build_pdf(c).startswith(b"%PDF"))

    def test_walk_in_offers_show_with_or_without_a_slot_count(self):
        walk = lambda rid, when, left: Offer.objects.create(res_id=rid, taken_at=when, for_date=DAY, meal_time="Lunch", offer="FLAT 10% OFF", window="No booking required", slots_left=left)
        walk("1", at(10), 40)  # counted in the morning, still on without a count
        walk("1", at(14, 55), None)
        walk("2", at(10), 40)
        walk("2", at(14, 55), 38)
        self.read("2", at(14, 55), None, 12)
        Offer.objects.create(res_id="3", taken_at=at(14, 55), for_date=DAY, meal_time="Dinner", offer="FLAT 20% OFF", window="From 6:00 PM, today")
        c = sr.compose(at(15), (self.coffee.id, self.other.id))
        self.assertEqual(c["params"][1:3], ["no booking offers today", "12 slots left, 0 booked, 2 outlets open"])
        for part in ("Walk-in offers at 2 outlets", "Civil Lines: walk-in FLAT 10% OFF ·", "walk-in FLAT 10% OFF (38 left, 2 booked)", "Mall: dinner open"):
            self.assertIn(part, c["params"][3])
        self.assertTrue(sr.build_pdf(c).startswith(b"%PDF"))

    def test_all_brands_leaves_out_the_demo_client(self):
        for rid in "1234":
            self.read(rid, at(14, 55), 10, 10)
        self.assertEqual(sr.compose(at(15))["params"][1], "30 slots left, 0 booked, 3 outlets open")

    def test_a_long_list_becomes_the_fullest_outlets(self):
        for i in range(20):
            BrandOutlet.objects.create(brand=self.coffee, outlet_name=f"Place {i}", area=f"Place number {i}", zomato=ZomatoOutlet.objects.create(pk=str(100 + i), is_dining=True))
            self.read(str(100 + i), at(14, 55), 10 + i, 50)
        d = sr.compose(at(15), (self.coffee.id,))["params"][3]
        self.assertTrue(d.startswith("Fewest slots left: Place number 0 lunch 10, Place number 1 lunch 11"), d)
        self.assertLess(len(d), 1000)

    @patch.object(sr, "_whatsapp", return_value=None)
    def test_goes_out_once_at_each_time_and_only_when_on(self, send):
        self.both(at(11, 55))
        self.assertEqual(sr.run(at(12, 1)), [])
        self.on()
        self.assertEqual(sr.run(at(11, 59)), [])
        sr.run(at(12, 1))
        sr.run(at(12, 6))
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args[0][1], "dining_slots_update")
        self.assertIn("/r/", send.call_args[0][2][4])
        self.assertEqual(sr.run(at(13)), [])
        self.both(at(14, 58))
        sr.run(at(15, 1))
        self.assertEqual(send.call_count, 2)
        self.assertEqual(set(self.report.sends.values_list("slot", flat=True)), {"12:00", "15:00"})

    @patch.object(sr, "_whatsapp", return_value=None)
    def test_waits_for_old_readings_then_says_which_and_never_quotes_only_old_ones(self, send):
        self.on()
        self.read("1", at(11, 55), 18, 18)
        self.read("2", at(9), 30, 30)
        self.assertIn("waiting", sr.run(at(12, 5))[0])
        sr.run(at(12, 21))
        self.assertIn("Not read lately, so not counted: Indiranagar", send.call_args[0][2][3])
        send.reset_mock()
        sr.run(at(18, 25))
        sr.run(at(18, 30))
        send.assert_not_called()
        self.assertEqual(self.report.sends.filter(slot="18:00", status="failed").count(), 1)

    @patch.object(sr, "_whatsapp", return_value="HTTP 400")
    def test_a_refused_message_is_tried_three_times(self, send):
        self.on()
        self.both(at(11, 55))
        for m in range(0, 30, 5):
            sr.run(at(12, m))
        self.assertEqual(send.call_count, 3)

    def test_times_staff_can_set(self):
        self.assertEqual(sr.read_times(["20:00", "9:30", "", "20:00"]), "09:30,20:00")
        for bad in ([], ["x"], ["25:00"], ["12:00", "12:30"], None):
            self.assertIsNone(sr.read_times(bad), bad)

    @patch.object(sr, "_whatsapp", return_value=None)
    def test_the_page(self, send):
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        row = lambda: next(r for r in api.get("/api/staff/reports-control").json()["reports"] if r["slug"] == sr.SLUG)
        self.assertEqual((row()["times"], row()["is_active"]), (["12:00", "15:00", "18:00", "20:00"], False))
        path = f"/api/staff/reports-control/{sr.SLUG}"
        self.assertEqual(api.patch(path, {"send_times": ["12:00", "12:10"]}, format="json").status_code, 400)
        self.assertEqual(api.patch(path, {"send_times": ["13:00"], "is_active": True}, format="json").json()["times"], ["13:00"])
        self.assertEqual(api.post(f"{path}/recipients/{self.person.id}/message").status_code, 400)  # nothing read
        with patch("django.utils.timezone.now", return_value=at(15)):
            self.both(at(14, 55))
            r = api.post(f"{path}/recipients/{self.person.id}/message").json()
            self.assertIn("48 slots left", r["message"])
            self.assertIn("/r/", r["pdf"])
            self.assertEqual(api.post(f"{path}/test", {"phone": self.person.phone}, format="json").status_code, 200)
        self.assertEqual(self.report.sends.get().status, "test")
        self.assertEqual(api.patch("/api/staff/reports-control/daily_sales", {"send_times": ["13:00"]}, format="json").status_code, 400)

    def test_a_number_mapped_to_a_team_follows_the_clients_page(self):
        Client.objects.filter(brands=self.coffee).update(team="team_a")
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        path = f"/api/staff/reports-control/{sr.SLUG}/recipients"
        self.assertEqual(api.post(path, {"phone": "9800000002", "team": "delhi"}, format="json").status_code, 400)
        body = api.post(path, {"phone": "9800000002", "team": "team_a"}, format="json").json()
        self.assertEqual([(p["phone"], p["team"], p["brands"]) for p in body["recipients"]][-1], ("919800000002", "team_a", []))
        person = self.report.recipients.get(phone="919800000002")
        self.assertEqual(ir.scope_of(person), (self.coffee.id,))
        Client.objects.filter(brands=self.other).update(team="team_a")
        Client.objects.filter(is_demo=True).update(team="team_a")  # never the demo client
        self.assertEqual(ir.scope_of(person), tuple(sorted((self.coffee.id, self.other.id))))
        Client.objects.update(team="team_b")
        self.assertEqual(ir.scope_of(person), ())  # nobody in the team: nothing is sent, not everything
        api.patch(f"{path}/{person.id}", {"team": "team_a", "brands": [self.other.id]}, format="json")
        person.refresh_from_db()
        self.assertEqual(ir.scope_of(person), (self.other.id,))
        api.patch(f"{path}/{person.id}", {"all_brands": True, "team": "team_a"}, format="json")
        person.refresh_from_db()
        self.assertEqual((person.team, ir.scope_of(person)), ("", None))
        self.assertEqual([t["code"] for t in api.get("/api/staff/reports-control").json()["teams"]], ["team_a", "team_b"])

    def test_a_whole_team_is_called_by_its_name(self):
        third = Brand.objects.create(client=self.coffee.client, name="Third", industry=self.coffee.industry)
        ids = (self.coffee.id, self.other.id, third.id)
        self.assertEqual(ir._names(ids), "3 brands")
        Client.objects.filter(is_demo=False).update(team="team_a")
        self.assertEqual(ir._names(ids), "Team A")
