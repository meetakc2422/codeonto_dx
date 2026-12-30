"""Payout reconciliation numbers and who can see them."""

from datetime import date, timedelta
from decimal import Decimal as D

from django.contrib.auth import get_user_model
from django.db import connection
from unittest import mock

from django.test import TestCase, override_settings
from django.utils.timezone import now
from rest_framework.test import APIClient

from apps.assistant.db import scope_value
from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser, ZomatoOutlet

from .models import DiningAdLine, DiningCycleOrder, DiningPayoutCycle, DiningPayoutTransaction, PayoutCycle, PayoutMonth, PayoutOrder

User = get_user_model()
SECRET = "test-scope-secret"


class PayoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        client = Client.objects.create(name="Acme")
        cls.brand = Brand.objects.create(client=client, name="Brand", industry=industry)
        cls.other_brand = Brand.objects.create(client=client, name="Other", industry=industry)
        cls.a = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Brand", area="Rohini")
        cls.b = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Brand", area="Saket")
        cls.client_id = client.pk
        def login(name, role, outlets=()):
            user = User.objects.create_user(name, password="x")
            ClientUser.objects.create(user=user, client=client, role=role).outlets.set(outlets)
            return user
        cls.owner, cls.manager = login("owner", "admin"), login("manager", "manager", [cls.a])
        cls.today = date.today()
        cls.good = cls.cycle(cls.a, 3, status="PAID", utr="UTR-A", net=D("1000"), expected=D("1000"), diff=D("0"), comm=D("2000"), fee=D("200"))
        cls.bad = cls.cycle(cls.b, 4, status="PAID", utr="UTR-B", net=D("900"), expected=D("1000"), diff=D("-100"), issues=["payout_mismatch"], comm=D("2000"), fee=D("400"))
        cls.upcoming = cls.cycle(cls.a, 1, status="TO BE PAID", net=D("500"), payout_in=2)
        cls.late = cls.cycle(cls.b, 8, status="TO BE PAID", net=D("700"), payout_in=-3)
        PayoutOrder.objects.create(cycle=cls.good, order_id="111", payout=D("1000"), net_order_value=D("1200"), status="DELIVERED")

    @classmethod
    def cycle(cls, outlet, days_ago, status, net, utr="", expected=None, diff=None, issues=(), comm=None, fee=None, payout_in=None):
        day = cls.today - timedelta(days=days_ago)
        return PayoutCycle.objects.create(
            outlet=outlet, platform_id="zomato", start_date=day, end_date=day, status=status, utr=utr, net_payout=net, expected_payout=expected,
            discrepancy=diff, issues=list(issues), commissionable_total=comm, service_fee_total=fee, order_count=1, fetched_at=now(),
            payout_date=cls.today + timedelta(days=payout_in) if payout_in is not None else day, reconciled_at=now() if expected is not None else None,
            breakdown=[{"id": "total_order_value", "label": "Net order value", "value": 1200.0, "items": []}])

    def get(self, user, tail, **q):
        c = APIClient()
        c.force_login(user)
        return c.get(f"/api/brands/{self.brand.pk}/payouts/{tail}", q)

    def test_owner_summary(self):
        s = self.get(self.owner, "summary").json()
        self.assertEqual((s["cycles"], s["reconciled"], s["paid_total"], s["to_be_paid_total"], s["to_be_paid_cycles"]), (4, 2, 1900.0, 1200.0, 2))
        self.assertEqual((s["with_issues"], s["discrepancy_total"], s["take_rate"]), (2, 100.0, 15.0))
        self.assertEqual({i["code"]: i["count"] for i in s["issues"]}, {"payout_mismatch": 1, "overdue": 1})

    def test_combined_statement_shares_of_net_and_gross_sales(self):
        import io
        from openpyxl import load_workbook
        PayoutCycle.objects.filter(outlet__brand=self.brand).update(breakdown=[
            {"id": "total_order_value", "label": "Net order value (A)", "value": 1200.0, "items": [{"label": "Item subtotal", "value": 1500.0}, {"label": "Restaurant discount (Promos)", "value": -300.0}]},
            {"id": "service_fee", "label": "Service fee", "value": -240.0, "items": []}])
        one = PayoutCycle.objects.filter(outlet__brand=self.brand).first()  # a line only one payout has is a share of that payout's sales
        one.breakdown = [*one.breakdown, {"id": "hyperpure", "label": "Hyperpure", "value": -120.0, "items": []}]
        one.save()
        p = self.get(self.owner, "combined").json()["platforms"][0]
        sec = {s["id"]: s for s in p["sections"]}
        self.assertEqual((p["net_base"], p["gross_base"], p["sections"][0]["label"], p["sections"][0]["value"]), (4800.0, 6000.0, "Gross sales", 6000.0))
        self.assertEqual((sec["service_fee"]["value"], sec["service_fee"]["net_base"], sec["hyperpure"]["net_base"], sec["hyperpure"]["gross_base"]), (-960.0, 4800.0, 1200.0, 1500.0))
        for basis, fee in (("net", 0.2), ("gross", 0.16)):
            rows = {r[0]: r for r in load_workbook(io.BytesIO(self.get(self.owner, "combined/xlsx", basis=basis).content)).worksheets[0].iter_rows(min_row=4, values_only=True)}
            self.assertEqual((rows["Service fee"][2], rows[None if None in rows else ""][2]), (fee, f"% of {basis} sales"))
            r = self.get(self.owner, "combined/pdf", basis=basis)
            self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"))
        with mock.patch("apps.payouts.share.paper.build", return_value=b"%PDF") as built:  # the PDF goes to clients: no payout count, no paid / to be paid
            self.get(self.owner, "combined/pdf")
        sheet = built.call_args.args[1][0]
        self.assertEqual((sheet.rows[-1][1], sheet.columns), ("Net payout", [("", sheet.columns[0][1], "")]))
        self.assertIn("outlet", sheet.columns[0][1])
        self.assertEqual(self.get(self.owner, "combined/pdf", start="2020-01-01", end="2020-01-02").status_code, 400)

    def test_commissionable_value_shows_in_summary_cycle_and_combined(self):
        s = self.get(self.owner, "summary").json()
        self.assertEqual((s["commissionable_total"], s["service_fee_total"]), (4000.0, 600.0))
        rows = {r["id"]: r for r in self.get(self.owner, "cycles").json()["results"]}
        self.assertEqual((rows[self.good.pk]["commissionable_total"], rows[self.upcoming.pk]["commissionable_total"]), (2000.0, None))
        self.assertEqual(self.get(self.owner, "combined").json()["platforms"][0]["commissionable"], 4000.0)

    def test_commissionable_value_breakup_shows_the_gst_part_and_the_fee_on_it(self):
        # one AND-kitchen-style order: items 595 + packaging 40 - discount 0, and the 31.75 GST is charged a fee on too
        PayoutOrder.objects.filter(cycle=self.good).update(subtotal=D("595"), packaging_charge=D("40"), restaurant_discount=D(0), gst_collected=D("31.75"),
                                                             commissionable_value=D("666.75"), commissionable_gst=D("31.75"))
        PayoutCycle.objects.filter(pk=self.good.pk).update(commissionable_total=D("666.75"), service_fee_total=D("153.35"))
        d = self.get(self.owner, f"cycles/{self.good.pk}").json()["commissionable_breakup"]
        self.assertEqual((d["items"], d["packaging"], d["gst"], d["other"], d["total"]), (595.0, 40.0, 31.75, 0.0, 666.75))
        self.assertEqual(d["fee_on_gst"], round(153.35 * 31.75 / 666.75, 2))
        self.assertEqual(self.get(self.owner, "summary").json()["commissionable_gst_total"], 31.75)
        # a payout whose orders have no GST part reports 0 and no fee on it
        other = self.get(self.owner, f"cycles/{self.bad.pk}").json()["commissionable_breakup"]
        self.assertEqual((other["gst"], other["fee_on_gst"]), (0.0, 0.0))

    def test_carried_forward_is_neither_due_nor_overdue(self):
        carried = self.cycle(self.a, 2, status="CARRIED FORWARD", net=D("-404.28"), payout_in=-5)
        s = self.get(self.owner, "summary").json()
        self.assertEqual((s["to_be_paid_total"], s["carried_forward_cycles"], s["carried_forward_total"]), (1200.0, 1, -404.28))
        rows = {r["id"]: r for r in self.get(self.owner, "cycles").json()["results"]}
        self.assertEqual(rows[carried.pk]["issues"], [])
        self.assertNotIn(carried.pk, {r["id"] for r in self.get(self.owner, "cycles", status="to_be_paid").json()["results"]})

    def test_only_past_due_unpaid_cycles_are_overdue(self):
        rows = {r["id"]: r for r in self.get(self.owner, "cycles").json()["results"]}
        self.assertEqual(rows[self.late.pk]["issues"], ["overdue"])
        self.assertEqual(rows[self.upcoming.pk]["issues"], [])
        self.assertEqual(rows[self.good.pk]["issues"], [])

    def test_filters_and_utr_search(self):
        ids = lambda **q: {r["id"] for r in self.get(self.owner, "cycles", **q).json()["results"]}
        self.assertEqual(ids(status="issues"), {self.bad.pk, self.late.pk})
        self.assertEqual(ids(status="paid"), {self.good.pk, self.bad.pk})
        self.assertEqual(ids(status="to_be_paid"), {self.upcoming.pk, self.late.pk})
        self.assertEqual(ids(q="utr-b"), {self.bad.pk})
        self.assertEqual(ids(q="rohini"), {self.good.pk, self.upcoming.pk})

    def test_cycles_needing_attention_come_first(self):
        rows = self.get(self.owner, "cycles").json()["results"]
        self.assertEqual({rows[0]["id"], rows[1]["id"]}, {self.bad.pk, self.late.pk})

    def test_date_range_uses_cycle_end(self):
        s = self.get(self.owner, "summary", start=self.today - timedelta(days=2), end=self.today).json()
        self.assertEqual(s["cycles"], 1)

    def test_detail_has_statement_and_orders_without_customer_data(self):
        d = self.get(self.owner, f"cycles/{self.good.pk}").json()
        self.assertEqual((d["utr"], d["breakdown"][0]["id"], d["orders"][0]["order_id"], d["orders"][0]["payout"]), ("UTR-A", "total_order_value", "111", 1000.0))
        self.assertNotIn("customer", str(d["orders"][0]).lower())

    def test_detail_gives_net_and_gross_sales_for_the_percentages(self):
        d = self.get(self.owner, f"cycles/{self.good.pk}").json()
        self.assertEqual((d["net_base"], d["gross_base"]), (1200.0, 1200.0))
        def bases(platform, breakdown):
            PayoutCycle.objects.filter(pk=self.good.pk).update(platform_id=platform, breakdown=breakdown)
            d = self.get(self.owner, f"cycles/{self.good.pk}").json()
            return d["net_base"], d["gross_base"]
        self.assertEqual(bases("zomato", [{"id": "gross_order_value", "label": "Gross order value (A)", "value": 21031, "items": []},
                                          {"id": "net", "label": "Net order value (A+B)", "value": 13665, "items": []}]), (13665.0, 21031.0))
        self.assertEqual(bases("swiggy", [{"id": "total_customer_paid", "label": "Total customer paid", "value": 900,
                                           "items": [{"label": "Restaurant discount", "value": -100}]}]), (900.0, 1000.0))
        self.assertEqual(bases("zomato", []), (None, None))

    def test_manager_sees_only_assigned_outlets(self):
        s = self.get(self.manager, "summary").json()
        self.assertEqual((s["cycles"], s["paid_total"], s["discrepancy_total"], s["take_rate"]), (2, 1000.0, 0.0, 10.0))
        self.assertEqual({r["id"] for r in self.get(self.manager, "cycles").json()["results"]}, {self.good.pk, self.upcoming.pk})
        self.assertEqual(self.get(self.manager, "cycles", outlet_id=self.b.pk).json()["results"], [])
        self.assertEqual(self.get(self.manager, f"cycles/{self.bad.pk}").status_code, 404)
        self.assertEqual(self.get(self.manager, f"cycles/{self.good.pk}").status_code, 200)

    def test_other_client_and_wrong_brand_get_nothing(self):
        stranger = User.objects.create_user("stranger", password="x")
        ClientUser.objects.create(user=stranger, client=Client.objects.create(name="Stranger"), role="admin")
        self.assertEqual(self.get(stranger, "summary").status_code, 404)
        self.assertEqual(self.get(stranger, f"cycles/{self.good.pk}").status_code, 404)
        c = APIClient()
        c.force_login(self.owner)
        self.assertEqual(c.get(f"/api/brands/{self.other_brand.pk}/payouts/cycles/{self.good.pk}").status_code, 404)

    def test_login_required(self):
        self.assertEqual(APIClient().get(f"/api/brands/{self.brand.pk}/payouts/summary").status_code, 401)

    @override_settings(ASSISTANT_SCOPE_SECRET=SECRET)
    def test_assistant_views_respect_outlet_limit(self):
        with connection.cursor() as cur:
            cur.execute("DELETE FROM assistant.scope_secret")
            cur.execute("INSERT INTO assistant.scope_secret (secret) VALUES (%s)", [SECRET])
            cur.execute("SELECT set_config('app.scope', %s, true)", [scope_value(self.client_id, [self.b.pk])])
            cur.execute("SELECT DISTINCT outlet_id FROM assistant.payout_cycles")
            self.assertEqual([r[0] for r in cur.fetchall()], [self.b.pk])
            cur.execute("SELECT count(*) FROM assistant.payout_orders")
            self.assertEqual(cur.fetchone()[0], 0)
            cur.execute("SELECT set_config('app.scope', %s, true)", [scope_value(self.client_id, [self.a.pk])])
            cur.execute("SELECT count(*) FROM assistant.payout_orders")
            self.assertEqual(cur.fetchone()[0], 1)


class ZomatoMonthTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        client = Client.objects.create(name="Acme")
        cls.brand = Brand.objects.create(client=client, name="Brand", industry=Industry.objects.first())
        zomato = [ZomatoOutlet.objects.create(res_id=i, name="Z") for i in ("122", "123")]
        cls.a = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Brand", area="Rohini", zomato=zomato[0])
        cls.b = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Brand", area="Saket", zomato=zomato[1])
        cls.owner = User.objects.create_user("monthowner", password="x")
        ClientUser.objects.create(user=cls.owner, client=client, role="admin")
        section = {"id": "service_fee", "label": "Service Fee (C)", "value": -10.0, "items": [{"label": "Base service fee", "value": -10.0}]}
        for outlet, res_id, net in ((cls.a, "122", D("428270.19")), (cls.b, "123", D("100"))):
            PayoutMonth.objects.create(outlet=outlet, res_id=res_id, month=date(2026, 9, 1), end_date=date(2026, 9, 30), net_payout=net,
                                       order_count=430, breakdown=[section], fetched_at=now())

    def month(self, **q):
        c = APIClient()
        c.force_login(self.owner)
        return c.get(f"/api/brands/{self.brand.pk}/payouts/summary", q).json()["zomato_month"]

    def test_a_whole_month_adds_up_the_outlets(self):
        z = self.month(start="2026-09-01", end="2026-09-30")
        self.assertEqual((z["net_payout"], z["orders"], z["missing"], z["sections"][0]["value"]), (428370.19, 860, [], -20.0))
        one = self.month(start="2026-09-01", end="2026-09-30", outlet_id=str(self.a.pk))
        self.assertEqual((one["net_payout"], one["outlets"]), (428270.19, 1))

    def test_an_outlet_without_a_figure_is_named(self):
        PayoutMonth.objects.filter(outlet=self.b).update(month=date(2026, 8, 1))
        z = self.month(start="2026-09-01", end="2026-09-30")
        self.assertEqual((z["have"], z["outlets"], z["missing"]), (1, 2, ["Saket"]))

    def test_part_of_a_month_and_swiggy_get_no_figure(self):
        self.assertEqual(self.month(start="2026-09-05", end="2026-09-30"), {"full_month": False})
        self.assertIsNone(self.month(start="2026-09-01", end="2026-09-30", platform="swiggy"))


