from types import SimpleNamespace

from django.test import SimpleTestCase

from .ads import cycle_numbers
from .kept import split


def section(sid, value, *items):
    return {"id": sid, "value": value, "items": [{"label": label, "value": v} for label, v in items]}


class Split(SimpleTestCase):
    def test_zomato_statement(self):
        got = split(SimpleNamespace(platform_id="zomato", breakdown=[
            section("gross_order_value", 1100, ("Item subtotal", 1000), ("Packaging charges", 50), ("Total GST collected from customers", 50)),
            section("discounts_and_promotions", -100, ("Restaurant discount (Promos)", -100)),
            section("net_order_value_subtotal", 1000),
            section("service_fee", -200, ("Base service fee", -200)),
            section("investments_in_growth_v2", -80, ("Online ordering ads (including 18% GST)", -80)),
            section("tax_deductions_v2", -90, ("GST on service and payment mechanism fees @18%", -40), ("GST paid by Zomato on behalf of the restaurant u/s 9(5) of GST", -50)),
            section("hyperpure_purchases", -300, ("Spends on Hyperpure orders", -300)),
            section("est_net_payout_soa_v2", 330),
        ]))
        self.assertEqual(got, {"sales": 1050, "discounts": -100, "fees": -200, "ads": -80, "taxes": -40, "other": 0, "outside": -300})
        self.assertEqual(sum(got.values()), 330)  # every rupee of the statement is somewhere

    def test_swiggy_statement(self):
        got = split(SimpleNamespace(platform_id="swiggy", breakdown=[
            section("total_customer_paid", 900, ("Item total", 1000), ("Restaurant Discounts (Coupon based)", -100)),
            section("total_fees", -200, ("Commission", -200)),
            section("complaint_cancellation_charges", -30, ("Charges", -30)),
            section("other_charges_refunds", -520, ("Display Ads/Topicals (Swiggy)", -20), ("DINEOUT_ADVANCE", -500)),
        ]))
        self.assertEqual(got, {"sales": 1000, "discounts": -100, "fees": -200, "ads": -20, "taxes": 0, "other": -30, "outside": -500})

    def test_ads_page_reads_both_zomato_layouts(self):
        new = [section("gross_order_value", 1100, ("Item subtotal", 1000), ("Total GST collected from customers", 100)),
               section("discounts_and_promotions", -150, ("Restaurant discount (Promos)", -150))]
        old = [section("total_order_value", 850, ("Item total", 1000), ("Restaurant discount (Promos)", -150))]
        for breakdown in (new, old):
            got = cycle_numbers(SimpleNamespace(platform_id="zomato", breakdown=breakdown, delivered_orders=2, order_count=2, net_payout=500))
            self.assertEqual((got["order_value"], got["discounts"]), (1000, 150))
