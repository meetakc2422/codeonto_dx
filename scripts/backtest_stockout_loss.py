# Backtest of the stock-out "sales lost" estimate. Read-only: it changes nothing.
# For each past day, predict each best seller's units with the app's own code (apps/stockouts/loss.py, using only earlier
# orders), then compare with what sold on days the dish was in stock. It does not test price or the 40% low-end assumption.
#
#   BRAND="frozen" python manage.py shell < scripts/backtest_stockout_loss.py      (part of a brand or client name, or a brand id)
import os
from collections import defaultdict
from datetime import timedelta
from django.db.models import Min, Max, Q, Sum
from apps.outlets.models import Brand, BrandOutlet
from apps.orders.models import OrderLine
from apps.stockouts import loss
from apps.stockouts.models import StockOut

def collect(ids):
    rows = []  # (outlet, item, platform, day, predicted, actual)
    for p in ("swiggy", "zomato"):
        base = OrderLine.objects.filter(outlet_id__in=ids, platform_id=p, status__in=loss.SOLD)
        span = base.aggregate(a=Min("order_date"), z=Max("order_date"))
        if not span["a"]:
            continue
        out = defaultdict(set)
        for o, i, a, r, last in StockOut.objects.filter(outlet_id__in=ids, platform_id=p).values_list("outlet_id", "item_name", "log_date", "restored_at", "last_detected_at"):
            d, end = a, (r or last).astimezone(loss.IST).date()
            while d <= end:
                out[(o, i)].add(d)
                d += timedelta(days=1)
        sold = {(r["outlet_id"], r["item_name"], r["order_date"]): float(r["u"]) for r in base.values("outlet_id", "item_name", "order_date").annotate(u=Sum("quantity"))}
        traded = loss.traded_days(ids, span["a"], span["z"] + timedelta(days=1), p)
        day = span["a"] + timedelta(days=14)
        while day <= span["z"]:
            top = loss._best_sellers(ids, day, p)
            pairs = {(o, i) for o, items in top.items() for i in items}
            rates = loss.rates_for(pairs, day, out, p) if pairs else {}
            for key, (per, n) in rates.items():
                if n >= loss.MIN_DAYS and day in traded.get(key[0], set()) and day not in out[key]:
                    rows.append((*key, p, day, sum(per.values()), sold.get((*key, day), 0.0)))
            day += timedelta(days=1)

    return rows


def report(name, groups):
    g = [(sum(x[4] for x in v), sum(x[5] for x in v)) for v in groups.values()]
    if not g:
        return print(name, "no data")
    pred, act = sum(a for a, _ in g), sum(b for _, b in g)
    miss = sum(abs(a - b) for a, b in g) / (act or 1)
    near = sum(abs(a - b) <= 0.5 * a for a, b in g) / len(g)
    print(f"{name}: {len(g)} cases | predicted {pred / len(g):.2f} units, sold {act / len(g):.2f} | average miss {miss:.0%} of sales | within 50% of prediction {near:.0%}")

def by(keyf):
    d = defaultdict(list)
    for r in rows:
        d[keyf(r)].append(r)
    return d

want = os.environ.get("BRAND", "").strip()
if not want:
    raise SystemExit('Say which brand: BRAND="name or id"')
match = Q(id=int(want)) if want.isdigit() else Q(name__icontains=want) | Q(client__name__icontains=want)
brands = list(Brand.objects.filter(match))
if not brands:
    print("No brand matches", want)
for b in brands:
    print(f"\n== {b.name} (id {b.id})")
    rows = collect(list(BrandOutlet.objects.filter(brand=b).values_list("id", flat=True)))
    if rows:
        days = sorted({r[3] for r in rows})
        print("test days", days[0], "to", days[-1], "| total predicted", round(sum(r[4] for r in rows)), "sold", round(sum(r[5] for r in rows)))
        print("dish-days with zero sales:", f"{sum(r[5] == 0 for r in rows) / len(rows):.0%}")
        print("low-selling dishes (under 1 a day):", f"{sum(r[4] < 1 for r in rows) / len(rows):.0%} of cases")
        report("one dish, one outlet, one day", by(lambda r: (r[0], r[1], r[2], r[3])))
        report("same, only dishes under 0.6 a day", {k: v for k, v in by(lambda r: (r[0], r[1], r[2], r[3])).items() if v[0][4] < 0.6})
        report("one dish, one outlet, one week", by(lambda r: (r[0], r[1], r[2], (r[3] - days[0]).days // 7)))
        report("all dishes, one day", by(lambda r: r[3]))
    else:
        print("not enough history to test")
