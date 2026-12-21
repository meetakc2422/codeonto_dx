from datetime import date, timedelta

from django.core.management.base import BaseCommand

from apps.insights import ad_loader, ad_model
from apps.outlets.models import BrandOutlet, Client


class Command(BaseCommand):
    help = "What would more ad spend do? A regression per outlet and app on its own daily history. Reads only; changes nothing."

    def add_arguments(self, parser):
        parser.add_argument("--client", type=int, required=True, help="Client id")
        parser.add_argument("--target", type=float, default=10.0, help="Orders to add, in percent (default 10)")
        parser.add_argument("--days", type=int, default=180, help="Days of history to use (default 180)")
        parser.add_argument("--end", help="Last day to use, YYYY-MM-DD (default: 2 days ago)")

    def handle(self, *args, **o):
        client = Client.objects.get(id=o["client"])
        end = date.fromisoformat(o["end"]) if o["end"] else date.today() - timedelta(days=2)
        outlets = list(BrandOutlet.objects.filter(brand__client=client, is_active=True).select_related("brand"))
        series = ad_loader.days_for(outlets, end, o["days"])
        pct = o["target"] / 100
        self.stdout.write(f"{client.name}: {len(outlets)} outlets, {len(series)} outlet-apps with orders and ad spend, history to {end}. Target: +{o['target']:g}% orders.\n")
        counts, rows = {}, []
        for (out, p), days in series.items():
            f = ad_model.fit(days)
            t = ad_model.trust(f)
            counts[f.verdict if f.verdict != "ok" else "usable"] = counts.get(f.verdict if f.verdict != "ok" else "usable", 0) + 1
            rows.append((out, p, f, t))
        self.stdout.write("HOW MANY CAN BE ANSWERED")
        for k, n in sorted(counts.items(), key=lambda x: -x[1]):
            self.stdout.write(f"  {n:3d}  {k}")
        self.stdout.write("")
        ok = [r for r in rows if r[2].verdict == "ok"]
        self.stdout.write("OUTLETS WITH AN ANSWER (best return first)")
        self.stdout.write("outlet · app | days | spend/day | orders/day | +orders per extra Rs100/day | extra spend/day for target (range) | trust | backtest")
        ok.sort(key=lambda r: -r[2].extra_orders(100))
        for out, p, f, t in ok:
            need = f.avg_orders * pct
            mid, lo, hi = f.spend_for(need), f.spend_for(need, 1.96), f.spend_for(need, -1.96)
            rng = ("Rs%s (Rs%s to %s)" % (f"{mid:,.0f}", f"{lo:,.0f}" if lo is not None else "?", f"{hi:,.0f}" if hi is not None else "more than history shows")) if mid is not None else "beyond the spend this outlet has tried"
            bt = f.backtest
            btx = (f"{len(bt['folds'])} x 28 days: last one predicted {bt['predicted']:.0f}, actual {bt['actual']:.0f}; off by {bt['mean_abs_total_error']:.0%} on average; {'beats' if bt['beats_naive'] else 'does not beat'} the plain average") if bt else "too little history to test"
            self.stdout.write(f"{out.brand.name} · {out.outlet_name} · {p} | {f.days} | Rs{f.avg_spend:,.0f} | {f.avg_orders:.1f} | {f.extra_orders(100):+.2f} (t {f.t:.1f}) | {rng} | {t} | {btx}")
        self.stdout.write("\nNOT ANSWERED, AND WHY")
        for out, p, f, t in rows:
            if f.verdict != "ok":
                self.stdout.write(f"{out.brand.name} · {out.outlet_name} · {p}: {f.verdict}")
        self.stdout.write("\nRead with care: a model on past data cannot tell spend that caused orders from spend raised on busy days. Treat a good result as a hypothesis to test by raising spend on purpose at one outlet for two weeks.")
