from types import SimpleNamespace

from django.test import SimpleTestCase

from .ads import cycle_numbers


def section(sid, value, *items):
    return {"id": sid, "value": value, "items": [{"label": label, "value": v} for label, v in items]}


class Layouts(SimpleTestCase):
    def test_ads_page_reads_both_zomato_layouts(self):
        new = [section("gross_order_value", 1100, ("Item subtotal", 1000), ("Total GST collected from customers", 100)),
               section("discounts_and_promotions", -150, ("Restaurant discount (Promos)", -150))]
        old = [section("total_order_value", 850, ("Item total", 1000), ("Restaurant discount (Promos)", -150))]
        for breakdown in (new, old):
            got = cycle_numbers(SimpleNamespace(platform_id="zomato", breakdown=breakdown, delivered_orders=2, order_count=2, net_payout=500))
            self.assertEqual((got["order_value"], got["discounts"]), (1000, 150))
