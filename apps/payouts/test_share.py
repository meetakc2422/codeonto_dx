"""Sharing the payouts list: a PDF behind a short link, with totals that add up and no bank references."""

import tempfile
from datetime import date
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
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
        self.assertTrue(fee[1].endswith("90  15%"), fee)
        self.assertIn("    Base fee", [r[0] for r in rows])
        with override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp()):
            got = self.api.post(f"{self.url}?view=analytics&detail=1&start=2026-11-01&end=2026-11-30").json()
            self.assertIn("payout analytics", got["title"])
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
