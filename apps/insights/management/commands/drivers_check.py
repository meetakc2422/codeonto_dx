import math
from datetime import date, timedelta

from django.core.management.base import BaseCommand

from apps.insights import ad_loader, drivers
from apps.insights.ad_model import Day
from apps.outlets.models import BrandOutlet, Client

NAMES = {"discount": "discount share (+10 points)", "rating": "rating (+0.1)", "prep": "prep time (+5 min)", "offline": "time offline (+10 points)",
         "stock": "stock-out hours (+1 hour)", "views": "total views (+10%)", "spend": "ad spend (+50%)"}
STEP = {"discount": 0.10, "rating": 0.1, "prep": 5.0, "offline": 0.10, "stock": 1.0}


class Command(BaseCommand):
    help = "Can orders be predicted from their drivers, and does ad spend add anything? Backtested on the last 7 and 14 days. Reads only."

    def add_arguments(self, parser):
        parser.add_argument("--client", type=int, required=True)
        parser.add_argument("--days", type=int, default=180)
        parser.add_argument("--end", help="Last day to use (default: 2 days ago)")

    def handle(self, *args, **o):
        w = self.stdout.write
        client = Client.objects.get(id=o["client"])
        end = date.fromisoformat(o["end"]) if o["end"] else date.today() - timedelta(days=2)
        outlets = list(BrandOutlet.objects.filter(brand__client=client, is_active=True).select_related("brand"))
        series = ad_loader.drivers_days_for(outlets, end, o["days"])
        have = {f: sum(1 for days in series.values() if any(getattr(d, f) is not None for d in days)) for f in ("impressions", "discount", "rating", "prep", "offline", "stock", "ad_views")}
        w(f"{client.name}: {len(series)} outlet-apps with orders and ad spend, history to {end}. Outlet-apps that have each figure: " + ", ".join(f"{k} {v}" for k, v in have.items()))
        cmp = drivers.compare(series)
        w("\nHOW WELL EACH MODEL PREDICTED THE HIDDEN DAYS (error on outlet-week orders: sum of misses / sum of actual orders; lower is better)")
        w("  model               " + "".join(f"| hidden {h} days (outlet-weeks)  " for h in drivers.WINDOWS))
        for name in drivers.ORDER:
            cells = []
            for h in drivers.WINDOWS:
                r = cmp["windows"][h].get(name)
                cells.append(f"{r['wape']:6.1%} ({r['outlet_weeks']:3d})           " if r else "not enough days           ")
            w(f"  {name:19s} " + "".join(f"| {c}" for c in cells))
        a = cmp["adds"]
        say = lambda v: "could not be tested" if v is None else ("yes" if v else "no")
        w("\nWHAT ADDS (a model must beat the one without it by at least 2% on the hidden days, in every window tested)")
        w(f"  the drivers beat the plain average:          {say(a['drivers'])}")
        w(f"  total views add to the drivers:              {say(a['views'])}")
        w(f"  ad spend adds to the drivers:                {say(a['spend'])}")
        w(f"  ad spend adds once views are in:             {say(a['spend_beyond_views'])}")
        ff = drivers.full_fit(series)
        if ff:
            w(f"\nWHAT EACH INPUT DOES TO ORDERS (all-in model, {ff['units']} outlet-apps, {ff['rows']} outlet-days; t above 2 means unlikely to be chance)")
            for f, r in ff["inputs"].items():
                chg = r["effect"] * STEP[f] if f in STEP else r["effect"] * math.log(1.1) if f == "views" else 0.0
                if f == "spend":
                    w(f"  {NAMES[f]:30s} t = {r['t']:5.1f}   (a curve, not one number: see the ads section of ad_whatif)")
                else:
                    w(f"  {NAMES[f]:30s} {chg:+7.1%} orders   t = {r['t']:5.1f}")
        total = {k: [Day(d.day, d.impressions, d.spend, 0.0) for d in days if d.impressions is not None] for k, days in series.items()}
        ads = {k: [Day(d.day, d.ad_views, d.spend, 0.0) for d in days if d.ad_views is not None] for k, days in series.items()}
        ch = drivers.views_chain({k: v for k, v in total.items() if v}, {k: v for k, v in ads.items() if v})
        if ch:
            w(f"\nDO TOTAL VIEWS RISE WITH SPEND? ({ch['series']} outlet-apps)")
            w(f"  +Rs100 a day: views from ads {ch['ad_gain']:+.1%} (t = {ch['ad_t']:.1f}); total views {ch['total_gain']:+.1%} (t = {ch['total_t']:.1f})")
            if ch["per_ad_view"] is not None:
                r = ch["per_ad_view"]
                if r > 1.0:
                    note = ("; suspicious: an extra ad view cannot bring more than one extra view, so spend and total views are moving together for another reason "
                            "(for example outlets growing), and this does not show that ads create the views")
                elif r < 0.5:
                    note = "; the extra ad views are mostly people who would have seen the store anyway"
                else:
                    note = "; about half or more of the extra ad views look like new views"
                w(f"  each extra ad view comes with {r:.2f} extra total views" + note)
        w("\nRead with care: a model that predicts sales well still does not prove that ad spend causes them. Short history (about 4 weeks) makes every result provisional.")