class AnalyticsLayoutTests(TestCase):
    """Zomato changed its statement layout: the analytics shows one layout at a time, so no % mixes lines of both."""

    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        cls.client_org = Client.objects.create(name="Acme")
        cls.brand = Brand.objects.create(client=cls.client_org, name="Brand", industry=industry)
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Brand", area="Rohini")
        cls.owner = User.objects.create_user("owner2", password="x")
        ClientUser.objects.create(user=cls.owner, client=cls.client_org, role="admin")
        today = date.today()
        old = [{"id": "total_order_value", "label": "Net order value (A)", "value": 1000.0, "items": []},
               {"id": "additions", "label": "Additions (B)", "value": 10.0, "items": []}]
        new = [{"id": "gross_order_value", "label": "Gross order value (A)", "value": 500.0, "items": []},
               {"id": "net_order_value_subtotal", "label": "Net order value (A+B)", "value": 400.0, "items": []}]
        for days, breakdown, orders in ((20, old, 7), (13, old, 5), (6, new, 3)):
            PayoutCycle.objects.create(outlet=cls.outlet, platform_id="zomato", start_date=today - timedelta(days=days + 6), end_date=today - timedelta(days=days),
                                       status="PAID", net_payout=D("100"), order_count=orders, breakdown=breakdown, fetched_at=now(), payout_date=today - timedelta(days=days))

    def get(self, **q):
        c = APIClient()
        c.force_login(self.owner)
        return c.get(f"/api/brands/{self.brand.pk}/payouts/analytics", q).json()

    def test_two_layouts_are_listed_newest_first_and_the_newest_is_shown(self):
        d = self.get()
        self.assertEqual([L["name"] for L in d["layouts"]], ["Gross order value", "Net order value"])
        self.assertEqual(d["layout"], "gross order value")
        self.assertEqual(d["total"]["orders"], 3)  # only the new layout's payouts
        self.assertEqual([s["label"] for s in d["sections"]], ["Gross order value (A)", "Net order value (A+B)"])

    def test_the_older_layout_adds_up_only_its_own_payouts(self):
        d = self.get(alayout="net order value")
        self.assertEqual(d["total"]["orders"], 12)
        self.assertEqual(d["total"]["cycles"], 2)
        self.assertEqual([s["label"] for s in d["sections"]], ["Gross sales", "Net order value (A)", "Additions (B)"])

    def test_an_unknown_layout_falls_back_to_the_newest(self):
        self.assertEqual(self.get(alayout="nonsense")["layout"], "gross order value")

    def test_excel_export_follows_the_chosen_layout(self):
        c = APIClient()
        c.force_login(self.owner)
        res = c.get(f"/api/brands/{self.brand.pk}/payouts/analytics/xlsx", {"alayout": "net order value"})
        self.assertEqual(res.status_code, 200)
        import io

        from openpyxl import load_workbook

        ws = load_workbook(io.BytesIO(res.content)).active
        self.assertIn("Net order value format", ws["B2"].value)
        self.assertEqual(ws["C4"].value, 12)  # number of orders in that layout


class DiningCycleApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        client = Client.objects.create(name="Dine")
        cls.brand = Brand.objects.create(client=client, name="Brand", industry=Industry.objects.first())
        cls.a = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Brand", area="Rohini")
        cls.b = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Brand", area="Saket")
        cls.owner, cls.manager = User.objects.create_user("d-owner"), User.objects.create_user("d-manager")
        ClientUser.objects.create(user=cls.owner, client=client, role="admin")
        ClientUser.objects.create(user=cls.manager, client=client, role="manager").outlets.set([cls.a])
        def cycle(outlet, res_id, payout):
            c = DiningPayoutCycle.objects.create(res_id=res_id, outlet=outlet, payout_date=date(2026, 12, 2), status="PAID", order_count=1,
                                                 payout_amount=payout, ads_net=D("-10"), other_net=D("0"), complete=True, fetched_at=now())
            DiningCycleOrder.objects.create(cycle=c, transaction_id=res_id, bill_amount=D("120"), commission_amount=D("5"), net_revenue=payout + 10)
            return c
        cls.mine, cls.theirs = cycle(cls.a, "1", D("100")), cycle(cls.b, "2", D("200"))

    def get(self, user, **q):
        c = APIClient()
        c.force_login(user)
        return c.get(f"/api/brands/{self.brand.pk}/dining/cycles", q)

    def test_totals_and_one_payout(self):
        d = self.get(self.owner).json()
        self.assertEqual((d["summary"]["cycles"], d["summary"]["orders"], d["summary"]["payout"], d["summary"]["ads"]), (2, 2, 300.0, -20.0))
        self.assertEqual(self.get(self.owner, cycle=self.mine.pk).json()["order_count"], 1)
        self.assertEqual(self.get(self.owner, start="2026-12-03").json()["summary"]["cycles"], 0)

    def test_a_manager_sees_only_their_outlet(self):
        self.assertEqual([c["id"] for c in self.get(self.manager).json()["cycles"]], [self.mine.pk])
        self.assertEqual(self.get(self.manager, cycle=self.theirs.pk).status_code, 404)


