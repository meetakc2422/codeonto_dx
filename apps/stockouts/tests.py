"""Top-seller loss estimate from order history."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from django.test import SimpleTestCase
from django.utils import timezone

from apps.insights.models import ItemSalesDaily
from apps.orders.models import OrderLine
from apps.outlets.tests import Base as OutletsBase

from . import loss
from .models import StockOut

IST = loss.IST


class ExpectedLoss(SimpleTestCase):
    RATE = {"Lunch": 4.0, "Dinner": 8.0}

    def test_counts_only_hours_out_inside_each_meal(self):
        now = datetime(2026, 11, 11, 14, 0, tzinfo=IST)  # 2 pm: halfway through Lunch (12-4)
        out = loss.expected_loss(self.RATE, datetime(2026, 11, 11, 12, 0, tzinfo=IST), now, 500)
        self.assertEqual(out["units"], 2.0)  # 4 units x 2 of 4 hours
        self.assertEqual((out["high"], out["low"]), (1000, 400))  # low end = 40%

    def test_started_before_today_counts_only_today(self):
        now = datetime(2026, 11, 11, 20, 0, tzinfo=IST)
        out = loss.expected_loss(self.RATE, datetime(2026, 11, 8, 9, 0, tzinfo=IST), now, 100)
        self.assertEqual(out["units"], 4.0 + 2.0)  # all of Lunch, then 1 of Dinner's 4 hours (8 x 1/4 = 2)

    def test_no_price_gives_units_but_no_rupees(self):
        now = datetime(2026, 11, 11, 14, 0, tzinfo=IST)
        out = loss.expected_loss(self.RATE, datetime(2026, 11, 11, 12, 0, tzinfo=IST), now, None)
        self.assertEqual((out["units"], out["high"], out["low"]), (2.0, None, None))

    def test_after_midnight_belongs_to_the_previous_service_day(self):
        self.assertEqual(loss.service_day(datetime(2026, 11, 11, 1, 0, tzinfo=IST)), date(2026, 11, 10))
        self.assertEqual(loss.service_day(datetime(2026, 11, 11, 6, 0, tzinfo=IST)), date(2026, 11, 11))


class TopSellers(OutletsBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        o, today = cls.mine, loss.service_day(timezone.now())
        lines = []
        for i in range(1, 21):  # 20 days of a best seller (3 at dinner) and a rarely ordered item
            d = today - timedelta(days=i)
            placed = datetime.combine(d, datetime.min.time(), tzinfo=IST) + timedelta(hours=20)
            lines.append(OrderLine(outlet=o, platform=cls.platform, order_id=f"a{i}", placed_at=placed, order_date=d, mealtime="Dinner",
                                   status="Delivered", item_name="Hit Burger", quantity=3))
        lines.append(OrderLine(outlet=o, platform=cls.platform, order_id="r1", placed_at=timezone.now(), order_date=today - timedelta(days=2),
                               mealtime="Dinner", status="Delivered", item_name="Rare Dish", quantity=1))
        lines.append(OrderLine(outlet=o, platform=cls.platform, order_id="x1", placed_at=timezone.now(), order_date=today - timedelta(days=1),
                               mealtime="Dinner", status="Rejected", rejection_reason="Items out of stock", item_name="Hit Burger",
                               quantity=1, order_subtotal=Decimal("450")))
        OrderLine.objects.bulk_create(lines)
        ItemSalesDaily.objects.create(outlet=o, platform=cls.platform, item_name="Hit Burger", day=today - timedelta(days=1), quantity=3,
                                      unit_price=Decimal("400"))
        now = timezone.now()
        cls.out = StockOut.objects.create(category="Burgers", outlet=o, platform=cls.platform, item_name="Hit Burger", log_date=today,
                                          first_detected_at=now - timedelta(hours=2), last_detected_at=now)
        cls.rare = StockOut.objects.create(category="Burgers", outlet=o, platform=cls.platform, item_name="Rare Dish", log_date=today,
                                           first_detected_at=now - timedelta(hours=2), last_detected_at=now)

    def test_only_best_sellers_are_valued(self):
        res = loss.top_sellers_out([self.out, self.rare], timezone.now())
        self.assertEqual([i["item_name"] for i in res["items"]], ["Hit Burger"])  # the rare dish gets no figure
        item = res["items"][0]
        self.assertTrue(item["enough_history"])
        self.assertEqual(item["price"], 400.0)
        self.assertLessEqual(item["low"], item["high"])
        self.assertEqual(item["day_high"], 1200)  # a whole normal day: 3 burgers at dinner x ₹400
        self.assertEqual(item["day_low"], 480)    # the low end keeps 40% of it

    def test_best_selling_follows_the_dates(self):
        from io import BytesIO

        from openpyxl import load_workbook

        api, url, now = self.as_user(self.owner), f"/api/brands/{self.brand_a.pk}/stock-outs", timezone.now()
        today = now.astimezone(IST).date()

        def episode(item, days_ago, hours, platform=None):
            at = datetime.combine(today - timedelta(days=days_ago), datetime.min.time(), tzinfo=IST) + timedelta(hours=10)
            return StockOut.objects.create(category="Burgers", outlet=self.mine, platform_id=platform or self.platform.pk, item_name=item, log_date=at.date(), first_detected_at=at,
                                           last_detected_at=at, restored_at=at + timedelta(hours=hours), is_active=False, downtime_minutes=hours * 60)
        episode("Hit Burger", 10, 3)
        episode("Hit Burger", 40, 5)  # before the month
        episode("Rare Dish", 10, 3)
        episode("Hit Burger", 10, 3, "swiggy" if self.platform.pk == "zomato" else "zomato")  # it sells on this app, not on the other
        month = {"status": "best", "start": (today - timedelta(days=29)).isoformat(), "end": today.isoformat()}
        got = api.get(url, month).json()
        self.assertEqual(sorted((r["item_name"], r["is_active"], r["in_period"]) for r in got), [("Hit Burger", False, True), ("Hit Burger", True, True)])
        old = {"start": (today - timedelta(days=41)).isoformat(), "end": (today - timedelta(days=39)).isoformat()}
        self.assertEqual([r["period_minutes"] for r in api.get(url, {**month, **old}).json()], [300])
        self.assertFalse(any(r["in_period"] for r in api.get(url, {**old, "status": "out"}).json()))  # out now, but not in those dates
        book = load_workbook(BytesIO(api.get(f"{url}/export", month).content))
        self.assertEqual(book.sheetnames[:2], ["Best sellers", "Summary"])
        rows = list(book["Best sellers"].iter_rows(min_row=2, values_only=True))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0][0], rows[0][1], rows[0][4], rows[0][9]), ("Hit Burger", "Burgers", 2, "Out of stock"))
        self.assertAlmostEqual(rows[0][5], sum(r["period_minutes"] for r in got) / 60, delta=0.1)
        self.assertNotIn("Best sellers", load_workbook(BytesIO(api.get(f"{url}/export", {**month, "status": "new"}).content)).sheetnames)

    def test_excel_has_a_city_outlet_sheet_with_best_sellers_and_a_day_wise_sheet(self):
        from io import BytesIO

        from openpyxl import load_workbook

        from apps.outlets.models import BrandOutlet

        BrandOutlet.objects.filter(pk=self.mine.pk).update(city="Agra", area="Agra Cantt")
        today = loss.service_day(timezone.now())
        res = self.as_user(self.owner).get(f"/api/brands/{self.brand_a.pk}/stock-outs/export", {"start": (today - timedelta(days=2)).isoformat(), "end": today.isoformat()})
        book = load_workbook(BytesIO(res.content))
        city = list(book["By city & outlet"].iter_rows(values_only=True))
        self.assertEqual(city[0][:4], ("City", "Subzone", "Outlet", "Platform"))
        mine = city[1]
        self.assertEqual((mine[0], mine[1]), ("Agra", "Agra Cantt"))
        self.assertEqual((mine[4], mine[5], mine[9]), (3, 3, 1))  # the base data's item plus these two; 1 of them a best seller
        self.assertIn("Hit Burger", mine[10])
        self.assertTrue(city[2][2].startswith("Agra total"))
        self.assertEqual(city[-1][2], "All outlets")
        days = [d for d in book["Day wise"].iter_rows(min_row=2, values_only=True) if d[1] == "Agra"]  # the other outlets have their own rows
        self.assertEqual(len(days), 3)  # every day of the three asked for, even those with nothing out
        self.assertEqual([d[5] for d in days], [0, 0, 3])
        self.assertEqual(days[-1][8], 1)
        self.assertIn("Hit Burger", days[-1][9])

    def test_rate_ignores_days_the_item_was_out(self):
        today = loss.service_day(timezone.now())
        rate, days = loss.meal_rates(self.mine.pk, "Hit Burger", today, set())
        self.assertEqual(days, 20)  # the outlet traded on 20 of the 30 days: the other 10 are not counted
        self.assertEqual(round(rate["Dinner"], 3), 3.0)  # 20 days x 3 units over those 20 traded days
        out_days = {today - timedelta(days=i) for i in range(1, 11)}  # out for 10 of those days
        rate2, days2 = loss.meal_rates(self.mine.pk, "Hit Burger", today, out_days)
        self.assertEqual(days2, days - 10)
        self.assertEqual(round(rate2["Dinner"], 3), 3.0)  # 30 units over the 10 in-stock traded days

    def _sibling_orders(self, first_ago: int, last_ago: int):
        today = loss.service_day(timezone.now())
        OrderLine.objects.bulk_create([OrderLine(outlet=self.sibling, platform=self.platform, order_id=f"q{i}", order_date=today - timedelta(days=i),
                                                 placed_at=datetime.combine(today - timedelta(days=i), datetime.min.time(), tzinfo=IST) + timedelta(hours=20),
                                                 mealtime="Dinner", status="Delivered", item_name="Hit Burger", quantity=3, unit_price=Decimal("400"))
                                       for i in range(last_ago, first_ago + 1)])
        now = timezone.now()
        return StockOut.objects.create(category="Burgers", outlet=self.sibling, platform=self.platform, item_name="Hit Burger", log_date=today,
                                       first_detected_at=now - timedelta(hours=2), last_detected_at=now)

    def test_an_outlet_with_no_recent_orders_gets_no_figure(self):
        out = self._sibling_orders(first_ago=20, last_ago=5)  # traded for two weeks, then nothing for the last 4 days
        res = loss.top_sellers_out([out], timezone.now())
        self.assertEqual(res["items"], [])  # closed or paused: nothing it has out is costing sales
        self.assertEqual(res["inactive_outlets"], [self.sibling.pk])
        now = timezone.now()
        today = loss.service_day(now)
        period = loss.period_loss([out], today, today, now, now - timedelta(days=3))
        self.assertEqual(period["items"], [])
        self.assertEqual(period["inactive_outlets"], [self.sibling.pk])

    def test_an_outlet_that_traded_yesterday_still_gets_a_figure(self):
        out = self._sibling_orders(first_ago=20, last_ago=1)
        res = loss.top_sellers_out([out], timezone.now())
        self.assertEqual([i["item_name"] for i in res["items"]], ["Hit Burger"])
        self.assertEqual(res["inactive_outlets"], [])

    def test_a_past_period_is_judged_as_of_its_last_day(self):
        out = self._sibling_orders(first_ago=20, last_ago=5)  # traded up to 5 days ago, then stopped
        now = timezone.now()
        today = loss.service_day(now)
        out.log_date = today - timedelta(days=6)  # the stock-out was while it was still trading
        out.first_detected_at = now - timedelta(days=6, hours=-2)
        out.restored_at = now - timedelta(days=6, hours=-6)
        period = loss.period_loss([out], today - timedelta(days=6), today - timedelta(days=6), now, now - timedelta(days=3))
        self.assertEqual(period["inactive_outlets"], [])  # it had orders in the 3 days up to that day

    def test_a_new_outlet_is_not_averaged_over_days_before_it_traded(self):
        today = loss.service_day(timezone.now())
        OrderLine.objects.bulk_create([OrderLine(outlet=self.sibling, platform=self.platform, order_id=f"n{i}", order_date=today - timedelta(days=i),
                                                 placed_at=datetime.combine(today - timedelta(days=i), datetime.min.time(), tzinfo=IST) + timedelta(hours=20),
                                                 mealtime="Dinner", status="Delivered", item_name="New Dish", quantity=2) for i in range(1, 9)])  # opened 8 days ago
        rate, days = loss.meal_rates(self.sibling.pk, "New Dish", today, set())
        self.assertEqual(days, 8)
        self.assertEqual(round(rate["Dinner"], 3), 2.0)  # 2 a day, not 16 units over 30 days

    def test_not_enough_history_gives_no_rupees(self):
        res = loss.top_sellers_out([StockOut(outlet=self.sibling, platform=self.platform, item_name="Hit Burger", log_date=date.today(),
                                             first_detected_at=timezone.now(), last_detected_at=timezone.now())], timezone.now())
        self.assertEqual(res["items"], [])  # nothing sold at this outlet, so it is not a best seller

    def test_period_loss_counts_best_sellers_over_the_range(self):
        now = timezone.now()
        today = loss.service_day(now)
        dinner = datetime.combine(today - timedelta(days=2), datetime.min.time(), tzinfo=IST) + timedelta(hours=19)  # all of Dinner, 2 days ago
        old = StockOut.objects.create(category="Burgers", outlet=self.mine, platform=self.platform, item_name="Hit Burger", log_date=today - timedelta(days=2),
                                      first_detected_at=dinner, last_detected_at=dinner, restored_at=dinner + timedelta(hours=4), is_active=False)
        res = loss.period_loss([old, self.out, self.rare], today - timedelta(days=29), today, now, now - timedelta(days=3))
        self.assertEqual([i["item_name"] for i in res["items"]], ["Hit Burger"])  # the rare dish gets no figure
        self.assertGreater(res["high"], 0)
        self.assertLessEqual(res["low"], res["high"])
        narrow = loss.period_loss([old, self.out], today, today, now, now - timedelta(days=3))  # a shorter period leaves the older stock-out out
        self.assertLess(narrow["high"], res["high"])

    def test_a_long_stock_out_counts_only_its_first_three_days(self):
        now = timezone.now()
        today = loss.service_day(now)
        start = datetime.combine(today - timedelta(days=15), datetime.min.time(), tzinfo=IST) + timedelta(hours=5)
        long_ep = StockOut.objects.create(category="Burgers", outlet=self.mine, platform=self.platform, item_name="Hit Burger", log_date=today - timedelta(days=15),
                                          first_detected_at=start, last_detected_at=start, restored_at=start + timedelta(days=12), is_active=False)
        three = StockOut(outlet=self.mine, platform=self.platform, item_name="Hit Burger", log_date=today - timedelta(days=15),
                         first_detected_at=start, last_detected_at=start, restored_at=start + timedelta(days=3), is_active=False)
        a = loss.period_loss([long_ep], today - timedelta(days=29), today, now, now - timedelta(days=3))
        b = loss.period_loss([three], today - timedelta(days=29), today, now, now - timedelta(days=3))
        self.assertEqual(a["high"], b["high"])  # 12 days out is valued the same as 3

    def test_a_tiny_loss_is_marked_negligible(self):
        now = timezone.now()
        today = loss.service_day(now)
        day = datetime.combine(today - timedelta(days=2), datetime.min.time(), tzinfo=IST)

        def episode(start_h, minutes):
            s = day + timedelta(hours=start_h)
            return StockOut(outlet=self.mine, platform=self.platform, item_name="Hit Burger", log_date=day.date(), category="Burgers",
                            first_detected_at=s, last_detected_at=s, restored_at=s + timedelta(minutes=minutes), is_active=False)

        def flags(ep):
            res = loss.period_loss([ep], today - timedelta(days=29), today, now, now - timedelta(days=3))
            return [e["negligible"] for it in res["items"] for e in it["episodes"]]

        self.assertEqual(flags(episode(19, 10)), [True])    # ten minutes of Dinner: under 5% of a normal day (3 sold at dinner)
        self.assertEqual(flags(episode(19, 240)), [False])  # all of Dinner: the whole day's sales

    def test_each_platform_is_valued_with_its_own_orders(self):
        from apps.masters.models import Platform

        swiggy = Platform.objects.get(code="swiggy")
        today = loss.service_day(timezone.now())
        lines = []
        for i in range(1, 21):  # Swiggy sells the same dish too, 3 at dinner a day
            d = today - timedelta(days=i)
            placed = datetime.combine(d, datetime.min.time(), tzinfo=IST) + timedelta(hours=20)
            lines.append(OrderLine(outlet=self.mine, platform=swiggy, order_id=f"s{i}", placed_at=placed, order_date=d, mealtime="Dinner",
                                   status="Delivered", item_name="Hit Burger", quantity=3, unit_price=Decimal("400")))
        OrderLine.objects.bulk_create(lines)
        rate_z, _ = loss.meal_rates(self.mine.pk, "Hit Burger", today, set(), "zomato")
        rate_s, _ = loss.meal_rates(self.mine.pk, "Hit Burger", today, set(), "swiggy")
        rate_all, _ = loss.meal_rates(self.mine.pk, "Hit Burger", today, set())
        self.assertEqual(round(rate_z["Dinner"], 3), 3.0)   # Zomato alone: 3 a day over its 20 traded days
        self.assertEqual(round(rate_s["Dinner"], 3), 3.0)   # Swiggy alone
        self.assertEqual(round(rate_all["Dinner"], 3), 6.0)  # mixing them would double the loss

    def test_swiggy_cancellations_for_stock_are_counted(self):
        from apps.masters.models import Platform

        swiggy = Platform.objects.get(code="swiggy")
        today = loss.service_day(timezone.now())
        OrderLine.objects.create(outlet=self.mine, platform=swiggy, order_id="sw1", placed_at=timezone.now(), order_date=today - timedelta(days=1),
                                 mealtime="Dinner", status="Cancelled", rejection_reason="Item out of stock", item_name="Hit Burger",
                                 quantity=1, order_subtotal=Decimal("300"))
        res = loss.rejected_for_stock([self.mine.pk], today - timedelta(days=30), today)
        self.assertEqual({k: res[k] for k in ("orders", "value")}, {"orders": 2, "value": 750})  # the Zomato one (450) and this one (300)
        self.assertEqual(res["by_platform"], {"swiggy": 1, "zomato": 1})

    def test_summary_has_the_period_loss(self):
        owner = self.as_user(self.owner).get(f"/api/brands/{self.brand_a.pk}/stock-outs/summary").json()
        self.assertIn("period_loss", owner)

    def test_rejections_for_stock_are_counted_once(self):
        today = loss.service_day(timezone.now())
        res = loss.rejected_for_stock([self.mine.pk], today - timedelta(days=30), today)
        self.assertEqual({k: res[k] for k in ("orders", "value")}, {"orders": 1, "value": 450})
        self.assertEqual(res["by_platform"], {"zomato": 1})
        self.assertEqual(loss.rejected_for_stock([self.sibling.pk], today - timedelta(days=30), today), {"orders": 0, "value": 0, "by_platform": {}, "by_outlet": []})

    def test_summary_carries_the_new_fields_and_respects_scope(self):
        url = f"/api/brands/{self.brand_a.pk}/stock-outs/summary"
        owner = self.as_user(self.owner).get(url).json()
        self.assertEqual(owner["stock_rejections"]["orders"], 1)
        self.assertEqual([i["item_name"] for i in owner["top_sellers_out"]["items"]], ["Hit Burger"])
        manager = self.as_user(self.manager).get(url).json()  # manager is assigned to "Mine" only: same outlet
        self.assertEqual(manager["stock_rejections"]["orders"], 1)
        other = self.as_user(self.other_owner).get(url)  # another client's login must not see this brand's figures
        self.assertNotEqual(other.status_code, 200)
        self.assertNotIn("stock_rejections", other.json() if other.status_code < 500 else {})

    def test_out_right_now_is_the_same_whatever_period_is_picked(self):
        today = loss.service_day(timezone.now())
        yday = (today - timedelta(days=1)).isoformat()
        base = f"/api/brands/{self.brand_a.pk}/stock-outs"
        client = self.as_user(self.owner)
        week = client.get(f"{base}/summary").json()
        past = client.get(f"{base}/summary?start={yday}&end={yday}").json()  # both stock-outs started today, after this period ended
        self.assertGreater(week["active"], 0)
        self.assertEqual(past["active"], week["active"])
        self.assertEqual(past["outlets_affected"], week["outlets_affected"])
        self.assertEqual([o["active"] for o in past["by_outlet"]], [o["active"] for o in week["by_outlet"]])
        self.assertEqual(len(client.get(f"{base}?start={yday}&end={yday}&status=active").json()), week["active"])  # the "Out now" tab lists them too
        self.assertEqual(past["events"], 0)  # the period's own history is still just that period
