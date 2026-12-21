import os
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from apps.consult.rules import SALES_KPI
from apps.insights import ad_loader, ad_test
from apps.outlets.models import BrandOutlet, Client


class Command(BaseCommand):
    help = ("Plan the live ad spend test: pick matched pairs of outlets, flip a seeded coin in each pair for who gets the extra daily ad spend, "
            "and save the plan to a file. Reads figures only; changes nothing in the database.")

    def add_arguments(self, parser):
        parser.add_argument("--client", type=int, required=True)
        parser.add_argument("--start", required=True, help="First day of the test, YYYY-MM-DD (a Monday is best)")
        parser.add_argument("--days", type=int, default=21)
        parser.add_argument("--pairs", type=int, default=40, help="Pairs wanted (fewer are used if not enough outlets match)")
        parser.add_argument("--dose-pct", type=float, default=50.0, help="Raise each treated outlet's ad budget by this percent (default 50; at least Rs50 a day)")
        parser.add_argument("--dose", type=float, help="Instead, raise every treated outlet by this flat amount a day, in rupees")
        parser.add_argument("--platform", default="zomato", choices=["zomato", "swiggy"])
        parser.add_argument("--seed", type=int, default=2027, help="Seed of the coin flips; the same seed gives the same plan")
        parser.add_argument("--exclude", default="", help="Outlet ids to leave out, comma separated (outages, plans running, planned changes)")
        parser.add_argument("--out", help="Plan file (default ad_tests/client_ID_START.json)")

    def handle(self, *args, **o):
        w = self.stdout.write
        client = Client.objects.get(id=o["client"])
        start = date.fromisoformat(o["start"])
        end = min(date.today() - timedelta(days=2), start - timedelta(days=1))
        exclude = {int(x) for x in o["exclude"].split(",") if x.strip()}
        outlets = list(BrandOutlet.objects.filter(brand__client=client, is_active=True).select_related("brand"))
        data = ad_loader.daily_for([x.id for x in outlets], o["platform"], end - timedelta(days=ad_test.BASELINE_DAYS - 1), end,
                                   {"orders": "delivered_orders", "spend": "ad_spend", "given": "discount_given", "sales": SALES_KPI[o["platform"]]})
        features = {}
        for x in outlets:
            orders, spend = data["orders"].get(x.id, {}), data["spend"].get(x.id, {})
            if not orders:
                continue
            sales, given = data["sales"].get(x.id, {}), data["given"].get(x.id, {})
            both = [d for d in sales if d in given and sales[d] + given[d] > 0]
            share = sum(given[d] for d in both) / sum(sales[d] + given[d] for d in both) if both else 0.0
            features[x.id] = {"name": f"{x.brand.name} · {x.outlet_name}", "area": x.area or "", "address": (x.address or "").replace("\n", " ")[:70],
                              "platform_id": str(getattr(x, f"{o['platform']}_id") or ""), "city": x.city or "", "orders": sum(orders.values()) / len(orders),
                              "spend": sum(spend.values()) / len(spend) if spend else 0.0, "discount": share, "days": len(orders),
                              "spend_days": sum(1 for v in spend.values() if v > 0)}
        ok = ad_test.eligible(features, exclude)
        w(f"{client.name} on {o['platform']}: {len(outlets)} outlets, {len(features)} with figures, {len(ok)} can join (need {ad_test.MIN_DAYS}+ days of orders, "
          f"{ad_test.MIN_SPEND_DAYS}+ days with ad spend, {ad_test.MIN_ORDERS}+ orders a day, and not in the exclude list).")
        if len(ok) < 8:
            raise CommandError("Fewer than 8 outlets can join: too few for a test. Wait for more history or use another client.")
        pairs = ad_test.pick_pairs(ok, o["pairs"], o["seed"])
        avg_dose = ad_test.assign_doses(pairs, None if o["dose"] is not None else o["dose_pct"], o["dose"])
        plan = ad_test.make_plan({"id": client.id, "name": client.name}, o["platform"], start, o["days"], avg_dose, o["seed"], pairs, None if o["dose"] is not None else o["dose_pct"])
        path = o["out"] or f"ad_tests/client_{client.id}_{start.isoformat()}.json"
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        ad_test.save_plan(plan, path)
        bal = ad_test.balance(pairs)
        w(f"\n{len(pairs)} pairs picked (the best-matched first). Test: {plan['start']} to {plan['end']} ({plan['days']} days), {('budget +%.0f%%' % plan['dose_pct']) if plan['dose_pct'] else ('flat +Rs%.0f a day' % plan['dose'])} (about Rs{plan['dose']:,.0f} a day on average). Plan saved to {path}")
        w("\nHOW ALIKE THE TWO GROUPS CAME OUT (they should be close)")
        w(f"  orders a day:   treated {bal['orders']['treated']:.2f}   control {bal['orders']['control']:.2f}")
        w(f"  ad spend a day: treated Rs{bal['spend']['treated']:,.0f}   control Rs{bal['spend']['control']:,.0f}")
        w(f"  discount share: treated {bal['discount']['treated']:.1%}   control {bal['discount']['control']:.1%}")
        left = len(ok) - 2 * len(pairs)
        w(f"  {left} eligible outlets were left out: no partner close enough (orders within x{ad_test.MAX_ORDER_RATIO}, ad spend within x{ad_test.MAX_SPEND_RATIO}) or beyond the {o['pairs']} pairs wanted.")
        def who(p):
            return f"{p['name']} · {p['area'] or p['city']} (Zomato id {p['platform_id']}; outlet id {p['id']}) {p['address']}"
        w(f"\nRAISE THE DAILY AD BUDGET AT THESE {len(pairs)} OUTLETS, from {plan['start']} to {plan['end']}")
        for i, p in enumerate(pairs, 1):
            t = p["treated"]
            w(f"  {i:2d}. {who(t)}: {t['orders']:.1f} orders a day, now about Rs{t['spend']:,.0f} -> about Rs{t['spend'] + t['dose']:,.0f} a day (raise by Rs{t['dose']:,.0f})")
        w(f"\nLEAVE THESE {len(pairs)} OUTLETS EXACTLY AS THEY ARE (each is matched to the same number above)")
        for i, p in enumerate(pairs, 1):
            c = p["control"]
            w(f"  {i:2d}. {who(c)}: {c['orders']:.1f} orders a day, about Rs{c['spend']:,.0f} a day")
        w("\nRULES FOR THE TEST: change nothing else at any of these outlets (discounts, menu, photos, timings, other ads). "
          "Keep the same budget the whole time. If an outlet goes offline for days, note it. Afterwards, wait 3 days for the figures to arrive, then run ad_test_report.")
