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
        parser.add_argument("--list-all", action="store_true", help="Name every outlet-app that could not be answered")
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
        self.stdout.write("\nNOT ANSWERED, AND WHY (count by reason is above)")
        for out, p, f, t in rows[:0]:
            pass
        if not o["list_all"]:
            self.stdout.write("  (use --list-all to name each outlet-app)")
        else:
            for out, p, f, t in rows:
                if f.verdict != "ok":
                    self.stdout.write(f"{out.brand.name} · {out.outlet_name} · {p}: {f.verdict}")
        self._pooled(series, pct)
        self._ads(ad_loader.ad_days_for(outlets, end, o["days"]), pct)
        self.stdout.write("\nRead with care: a model on past data cannot tell spend that caused orders from spend raised on busy days. Treat a good result as a hypothesis to test by raising spend on purpose at one outlet for two weeks.")

    def _pooled(self, series, pct):
        w = self.stdout.write
        p = ad_model.fit_pooled({k: v for k, v in series.items()})
        w("\nALL OUTLETS TOGETHER (pooled: each outlet keeps its own baseline, one shared answer for how spend moves orders)")
        w(f"  outlet-apps used: {p.n_series}, outlet-days: {p.n_rows}")
        if not p.series:
            w(f"  Not answered: {p.verdict}")
            return
        w(f"  effect of spend, controlling for each day's overall demand: t = {p.t:.1f}; with weekday controls instead: t = {p.t_weekday:.1f}")
        if p.verdict != "ok":
            w(f"  Verdict: {p.verdict}")
        gains = sorted(p.gain(s, 100) for s in p.series)
        lo = sorted(p.gain(s, 100, -1.96) for s in p.series)
        hi = sorted(p.gain(s, 100, 1.96) for s in p.series)
        mid = lambda v: v[len(v) // 2]
        w(f"  +Rs100 a day on an outlet: about {mid(gains):+.1%} more orders (range {mid(lo):+.1%} to {mid(hi):+.1%}, middle outlet)")
        need = [p.spend_for(s, pct) for s in p.series]
        got = sorted(x for x in need if x is not None)
        w(f"  For +{pct:.0%} orders: {len(got)} of {len(need)} outlet-apps could get there within the spend they have already tried"
          + (f"; the middle one needs about Rs{got[len(got) // 2]:,.0f} more a day" if got else "") + ("" if p.verdict == "ok" else " (only meaningful if the verdict above is ok)"))
        bt = p.backtest
        if not bt:
            w("  Backtest: not enough days to test")
        else:
            m = bt["mae"]
            w(f"  Backtest on the last {bt['days']} days ({bt['series']} outlet-apps): predicted {bt['predicted']:.0f} orders, actual {bt['actual']:.0f} ({bt['total_error']:+.1%}).")
            w(f"    typical miss per outlet-day: model {m['model']:.2f} orders, same without spend {m['no_spend']:.2f}, plain average {m['naive']:.2f}")
            w(f"    spend {'adds' if bt['spend_helps'] else 'does not add'} predictive power (it {'cuts' if bt['spend_gain'] >= 0 else 'raises'} the typical miss by {abs(bt['spend_gain']):.1%}); model {'beats' if bt['beats_naive'] else 'does not beat'} the plain average")
        lc = p.lag_check
        if lc:
            w(f"  Timing check ({lc['series']} outlet-apps): effect on today's orders of spend today t = {lc['same_t']:.1f}, spend yesterday t = {lc['lag_t']:.1f}, spend tomorrow t = {lc['lead_t']:.1f}")
            w(f"    {lc['verdict']}")
        w("  Short history: the answer firms up as days accumulate. Treat it as a hypothesis for a live test.")

    def _ads(self, ad_series, pct):
        w = self.stdout.write
        w("\nADS ONLY: what the ad system itself records (views, orders and sales credited to ads), against spend")
        w("  Credited means the app saw an ad before the order. Some of those orders would have come anyway, so this is an upper limit on what ads add.")
        fits = ad_model.fit_credited(ad_series)
        for k, p in fits.items():
            label = ad_model.OUTCOMES[k]
            if not p.series:
                w(f"  {label}: not answered: {p.verdict}")
                continue
            gains = sorted(p.gain(s, 100) for s in p.series)
            lo = sorted(p.gain(s, 100, -1.96) for s in p.series)
            hi = sorted(p.gain(s, 100, 1.96) for s in p.series)
            mid = lambda v: v[len(v) // 2]
            bt = p.backtest
            btx = ("backtest: " + ("spend adds predictive power" if bt["spend_helps"] else "spend does not add predictive power") + f" (cuts the miss by {bt['spend_gain']:.1%})") if bt else "backtest: too few days"
            w(f"  {label}: {p.n_series} outlet-apps, t = {p.t:.1f}; +Rs100 a day gives about {mid(gains):+.1%} ({mid(lo):+.1%} to {mid(hi):+.1%}); {btx}" + ("" if p.verdict == "ok" else f"; {p.verdict}"))
        orders = fits["orders"]
        if orders.series:
            cpo = ad_model.cost_per_order(orders, ad_series)
            if cpo:
                w(f"  Cost of a credited order: Rs{cpo['average']:,.0f} on average; the extra orders from +Rs100 a day cost about Rs{cpo['extra']:,.0f} each (middle outlet)"
                  + ("; extra orders cost more than the average, which is what falling returns look like" if cpo["extra"] > cpo["average"] else "; extra orders cost less than the average, which is unusual: treat the effect with suspicion"))
            need = [orders.spend_for(s, pct) for s in orders.series]
            got = sorted(x for x in need if x is not None)
            w(f"  For +{pct:.0%} credited orders: {len(got)} of {len(need)} outlet-apps within the spend already tried" + (f"; the middle one needs about Rs{got[len(got) // 2]:,.0f} more a day" if got else ""))
            if orders.lag_check:
                w(f"  Timing: spend today t = {orders.lag_check['same_t']:.1f}, yesterday t = {orders.lag_check['lag_t']:.1f}, tomorrow t = {orders.lag_check['lead_t']:.1f}. For ads, acting on the same day is the expected pattern; a strong 'tomorrow' value would be the warning sign.")
        bc = ad_model.billing_check(ad_series)
        if bc:
            w(f"  How spend is billed ({bc['series']} outlet-apps): day-to-day variation of cost per 1,000 views {bc['cv_per_thousand_views']:.2f}, of cost per credited order {bc['cv_per_order']:.2f}. {bc['verdict']}")
