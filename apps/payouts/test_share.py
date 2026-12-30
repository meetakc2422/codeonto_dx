"""Sharing the payouts list: a PDF behind a short link, with totals that add up and no bank references."""

import io
import tempfile
from datetime import date
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from . import share
from .models import PayoutCycle


class PayoutShareTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Share Brand", industry=Industry.objects.first())
        outlet = BrandOutlet.objects.create(brand=self.brand, outlet_name="A & B <Road>", city="Delhi")
        for i, (status, net) in enumerate([("PAID", "100"), ("TO BE PAID", "40"), ("ON HOLD", "7")]):
            PayoutCycle.objects.create(outlet=outlet, platform_id="zomato", start_date=date(2026, 11, 1 + i * 7), end_date=date(2026, 11, 7 + i * 7),
                                       status=status, net_payout=Decimal(net), order_count=2, utr="SECRETUTR", fetched_at=timezone.now())
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        self.url = f"/api/brands/{self.brand.id}/payouts/share"

    def test_the_link_serves_a_pdf_of_the_listed_payouts(self):
        with override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp()):
            got = self.api.post(f"{self.url}?start=2026-11-01&end=2026-11-30").json()
            self.assertEqual(got["payouts"], 3)
            self.assertTrue(b"".join(self.client.get(got["path"]).streaming_content).startswith(b"%PDF"))

    def test_the_analytics_view_is_shared_with_the_same_lines_and_shares(self):
        PayoutCycle.objects.update(breakdown=[{"id": "net_order_value_subtotal", "label": "Net order value (A)", "value": 200, "items": []},
                                              {"id": "service_fee", "label": "Service Fee (B)", "value": -30, "items": [{"label": "Base fee", "value": -30}]}])
        from .api import _analytics
        rows = share.analytics_pages(_analytics(list(PayoutCycle.objects.select_related("outlet")), "zomato"), "net", True)[0]
        fee = next(r for r in rows if r[0] == "Service Fee (B)")
        self.assertTrue(fee[1].endswith("90  15.00%"), fee)
        self.assertIn("    Base fee", [r[0] for r in rows])
        with override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp()):
            got = self.api.post(f"{self.url}?view=analytics&detail=1&start=2026-11-01&end=2026-11-30").json()
            self.assertIn("payout analytics", got["title"])
            pdf = self.api.get(self.url.replace("share", "analytics/pdf") + "?start=2026-11-01&end=2026-11-30")
            self.assertEqual((pdf.status_code, pdf.content[:4]), (200, b"%PDF"))
            self.assertEqual(self.api.get(self.url.replace("share", "analytics/pdf") + "?start=2025-11-01&end=2025-11-30").status_code, 400)
            self.assertTrue(b"".join(self.client.get(got["path"]).streaming_content).startswith(b"%PDF"))

    def test_totals_add_up_and_bank_references_are_left_out(self):
        cycles = list(PayoutCycle.objects.select_related("outlet"))
        t = share.totals(cycles)
        self.assertEqual((t["net"], t["paid"], t["due"], t["other"]), (147, 100, 40, 7))
        with mock.patch.object(share, "Table", wraps=share.Table) as table:
            share.build_pdf("t", "s", cycles)
        self.assertNotIn("SECRETUTR", str([c for row in table.call_args.args[0] for c in row if isinstance(c, str)]))

    def test_nothing_to_share_and_no_access(self):
        self.assertEqual(self.api.post(f"{self.url}?start=2025-01-01&end=2025-01-31").status_code, 400)
        self.api.force_authenticate(get_user_model().objects.create_user("stranger", password="x"))
        self.assertIn(self.api.post(self.url).status_code, (403, 404))


class StatementPdfTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Statement & Co", industry=Industry.objects.first())
        outlet = BrandOutlet.objects.create(brand=self.brand, outlet_name="A & B <Road>", city="Delhi")
        self.cycles = [PayoutCycle.objects.create(
            outlet=outlet, platform_id="swiggy", start_date=date(2026, 11, 1 + i), end_date=date(2026, 11, 1 + i), status="PAID", net_payout=Decimal("60.40"), order_count=2,
            utr=f"UTR<{i}>", fetched_at=timezone.now(),
            breakdown=[{"id": "total_customer_paid", "label": "(A) Total Customer Paid", "value": 100, "items": [{"label": "Item Total", "value": 100}, {"label": "Nothing", "value": 0}]}]
            + ([{"id": "fees", "label": "(B) Total Fees", "value": -39.6, "items": []}] if i else [])) for i in range(9)]
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops2", password="x", is_staff=True))
        self.url = f"/api/brands/{self.brand.id}/payouts/book/pdf?start=2026-11-01&end=2026-11-30"

    def groups(self, only=None):
        from .api import _statement_groups
        return _statement_groups(list(PayoutCycle.objects.select_related("outlet")), only)

    def test_cycles_spill_onto_a_second_page_that_adds_all_of_them_up(self):
        first, last = share.statement_pages(self.groups()[0])
        self.assertEqual((len(first["cycles"]), first["combined"], len(last["cycles"]), last["combined"]), (5, False, 4, True))
        self.assertEqual(last["rows"][0][1][-2:], ["18", ""])
        self.assertTrue(last["rows"][-1][1][-2].endswith("544"), last["rows"][-1])  # 9 x 60.40 added before rounding
        labels = [r[0] for _, r in first["rows"]]
        self.assertIn("Item Total", labels)
        self.assertNotIn("Nothing", labels)
        fees = lambda page: next(r for _, r in page["rows"] if r[0] == "(B) Total Fees")
        self.assertEqual(fees(first)[1:3], ["-", ""])  # the first cycle has no such line

    def test_every_line_has_its_share_of_net_sales(self):
        first, last = share.statement_pages(self.groups()[0])
        shares = {r[0]: (r[4], last["rows"][n][1][-1]) for n, (_, r) in enumerate(first["rows"])}  # the second cycle's, and Combined
        self.assertEqual(shares, {"Total orders": ("", ""), "Gross sales": ("100.00%", "100.00%"), "(A) Total Customer Paid": ("100.00%", "100.00%"), "Item Total": ("100.00%", "100.00%"),
                                  "(B) Total Fees": ("39.60%", "39.60%"), "Net payout": ("60.40%", "60.40%")})
        PayoutCycle.objects.update(breakdown=[{"id": "gross_order_value", "label": "Gross order value (A)", "value": 200}, {"id": "net_order_value_subtotal", "label": "Net order value (A+B)", "value": 80}])
        self.assertEqual(share._sales_base(PayoutCycle.objects.first()), 80)
        PayoutCycle.objects.update(breakdown=[])
        self.assertIsNone(share._sales_base(PayoutCycle.objects.first()))
        self.assertTrue(share.build_statement_pdf("t", "Brand", "Nov", self.groups()).startswith(b"%PDF"))

    def test_only_ticked_cycles_and_no_combined_column_for_one(self):
        page, = share.statement_pages(self.groups({self.cycles[3].id})[0])
        self.assertEqual(([c.id for c in page["cycles"]], page["combined"]), ([self.cycles[3].id], False))
        with mock.patch.object(share, "build_statement_pdf", return_value=b"%PDF") as build:
            self.api.get(f"{self.url}&cycles={self.cycles[3].id},{self.cycles[4].id}")
        self.assertEqual([c.id for c in build.call_args.args[3][0]["cycles"]], [self.cycles[3].id, self.cycles[4].id])

    def test_percentages_can_be_of_gross_sales(self):
        PayoutCycle.objects.update(net_payout=60, breakdown=[{"id": "total_customer_paid", "label": "(A) Total Customer Paid", "value": 100, "items": [
            {"label": "Item Total", "value": 125}, {"label": "Restaurant Discounts (Coupon based)", "value": -20}, {"label": "Restaurant Discounts (Trade Discounts)", "value": -5}]}])
        c = self.api.get(self.url.replace("book/pdf", "statements")).json()["groups"][0]["cycles"][0]
        self.assertEqual((c["net_base"], c["gross_base"]), (100, 125))
        shares = lambda basis: [r[1][-1] for r in share.statement_pages(self.groups()[0], basis)[-1]["rows"]][1:]
        self.assertEqual(shares("net"), ["125.00%", "100.00%", "125.00%", "20.00%", "5.00%", "60.00%"])
        self.assertEqual(shares("gross"), ["100.00%", "80.00%", "100.00%", "16.00%", "4.00%", "48.00%"])
        from .api import _analytics
        a = _analytics(list(PayoutCycle.objects.select_related("outlet")), "swiggy")  # the analytics view agrees
        t = a["total"]
        self.assertEqual((a["sections"][0]["label"], t["values"][a["sections"][0]["id"]]["value"], a["columns"][0]["values"][a["sections"][0]["id"]]["value"]), ("Gross sales", 1125, 1125))
        rows = self.api.get(self.url.replace("book/pdf", "statements")).json()["groups"][0]["rows"]
        self.assertEqual([(r["label"], r["values"][str(c["id"])]) for r in rows], [("Gross sales", 125), ("(A) Total Customer Paid", 100)])
        PayoutCycle.objects.filter(pk=c["id"]).update(breakdown=[{"id": "gross_order_value", "label": "Gross order value (A)", "value": 125}])
        only = share._statement_groups([PayoutCycle.objects.select_related("outlet").get(pk=c["id"])])[0]
        self.assertEqual([r["label"] for r in only["rows"].values()], ["Gross order value (A)"])  # a statement with its own gross line gets no second one
        PayoutCycle.objects.filter(pk=c["id"]).update(breakdown=PayoutCycle.objects.exclude(pk=c["id"]).first().breakdown)
        self.assertEqual((t["net_base"], t["gross_base"]), (900, 1125))
        book = load_workbook(io.BytesIO(self.api.get(self.url.replace("book/pdf", "book") + "&basis=gross").content))
        self.assertEqual([x.value for x in book["Summary"][1]][-3:], ["Gross sales", "Net payout", "% of gross sales"])
        self.assertEqual([x.value for x in book["Summary"][2]][-3:], [1125, 540, 48])
        sheet = book.worksheets[1]
        self.assertEqual([x.value for x in sheet[6]][1:3], ["Amount", "% of gross sales"])
        self.assertEqual([x.value for x in sheet[sheet.max_row]][:3] + [x.value for x in sheet[sheet.max_row]][-2:], ["Net payout", 60, 48, 540, 48])
        with mock.patch.object(share, "build_statement_pdf", return_value=b"%PDF") as build:
            self.api.get(self.url + "&basis=gross")
        self.assertEqual(build.call_args.args[4], "gross")

    def test_hyperpure_can_be_left_out(self):
        PayoutCycle.objects.filter(pk=self.cycles[1].id).update(platform_id="zomato", net_payout=0, breakdown=[
            {"id": "net_order_value_subtotal", "label": "Net order value (A+B)", "value": 100, "items": []},
            {"id": "hyperpure_purchases", "label": "Hyperpure purchases (H)", "value": -80, "items": [{"label": "Spends on Hyperpure orders", "value": -80}]},
            {"id": "est_net_payout_soa_v2", "label": "Estimated net payout", "value": 0, "items": []}])
        at = self.url.replace("book/pdf", "statements")
        get = lambda extra: next(g for g in self.api.get(at + extra).json()["groups"] if g["platform"] == "zomato")
        with_it, without = get(""), get("&hyperpure=0")
        cid = str(self.cycles[1].id)
        self.assertEqual((with_it["cycles"][0]["net_payout"], with_it["net_label"], with_it["hyperpure"], len(with_it["rows"])), (0, "Net payout", -80, 4))
        self.assertEqual((without["cycles"][0]["net_payout"], without["cycles"][0]["net_base"], without["net_label"]), (80, 100, "Net payout without Hyperpure"))
        self.assertEqual([(r["label"], r["values"][cid]) for r in without["rows"]], [("Gross sales", 100), ("Net order value (A+B)", 100), ("Estimated net payout without Hyperpure", 80)])
        self.assertEqual(PayoutCycle.objects.get(pk=cid).net_payout, 0)  # nothing is saved
        swiggy = next(g for g in self.api.get(at + "&hyperpure=0").json()["groups"] if g["platform"] == "swiggy")
        self.assertEqual((swiggy["net_label"], swiggy["hyperpure"]), ("Net payout", 0))
        self.assertEqual(self.api.get(self.url + "&hyperpure=0").content[:4], b"%PDF")
        book = load_workbook(io.BytesIO(self.api.get(self.url.replace("book/pdf", "book") + "&hyperpure=0").content))
        self.assertEqual(book["Summary"]["H1"].value, "Net payout without Hyperpure")
        self.assertTrue(any("₹80" in str(r[0].value) for r in book["Summary"].iter_rows()))

    def test_the_download_is_a_pdf_and_needs_access(self):
        got = self.api.get(self.url)
        self.assertEqual((got.status_code, got["Content-Type"], got.content[:4]), (200, "application/pdf", b"%PDF"))
        self.assertIn("statement---co-payout-statement-2026-11-30.pdf", got["Content-Disposition"])
        self.assertEqual(self.api.get(self.url.replace("2026-11", "2025-11")).status_code, 400)
        self.assertEqual(self.api.get(self.url.replace("start=2026-11-01", "start=x")).status_code, 400)
        self.api.force_authenticate(get_user_model().objects.create_user("stranger2", password="x"))
        self.assertIn(self.api.get(self.url).status_code, (403, 404))