class DiningMonthlyTests(TestCase):
    """The monthly dining summary: one row per outlet and month, in the columns of the brands' payout sheets."""

    @classmethod
    def setUpTestData(cls):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        client = Client.objects.create(name="Dine monthly")
        cls.brand = Brand.objects.create(client=client, name="Gonzo", industry=Industry.objects.first())
        cls.a = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Gonzo", area="Rohini")
        cls.b = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Gonzo", area="Saket")
        cls.owner, cls.manager = User.objects.create_user("m-owner"), User.objects.create_user("m-manager")
        ClientUser.objects.create(user=cls.owner, client=client, role="admin")
        ClientUser.objects.create(user=cls.manager, client=client, role="manager").outlets.set([cls.a])
        ist = ZoneInfo("Asia/Kolkata")

        def bill(outlet, tx, when, amount, disc, com, tax):
            DiningPayoutTransaction.objects.create(res_id=str(outlet.pk), outlet=outlet, transaction_id=tx, occurred_at=when, kind="sale",
                                                   bill_amount=amount, instant_discount=disc, commissionable_amount=amount - disc,
                                                   commission_amount=com, tax_on_commission=tax, net_receivable=amount - disc - com - tax)
        # a real walk-in bill: 2385 billed, 357.75 off, 5% commission 101.36 and its 18% tax 18.25, 1907.64 earned
        bill(cls.a, "t1", datetime(2026, 10, 5, 20, 0, tzinfo=ist), D("2385"), D("357.75"), D("101.36"), D("18.25"))
        # 00:30 on 1 Nov in India is still 31 Oct in UTC: it belongs to November
        bill(cls.a, "t2", datetime(2026, 11, 1, 0, 30, tzinfo=ist), D("1000"), D("200"), D("40"), D("7.20"))
        bill(cls.b, "t3", datetime(2026, 10, 9, 13, 0, tzinfo=ist), D("500"), D("0"), D("25"), D("4.50"))
        DiningAdLine.objects.create(res_id=str(cls.a.pk), outlet=cls.a, kind="DEDUCTION", campaign_id="c1", order_id="o1", line_date=date(2026, 10, 6), amount=D("-118"))
        DiningAdLine.objects.create(res_id=str(cls.a.pk), outlet=cls.a, kind="ADDITION", campaign_id="c1", order_id="o2", line_date=date(2026, 10, 7), amount=D("11.80"))
        # Zomato taking back the advance it paid on a bill: not an ad
        DiningAdLine.objects.create(res_id=str(cls.a.pk), outlet=cls.a, kind="DEDUCTION", campaign_id="c2", order_id="ADVANCE_REVERSE", line_date=date(2026, 10, 6), amount=D("-1907.64"))

    def get(self, user, tail="monthly", **q):
        c = APIClient()
        c.force_login(user)
        return c.get(f"/api/brands/{self.brand.pk}/dining/{tail}", q)

    def test_one_row_per_outlet_and_month_with_the_sheet_columns(self):
        d = self.get(self.owner).json()
        rows = {(r["outlet"], r["month"]): r for r in d["rows"]}
        self.assertEqual(sorted(rows), [("Rohini", "2026-10-01"), ("Rohini", "2026-11-01"), ("Saket", "2026-10-01")])
        oct_ = rows[("Rohini", "2026-10-01")]
        self.assertEqual((oct_["gross"], oct_["discounts"], oct_["net"], oct_["commission"], oct_["tax_on_commission"]), (2385.0, 357.75, 2027.25, 101.36, 18.25))
        self.assertEqual(oct_["discount_pct"], 15.0)
        self.assertEqual((oct_["ads_tax"], oct_["ads"]), (106.2, 90.0))  # 118 charged less 11.80 credited; the advance reversal is left out
        self.assertEqual(oct_["bank_credit"], 1801.44)  # 1907.64 earned less the ads
        self.assertEqual((oct_["ads_pct"], oct_["net_payout_pct"], oct_["gross_payout_pct"]), (5.24, 88.86, 75.53))
        self.assertEqual(rows[("Saket", "2026-10-01")]["ads_tax"], 0.0)
        self.assertEqual(d["total"]["gross"], 3885.0)

    def test_dates_and_outlet_access(self):
        self.assertEqual([r["month"] for r in self.get(self.owner, start="2026-11-01").json()["rows"]], ["2026-11-01"])
        self.assertEqual({r["outlet"] for r in self.get(self.manager).json()["rows"]}, {"Rohini"})

    def test_excel_has_the_sheet_columns(self):
        import io

        from openpyxl import load_workbook

        r = self.get(self.owner, "monthly/xlsx")
        self.assertEqual(r.status_code, 200)
        ws = load_workbook(io.BytesIO(r.content)).active
        self.assertEqual([c.value for c in ws[1]][6:10], ["Gross Sales", "Discounts", "Discount %", "Net Sales (Gross-Discount)"])
        self.assertEqual(ws.cell(ws.max_row, 1).value, "Total")

