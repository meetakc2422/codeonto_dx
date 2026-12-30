"""The WhatsApp message after a menu check: one per number and app, worst outlets first, only the number's own brands."""

from datetime import datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.competition.models import MenuChange, MenuNote, OutletMenu, TeamNumber
from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet

from . import menu_report as mr
from .models import MenuAlertSend
from .notify import IST

ENDED = datetime(2026, 12, 28, 8, 19, tzinfo=IST)
DUE = ENDED + timedelta(minutes=16)


@patch.object(mr, "_link", return_value="https://x/r/1")
@patch.object(mr, "_whatsapp", return_value=None)
class MenuReportTests(TestCase):
    def setUp(self):
        self.one, self.two = self.outlet("Kendo", "Saket", "gurgaon"), self.outlet("Tulsi", "Koramangala", "malviya_nagar")
        for i in range(12):
            self.lost(self.one, f"Dish {i:02}", "gone")
        self.lost(self.two, "Dal", "photo")
        self.lost(self.two, "Rice", "price")
        self.menu(self.one, 20)
        self.menu(self.two, 50)
        TeamNumber.objects.create(phone="911", name="All")
        TeamNumber.objects.create(phone="912", name="Team", all_brands=False, team="malviya_nagar")

    def outlet(self, brand, area, team, **client):
        c = Client.objects.create(name=brand, team=team, **client)
        z = ZomatoOutlet.objects.create(res_id=str(ZomatoOutlet.objects.count() + 100), name="x")
        return BrandOutlet.objects.create(brand=Brand.objects.create(client=c, name=brand, industry=Industry.objects.first()), outlet_name=brand, area=area, city="Delhi", zomato=z)

    def lost(self, outlet, dish, kind, at=ENDED, **kw):
        return MenuChange.objects.create(outlet=outlet, platform="zomato", item_id=dish, dish=dish, kind=kind, seen_at=at, **kw)

    def menu(self, outlet, n, at=ENDED):
        OutletMenu.objects.create(outlet=outlet, platform="zomato", items={str(i): {"name": f"d{i}"} for i in range(n)}, checked_at=at)

    def test_each_number_gets_its_own_brands_once_the_check_is_over(self, send, link):
        self.assertEqual(mr.run(ENDED + timedelta(minutes=11)), [])  # doubtful outlets are being read again
        mr.run(DUE)
        got = {c.args[0]: c.args[2] for c in send.call_args_list}
        self.assertEqual(got["911"], ["All brands, 28 Dec, 8:19 am", "Zomato, 13 problems at 2 outlets", "12 dishes not showing, 1 photo removed",
                                      "Kendo, Saket, Delhi: 12 dishes not showing (a large part of the menu is missing)", "Tulsi, Koramangala, Delhi: 1 photo removed",
                                      "No other outlet is affected", "https://x/r/1"])
        self.assertEqual(got["912"][:4], ["Tulsi, 28 Dec, 8:19 am", "Zomato, 1 problem at 1 outlet", "1 photo removed", "Tulsi, Koramangala, Delhi: 1 photo removed"])
        self.assertEqual(len(got["912"]), 7)
        self.assertEqual(mr.run(DUE + timedelta(minutes=5)), [])  # nobody is told twice
        self.assertEqual(send.call_count, 2)

    def test_the_next_check_tells_only_what_is_new(self, send, link):
        mr.run(DUE)
        evening = ENDED + timedelta(hours=2, minutes=30)
        self.lost(self.two, "Roti", "desc", evening)
        OutletMenu.objects.update(checked_at=evening)
        mr.run(evening + timedelta(minutes=16))
        self.assertEqual([c.args[2][2] for c in send.call_args_list[2:]], ["1 description removed"] * 2)

    def test_old_news_closed_quiet_and_demo_changes_are_left_out(self, send, link):
        self.assertEqual(mr.run(ENDED + timedelta(hours=3)), [])
        MenuChange.objects.filter(outlet=self.one).update(fixed_at=ENDED)
        MenuNote.objects.create(outlet=self.two, platform="zomato", dish="Dal", quiet_until=DUE.date() + timedelta(days=1))
        self.lost(self.outlet("Demo", "X", "gurgaon", is_demo=True), "Tea", "photo")
        self.assertEqual(mr.run(DUE), [])
        send.assert_not_called()

    def test_failures_are_logged_and_tried_three_times(self, send, link):
        send.return_value = "HTTP 400: nope"
        TeamNumber.objects.filter(phone="912").delete()
        for i in range(5):
            mr.run(DUE + timedelta(minutes=5 * i))
        self.assertEqual((send.call_count, MenuAlertSend.objects.filter(status="failed").count()), (3, 3))

    def test_until_meta_approves_the_template_the_general_one_is_used(self, send, link):
        send.side_effect = lambda to, template, params: "HTTP 404: (#132001) Template name does not exist" if template == "menu_check_update" else None
        self.assertIn("sent to 911", mr.run(DUE)[0])
        template, p = send.call_args_list[1].args[1:]
        self.assertEqual((template, p[:4]), ("restaurant_offline_alert", ["Menu check: Zomato, 13 problems at 2 outlets", "All brands", "28 Dec, 8:19 am", "Zomato"]))
        self.assertTrue(p[4].endswith("https://x/r/1"))

    def test_many_outlets_and_two_in_one_area(self, send, link):
        extra = [self.outlet("Tulsi", "Koramangala", "") for _ in range(4)]
        for i, o in enumerate(extra):
            for n in range(5 - i):
                self.lost(o, f"T{n}", "photo")
        p = mr.params(mr.summary("zomato", mr._changes("zomato", ENDED, DUE), None, ENDED), "L")
        self.assertIn(f"(ID {extra[0].zomato_id})", p[4])
        self.assertTrue(p[5].endswith(", and 3 more outlets in the PDF"), p[5])

    def test_the_pdf_and_the_test_button(self, send, link):
        MenuChange.objects.filter(dish="Dish 01").update(dish="A & B <b>")
        d = mr.summary("zomato", mr._changes("zomato", ENDED, DUE), None, ENDED)
        self.assertTrue(mr.build_pdf(d).startswith(b"%PDF"))
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))
        post = lambda phone: api.post("/api/staff/team-numbers/test", {"phone": phone}, format="json")
        MenuChange.objects.update(seen_at=mr.djtz.now())
        self.assertEqual((post("911").status_code, post("999").status_code, send.call_count), (200, 400, 1))
        MenuChange.objects.all().delete()
        self.assertIn("nothing to send", post("911").data["detail"])
        self.assertEqual(MenuAlertSend.objects.count(), 0)
        api.force_authenticate(get_user_model().objects.create_user("o", password="x"))
        self.assertEqual(post("911").status_code, 403)
