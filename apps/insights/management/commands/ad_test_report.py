from datetime import date, timedelta

from django.core.management.base import BaseCommand

from apps.consult.rules import SALES_KPI
from apps.insights import ad_loader, ad_test

LABELS = {"orders": "total orders", "sales": "sales", "ad_spend": "ad spend (Rs)", "ad_impressions": "views from ads", "ad_orders": "orders credited to ads",
          "ad_sales": "sales credited to ads", "discount": "discount given (Rs)", "sales_after_ads": "sales minus ad spend (Rs)"}


class Command(BaseCommand):
    help = "Read the result of the live ad spend test from its plan file. Reads figures only; changes nothing."

    def add_arguments(self, parser):
        parser.add_argument("--plan", required=True)
        parser.add_argument("--margin", type=float, help="What one extra order earns you, in rupees after food, packaging and commissions")

    def handle(self, *args, **o):
        w = self.stdout.write
        plan = ad_test.load_plan(o["plan"])
        start, end = date.fromisoformat(plan["start"]), date.fromisoformat(plan["end"])
        ids = [p[side]["id"] for p in plan["pairs"] for side in ("treated", "control")]
        kp = {"orders": "delivered_orders", "sales": SALES_KPI[plan["platform"]], "ad_spend": "ad_spend", "ad_impressions": "ad_impressions",
              "ad_orders": "ad_orders", "ad_sales": "ad_sales", "discount": "discount_given"}
        data = ad_loader.daily_for(ids, plan["platform"], start - timedelta(days=plan["baseline_days"]), end, kp)
        last = max((d for by in data["orders"].values() for d in by), default=None)
        w(f"{plan['client']['name']} on {plan['platform']}: test {plan['start']} to {plan['end']}, budget raised {('by %.0f%%' % plan['dose_pct']) if plan.get('dose_pct') else ('by Rs%.0f a day' % plan['dose'])} at {len(plan['pairs'])} planned pairs. Figures to {last}.")
        if last is None or last < end + timedelta(days=2):
            w("  Warning: the last two days of the test may be incomplete (discounts and ad figures arrive about two days late). Run again in a few days for the final answer.")
        res = ad_test.analyse(plan, data, o["margin"])
        w(f"  Pairs used: {res['pairs_used']} of {res['pairs_planned']} ({res['dropped']} dropped for too few days of figures).\n")
        c = res["compliance"]
        w(f"DID THE BUDGET RISE? Treated outlets spent Rs{c['extra_spend']:,.0f} a day more than the controls (plan: Rs{c['dose']:,.0f}). {'Yes.' if c['ok'] else 'NO: do not read the results.'}\n")
        w("EFFECT AT A TREATED OUTLET AGAINST ITS MATCHED CONTROL (percent change, one number per pair so big and small outlets count the same; 95% range; p is the chance luck alone does this well)")
        for m, r in res["metrics"].items():
            rl = r.get("rel")
            if rl:
                w(f"  {LABELS.get(m, m):28s} {rl['pct']:+8.1%}   range {rl['low']:+.1%} to {rl['high']:+.1%}   p = {rl['p']:.3f}   ({rl['pairs']} pairs)")
        w("\nIN ABSOLUTE TERMS, PER OUTLET PER DAY (big outlets weigh more here)")
        for m, r in res["metrics"].items():
            w(f"  {LABELS.get(m, m):28s} {r['effect']:+10.2f}   range {r['low']:+.2f} to {r['high']:+.2f}   p = {r['p']:.3f}")
        w("\nWHAT IT MEANS")
        for line in res["verdict"]:
            w(f"  {line}")
        w("\nThe test is small, so a true lift of less than about 15 to 20% in total orders can show up as 'no clear change'. Read the range, not just the verdict.")