class BrandsTogetherTests(PayoutTests):
    """One client's brands in one table: the same amounts as each brand's own page, and nobody else's brands."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.c = BrandOutlet.objects.create(brand=cls.other_brand, outlet_name="Other", area="Noida")
        cls.cycle(cls.c, 2, status="PAID", net=D("300.55"))
        cls.quiet = Brand.objects.create(client=cls.brand.client, name="Quiet", industry=cls.brand.industry)
        cls.stranger = Client.objects.create(name="Stranger")
        theirs = Brand.objects.create(client=cls.stranger, name="Theirs", industry=cls.brand.industry)
        cls.their_brand = theirs.pk
        cls.cycle(BrandOutlet.objects.create(brand=theirs, outlet_name="T", area="T"), 2, status="PAID", net=D("999"))

    def brands(self, user, client=None, tail="", **q):
        c = APIClient()
        c.force_login(user)
        return c.get(f"/api/clients/{client or self.client_id}/payouts/brands{tail}", q)

    def test_each_row_is_that_brands_own_page_and_the_total_adds_up(self):
        d = self.brands(self.owner).json()
        rows = {r["name"]: r for r in d["rows"]}
        self.assertEqual(sorted(rows), ["Brand", "Other", "Quiet"])
        own, one = self.get(self.owner, "summary").json(), self.get(self.owner, "combined").json()["total"]
        b = rows["Brand"]
        self.assertEqual((b["payouts"], b["paid"], b["to_be_paid"], b["to_check"]), (own["cycles"], own["paid_total"], own["to_be_paid_total"], own["with_issues"]))
        self.assertEqual((b["payout"], b["orders"]), (one["net_payout"], one["orders"]))
        self.assertEqual((b["sales"], b["deductions"], b["deductions_pct"]), (4800.0, 1700.0, 35.42))
        self.assertEqual((d["total"]["payout"], d["total"]["payouts"], d["total"]["sales"]), (3400.55, 5, 6000.0))
        self.assertEqual((rows["Quiet"]["payouts"], rows["Quiet"]["sales"]), (0, None))
        self.assertEqual(d["total"]["apps"]["zomato"]["payout"], 3400.55)

    def test_a_payout_without_a_sales_line_is_counted_not_guessed(self):
        PayoutCycle.objects.filter(outlet=self.c).update(breakdown=[])
        r = next(r for r in self.brands(self.owner).json()["rows"] if r["name"] == "Other")
        self.assertEqual((r["payout"], r["sales"], r["deductions"], r["no_sales"]), (300.55, None, None, 1))

    def test_only_ticked_brands(self):
        d = self.brands(self.owner, brands=str(self.other_brand.pk)).json()
        self.assertEqual(([r["name"] for r in d["rows"]], d["total"]["payout"]), (["Other"], 300.55))

    def test_a_client_never_sees_another_clients_brands(self):
        self.assertEqual(self.brands(self.owner, client=self.stranger.pk).status_code, 404)
        self.assertEqual(self.brands(self.owner, brands=str(self.their_brand)).status_code, 404)
        self.assertNotIn("Theirs", [r["name"] for r in self.brands(self.owner, brands=f"{self.their_brand},{self.brand.pk}").json()["rows"]])
        self.assertEqual(self.brands(self.owner, client=self.stranger.pk, tail="/xlsx").status_code, 404)

    def test_a_manager_sees_only_the_assigned_outlets(self):
        d = self.brands(self.manager).json()
        self.assertEqual([(r["name"], r["payout"]) for r in d["rows"]], [("Brand", 1500.0)])

    def test_the_excel_has_the_same_figures(self):
        import io
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(self.brands(self.owner, tail="/xlsx").content)).active
        got = {r[0]: r for r in ws.iter_rows(min_row=4, values_only=True)}
        self.assertEqual((got["Brand"][7], got["Total"][7], got["Quiet"][1]), (3100, 3400.55, "No payouts"))

    def test_one_book_of_every_ticked_brand(self):
        import io
        from openpyxl import load_workbook
        def rows(**q):
            wb = load_workbook(io.BytesIO(self.brands(self.owner, tail="/book", **q).content))
            return wb, {r[0]: r for r in wb["Summary"].iter_rows(min_row=2, values_only=True) if r[0]}
        wb, got = rows()
        self.assertEqual((got["Brand total"][8], got["Other total"][8], got["TOTAL"][8], got["TOTAL"][5]), (3100, 300.55, 3400.55, 5))
        self.assertEqual(len(wb.sheetnames), 1 + PayoutCycle.objects.filter(outlet__brand__client_id=self.client_id).values("outlet_id", "platform_id").distinct().count())
        self.assertTrue(any(n.startswith("Other Noida") for n in wb.sheetnames))
        off = PayoutCycle.objects.get(outlet=self.c).pk
        self.assertEqual(rows(skip=str(off))[1]["TOTAL"][8], 3100)
        self.assertEqual(rows(brands=str(self.other_brand.pk))[1]["TOTAL"][8], 300.55)

    def test_one_pdf_of_every_ticked_brand(self):
        r = self.brands(self.owner, tail="/book/pdf")
        self.assertEqual((r.status_code, r["Content-Type"], r.content[:4]), (200, "application/pdf", b"%PDF"))
        self.assertEqual(self.brands(self.owner, tail="/book/pdf", brands=str(self.quiet.pk)).status_code, 400)

    def test_the_joint_files_keep_to_the_logins_own_client_and_outlets(self):
        import io
        from openpyxl import load_workbook
        for tail in ("/book", "/book/pdf"):
            self.assertEqual(self.brands(self.owner, client=self.stranger.pk, tail=tail).status_code, 404)
        ws = load_workbook(io.BytesIO(self.brands(self.manager, tail="/book").content))["Summary"]
        self.assertEqual({r[0]: r[8] for r in ws.iter_rows(min_row=2, values_only=True) if r[0]}["TOTAL"], 1500)
