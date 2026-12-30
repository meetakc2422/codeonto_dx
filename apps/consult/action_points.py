"""Action points: for one brand, what most needs doing on Zomato and Swiggy, worked out from the apps' own figures. Team only.

Three questions, each answered outlet by outlet and app by app:
  sales      the last 7 days against the usual week (the full weeks among the 4 before). Sales = views x menu opens per view x orders per open
             x bill, so the change in rupees is split between those steps exactly, and the step that lost the most is looked into.
  ads        the last 28 days: sales credited to ads per rupee, and whether people who came from an ad order as often as everyone else.
             At a higher-priced outlet the people who come from ads are also held against outlets with a similar bill: when clearly fewer of
             them order, the ad may be reaching the wrong people, and the point carries a message to send to the app. We can't see what a
             visitor usually spends, so it is never said as a fact.
  discounts  the last 14 days against the 28 before: did a bigger discount bring more sales, allowing for how the brand's other outlets moved.

Nothing is guessed: an outlet with missing days is left out and counted, a reason is only given when one of our checks found it, and it is
always "likely". A point marked done is checked again after CHECK_DAYS.

GET  /api/staff/brands/<id>/action-points
GET  /api/staff/action-points           every client's outlets at once, for the Client portfolio: which are urgent, which to watch
POST /api/staff/brands/<id>/action-points   {outlet, platform, kind, status: done | not_needed}   DELETE {id} takes a mark back
"""

import copy
import math
import statistics
from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.metrics.models import MetricDaily, ReportRow
from apps.outlets.models import Brand, BrandOutlet
from apps.outlets.staff_api import IsStaff

from . import plans, rules
from .models import ActionMark

TOP = 5
LATE = 4                # an app's figures older than this many days: the outlet is not judged
FULL_WEEKS = 3          # full earlier weeks needed to know a usual week
URGENT, URGENT_RS = 0.30, 10000  # a drop this deep, or this many rupees a week, is urgent; every other point is one to watch
DROP, DROP_RS, DROP_ORDERS = 0.15, 3000, 30   # a drop worth a point: this share, these rupees a week, at an outlet with this many orders a week
AD_DAYS, AD_MIN_DAYS, AD_SPEND = 28, 24, 3000
AD_WEAK, AD_GOOD = 3.0, 6.0   # sales credited per rupee of ads, the same lines the consultation draws
AD_OPENS = 300          # menu opens needed on both sides to compare ad visitors with the rest
HIGH, HIGH_OUTLETS = 2 / 3, 15   # a higher-priced outlet: its bill is in the top third on the app, known from at least this many outlets
NEAR, PEERS = 0.25, 5    # outlets with a similar bill: within this share of it, and how many are needed to compare
FEWER, FEWER_GAP = 0.7, 0.8   # ad visitors order this much less than at similar outlets, and the gap to other visitors is this much wider too
MOSTLY = 0.5            # a customer group with this share of orders is "most"
DISC_NOW, DISC_BEFORE = 14, 28
DISC_MOVE, DISC_RS = 0.2, 10  # a discount per order that changed by this share and these rupees
MAIN = 0.6              # a part that makes up this share of a loss is where the loss is
WHO_LEFT = 8            # orders a week a kind of customer must have lost
CHECK_DAYS = 14
CUSTOMER_ROWS = {"zomato": {"New users": "new", "Repeat users": "repeat", "Lapsed users": "lapsed"},
                 "swiggy": {"New Customers": "new", "Repeat Customers": "repeat", "Dormant Customers": "lapsed"}}
QUIET = 28              # days a point marked "not needed" stays away

NAME = rules.PLATFORM_NAME
STEPS = ("seen", "open", "order", "bill")
STEP = {"seen": "Views", "open": "Menu opens", "order": "Orders", "bill": "Bill size"}
rs = rules.rs


def _pct(x: float) -> str:
    return f"{x * 100:.1f}".rstrip("0").rstrip(".") + "%"


def _change(now: float, before: float) -> float | None:
    return round((now / before - 1) * 100, 1) if before else None


def load(outlets, day) -> rules.Data:
    data = rules.Data(outlets, day)
    rows = MetricDaily.objects.filter(outlet__in=outlets, platform_id__in=rules.PLATFORMS, kpi__code="online_pct",
                                      metric_date__range=(day - timedelta(days=rules.HISTORY_DAYS), day))
    for o, p, d, v in rows.values_list("outlet_id", "platform_id", "metric_date", "value"):
        data.v[(o, p, "online_pct")][d] = float(v)
    return data


def _series(data, o, p, k) -> dict:
    return data.v.get((o.id, p, k), {})


def _span(end, days):
    return [end - timedelta(days=i) for i in range(days)]


# ---------- why sales moved ----------

def sales_move(data, o, p) -> dict | None:
    """The last 7 days against a usual week, and what each step did to it in rupees. None when the days are not all there."""
    s = {k: _series(data, o, p, k) for k in ("impressions", "menu_views", "delivered_orders", rules.SALES_KPI[p])}
    whole = set.intersection(*(set(x) for x in s.values()))
    if not whole or (data.day - max(whole)).days > LATE:
        return None
    end = max(whole)
    weeks = [_span(end - timedelta(days=7 * i), 7) for i in range(5)]
    full = [w for w in weeks[1:] if whole.issuperset(w)]
    if not whole.issuperset(weeks[0]) or len(full) < FULL_WEEKS:
        return None
    tot = lambda k, w: sum(s[k][d] for d in w)
    names = dict(zip(("views", "opens", "orders", "sales"), s))
    now = {n: tot(k, weeks[0]) for n, k in names.items()}
    usual = {n: statistics.mean(tot(k, w) for w in full) for n, k in names.items()}
    if not usual["sales"]:
        return None
    out = {"o": o, "p": p, "end": end, "week": weeks[0], "weeks": full, "now": now, "usual": usual, "change": now["sales"] - usual["sales"],
           "lowest": min(tot(names["sales"], w) for w in full), "steps": None, "worst": None}
    if all(v > 0 for v in (*now.values(), *usual.values())):
        rate = lambda t: {"seen": t["views"], "open": t["opens"] / t["views"], "order": t["orders"] / t["opens"], "bill": t["sales"] / t["orders"]}
        a, b = rate(usual), rate(now)
        ratio = now["sales"] / usual["sales"]
        scale = out["change"] / math.log(ratio) if abs(ratio - 1) > 1e-9 else usual["sales"]  # so the steps add up to the change
        out["steps"] = {k: {"before": a[k], "now": b[k], "rupees": scale * math.log(b[k] / a[k])} for k in STEPS}
        out["worst"] = min(STEPS, key=lambda k: out["steps"][k]["rupees"])
    return out


def _daily(series: dict, days, need: int) -> float | None:
    got = [series[d] for d in days if d in series]
    return statistics.mean(got) if len(got) >= need else None


# what a point is about, in a few words: the list is read and picked by this
CAUSE = {"no_orders": "No orders at all", "offline": "Store was offline", "stock": "Best seller out of stock", "ads_cut": "Ads were cut or stopped", "offer": "Offer ended or got smaller",
         "big_offer": "Offer is shrinking the bill", "kitchen": "Slow kitchen", "rating": "Rating fell", "ad_views": "Ads are showing it less", "reach": "Seen less outside ads",
         "new": "Losing new customers", "repeat": "Losing regular customers", "none": "No clear reason yet", "ads": "Ads bringing too little", "ads_audience": "Ads may be reaching the wrong people", "discount": "Discount not paying back"}


def reasons(data, m, top, rows) -> list[dict]:
    """What our own checks found that changed in the same week and can explain the step that fell: [{code, text, do}]. What someone can put
    right today comes first, then where the lost views or orders were."""
    o, p, step, out = m["o"], m["p"], m["worst"], []
    week, before = m["week"], [d for w in m["weeks"] for d in w]
    both = lambda k: (_daily(_series(data, o, p, k), week, 5), _daily(_series(data, o, p, k), before, 15))
    if step != "bill":
        now, usual = both("online_pct")
        if now is not None and usual is not None and usual - now >= 3:
            out.append({"code": "offline", "text": f"The outlet was online {now:.0f}% of the time, usually {usual:.0f}%.",
                        "do": "Keep the outlet online through lunch and dinner. Name one person on each shift to check the order tablet."})
    if step in ("order", "bill", None):
        ranked = top.get((o.id, p), [])
        out_now = plans._out_days([o.id], p, min(week), max(week))
        was = plans._out_days([o.id], p, min(before), max(before))
        span = (max(before) - min(before)).days + 1
        found = [(len(days), -ranked.index(item), item) for (_, item), days in out_now.items()
                 if item in ranked and len(days) >= 2 and len(days) > 1.5 * len(was.get((o.id, item), ())) * 7 / span]
        for n, _, item in sorted(found, reverse=True)[:2]:
            out.append({"code": "stock", "text": f"{item.title()}, a best seller, was out of stock for an hour or more on {n} of the 7 days.",
                        "do": f"Keep {item.title()} in stock, above all at lunch and dinner."})
    if step in ("seen", "open"):
        now, usual = both("ad_spend")
        if now is not None and usual and usual >= 100 and now <= 0.75 * usual:
            out.append({"code": "ads_cut", "text": f"Ad spend went down to {rs(now)} a day, usually {rs(usual)}.",
                        "do": "Check whether the ad stopped or its budget was cut by mistake. If not, put the earlier budget back for a week and compare."})
    if step in ("open", "order", "bill"):
        b1, g1, n1 = data.before_discount(o, p, min(week), max(week))
        b0, g0, n0 = data.before_discount(o, p, min(before), max(before))
        days = lambda a: sum(1 for d in a if d in _series(data, o, p, "discount_given"))
        if b1 and b0 and n1 and n0 and days(week) >= 5 and days(before) >= 15:
            if step != "bill" and g0 / b0 - g1 / b1 >= 0.03:
                out.append({"code": "offer", "text": f"Customers got less off: {_pct(g1 / b1)} of the order value, usually {_pct(g0 / b0)}.",
                            "do": "Check whether an offer ended or was switched off. Bring it back for a week and see if orders return."})
            if step == "bill" and g1 / n1 - g0 / n0 >= DISC_RS and g1 / n1 >= (1 + DISC_MOVE) * g0 / n0:
                out.append({"code": "big_offer", "text": f"The discount per order went up to {rs(g1 / n1)}, usually {rs(g0 / n0)}, so each bill is smaller.",
                            "do": "Raise the offer's minimum order a little above the average bill, or go back to the smaller offer."})
    if step in ("open", "order"):
        now, usual = both("listing_rating")
        if now is not None and usual is not None and usual - now >= 0.1:
            out.append({"code": "rating", "text": f"The rating went down to {now:.1f}, usually {usual:.1f}.", "do": "Read this week's low reviews, fix what comes up most, and reply to them."})
    if step == "order":
        now, usual = both("avg_prep_time")
        if now is not None and usual and now >= rules.O4_SLOWER * usual and now - usual >= rules.O4_MIN_SECONDS:
            out.append({"code": "kitchen", "text": f"The kitchen took {now / 60:.0f} minutes an order, usually {usual / 60:.0f}, which makes delivery time longer.",
                        "do": "Find what is slowing the kitchen, starting with the busiest hour."})
    return out + where_views_went(data, m, both) + who_left(data, m, rows)


def where_views_went(data, m, both) -> list[dict]:
    """Fewer views: were they views from ads, or all the others? Zomato only: Swiggy counts the views of one kind of ad."""
    if m["worst"] != "seen" or m["p"] != "zomato":
        return []
    (ad1, ad0), (all1, all0), (spend1, spend0) = both("ad_impressions"), both("impressions"), both("ad_spend")
    if None in (ad1, ad0, all1, all0) or ad1 > all1 or ad0 > all0 or all1 >= all0:
        return []
    from_ads = (ad0 - ad1) / (all0 - all1)
    ads, rest = f"{rules.n(ad1 * 7)} a week, usually {rules.n(ad0 * 7)}", f"{rules.n((all1 - ad1) * 7)} a week, usually {rules.n((all0 - ad0) * 7)}"
    if from_ads >= MAIN:
        same = spend1 is not None and spend0 and spend1 > 0.75 * spend0
        return [{"code": "ad_views", "text": f"The lost views are mostly from ads: {ads}." + (f" Ad spend was {rs(spend1)} a day, usually {rs(spend0)}." if spend1 is not None and spend0 else ""),
                 "do": "The ad money is buying fewer views. Check the ad's timings and keywords in Zomato, and that it isn't running out of budget before dinner." if same
                       else "Check in Zomato that the ad is still running and its daily budget is what you agreed."}]
    if 1 - from_ads >= MAIN:
        return [{"code": "reach", "text": f"The lost views are mostly not from ads: {rest}.",
                 "do": "Zomato is showing the outlet less by itself. Check its delivery area and delivery time, late and rejected orders, and whether its offer still matches places nearby."}]
    return []


def who_left(data, m, rows) -> list[dict]:
    """Fewer orders: were they from new customers or from people who had ordered before? Only when the app's report covers both stretches."""
    lost = m["usual"]["orders"] - m["now"]["orders"]
    now, before = groups(rows, data, m["o"], m["p"], m["week"], 6), groups(rows, data, m["o"], m["p"], [d for w in m["weeks"] for d in w], 18)
    if lost < WHO_LEFT or not now or not before:
        return []
    fell = {k: before[k] - now[k] for k in now}
    k = max(fell, key=fell.get)
    if k == "lapsed" or fell[k] < WHO_LEFT or fell[k] < MAIN * sum(v for v in fell.values() if v > 0) or now[k] > 0.8 * before[k]:
        return []
    other = "repeat" if k == "new" else "new"
    word = {"new": "new customers", "repeat": "customers who had ordered before"}
    return [{"code": k, "text": f"Most of the loss is {word[k]}: about {now[k]:.0f} this week, usually {before[k]:.0f}. {word[other].capitalize()}: {now[other]:.0f}, usually {before[other]:.0f}.",
             "do": "Bring in new customers: aim the ads and a first-order offer at them if the app lets you choose, and check the cover photo and best-seller photos."
                   if k == "new" else "Win regulars back: read their latest reviews and complaints for what changed, fix it, and run an offer for past customers if the app has one."}]


def groups(rows, data, o, p, days, need) -> dict | None:
    """A usual week's customers by kind over `days`, {new, repeat, lapsed}. None when fewer than `need` days say, or a kind is missing."""
    names, orders = CUSTOMER_ROWS[p], _series(data, o, p, "delivered_orders")
    acc, seen = defaultdict(float), None
    for metric, name in names.items():
        have = {d: v for d, v in rows.get((o.id, p, metric), {}).items() if d in days}
        seen = set(have) if seen is None else seen & set(have)
        for d, v in have.items():
            acc[name] += v * orders.get(d, 0) / 100 if p == "zomato" else v
    return {k: acc[k] / len(seen) * 7 for k in names.values()} if seen and len(seen) >= need else None


CHECK = {"seen": "Check the outlet was open all day, its delivery area, its rating and whether an ad stopped.",
         "open": "Look at the listing as a customer: the cover photo, the offer shown, the rating and the delivery time, next to places nearby.",
         "order": "Open the menu as a customer: are the best sellers in stock, have prices changed, is the offer still there, how long is delivery?",
         "bill": "See which bigger dishes or combos sold less, and whether the offer's minimum order was lowered."}


def cart_step(data, m) -> tuple[str, str] | None:
    """Fewer orders from menu opens: lost before the cart or after it? (what happened, what to look at), when the app's cart figures hang together."""
    s = {k: _series(data, m["o"], m["p"], k) for k in ("menu_views", "add_to_cart", "delivered_orders")}
    before = [d for w in m["weeks"] for d in w]
    if any(d not in x for x in s.values() for d in (*m["week"], *before)):
        return None
    (o1, c1, d1), (o0, c0, d0) = ([sum(x[d] for d in days) for x in s.values()] for days in (m["week"], before))
    if not (0 < d1 <= c1 <= o1 and 0 < d0 <= c0 <= o0):
        return None
    cart, buy = math.log((c1 / o1) / (c0 / o0)), math.log((d1 / c1) / (d0 / c0))
    if cart >= 0 and buy >= 0:
        return None
    if cart <= MAIN * (cart + buy):
        return (f"People open the menu but fewer add a dish: {_pct(c1 / o1)}, usually {_pct(c0 / o0)}.",
                "Look at the menu as a customer: are the best sellers in stock and near the top, have prices gone up, do they have photos?")
    if buy <= MAIN * (cart + buy):
        return (f"People add dishes but more of them leave at the cart: {_pct(d1 / c1)} order, usually {_pct(d0 / c0)}.",
                "Make a cart as a customer and check the delivery fee, delivery time, packing charge and whether the offer still applies.")
    return None


def _said(m) -> str:
    x = m["steps"][m["worst"]]
    return {"seen": f"Fewer people saw the outlet: {rules.n(x['now'])} views, usually {rules.n(x['before'])}.",
            "open": f"Fewer of the people who saw it opened the menu: {_pct(x['now'])}, usually {_pct(x['before'])}.",
            "order": f"Fewer of the people who opened the menu ordered: {_pct(x['now'])}, usually {_pct(x['before'])}.",
            "bill": f"Each order was smaller: {rs(x['now'])}, usually {rs(x['before'])}."}[m["worst"]]


def drop_point(data, m, top, all_fell, rows) -> dict | None:
    lost = -m["change"]
    if m["usual"]["orders"] < DROP_ORDERS or lost < DROP_RS or lost < DROP * m["usual"]["sales"] or m["now"]["sales"] >= m["lowest"]:
        return None
    if m["steps"] is None:
        what, step_do = "There were no orders at all in the 7 days." if not m["now"]["orders"] else "The app shows no views or menu opens.", "Check the outlet is open and listed on the app."
        why, cause = [], "no_orders" if not m["now"]["orders"] else "none"
    else:
        what, step_do, why = _said(m), CHECK[m["worst"]], reasons(data, m, top, rows)
        what, step_do = (m["worst"] == "order" and cart_step(data, m)) or (what, step_do)
        cause = why[0]["code"] if why else "none"
    urgent = lost >= URGENT_RS or lost >= URGENT * m["usual"]["sales"]
    return {**_point(m["o"], m["p"], "drop", f"Sales down {rs(lost)} this week ({_change(m['now']['sales'], m['usual']['sales']):.0f}%)", what, [w["text"] for w in why],
                  why[0]["do"] if why else step_do, lost, "lost this week", all_fell, m["end"],
                  {"sales": m["now"]["sales"], "usual": m["usual"]["sales"]}), "level": "urgent" if urgent else "watch", "cause": cause, "label": CAUSE[cause], "change_pct": _change(m["now"]["sales"], m["usual"]["sales"])}


def _point(o, p, kind, title, what, why, do, rupees, money, note, end, facts) -> dict:
    return {"outlet_id": o.id, "platform": p, "kind": kind, "title": title, "what": what, "why": why, "do": do, "rupees": round(rupees),
            "level": "watch", "cause": kind, "label": CAUSE.get(kind, ""), "money": money, "note": note, "till": end, "facts": {k: round(v, 4) for k, v in facts.items()}}


# ---------- ads ----------

def customers(rows, data, o, p, days) -> dict | None:
    """Orders by kind of customer: {new, repeat, lapsed} as shares, from the app's report. Zomato gives shares of each day's orders, Swiggy gives counts."""
    names = CUSTOMER_ROWS[p]
    orders, acc, seen = _series(data, o, p, "delivered_orders"), defaultdict(float), set()
    for metric, name in names.items():
        for d, v in rows.get((o.id, p, metric), {}).items():
            if d in days:
                acc[name] += v * orders.get(d, 0) / 100 if p == "zomato" else v
                seen.add(d)
    total = sum(acc.values())
    return {k: round(acc[k] / total, 3) for k in names.values()} if total >= 30 and len(seen) >= 14 else None


def ad_orders(data, o, p) -> dict:
    """{day: orders credited to ads}. The app leaves the figure out on a day with none: no ad sales that day means no orders, anything else is unknown."""
    given, sales = _series(data, o, p, "ad_orders"), _series(data, o, p, "ad_sales")
    return {**{d: 0 for d, v in sales.items() if v == 0}, **given}


def ad_view(rows, data, o, p) -> dict | None:
    """One outlet's ads on one app over AD_DAYS: {spend, sales, per_rupee, visitors, others, mix, verdict}."""
    spend = _series(data, o, p, "ad_spend")
    if not spend or (data.day - max(spend)).days > LATE + 2:
        return None
    end = max(spend)
    days = [d for d in _span(end, AD_DAYS) if d in spend]
    if len(days) < AD_MIN_DAYS:
        return None
    total = lambda k, over=days: sum(_series(data, o, p, k).get(d, 0) for d in over)
    spent = total("ad_spend")
    if spent < AD_SPEND or sum(1 for d in days if d in _series(data, o, p, "ad_sales")) < AD_MIN_DAYS:
        return None
    got, sales = total("ad_sales"), total(rules.SALES_KPI[p])
    out = {"o": o, "p": p, "end": end, "spend": spent, "ad_sales": got, "sales": sales, "per_rupee": got / spent, "days": len(days), "visitors": None, "others": None, "ad_orders": sum(ad_orders(data, o, p).get(d, 0) for d in days), "bill": bill(data, o, p),
           "mix": customers(rows, data, o, p, set(days))}
    # menu opens that came from an ad: Zomato gives the ad's click rate, Swiggy the visits themselves. Only days with every figure count
    r = lambda m: rows.get((o.id, p, m), {})
    shown = _series(data, o, p, "ad_impressions")
    if p == "zomato":
        opens = {d: shown[d] * r("Ads click-through rate")[d] / 100 for d in days if d in shown and d in r("Ads click-through rate")}
    else:
        opens = {d: r("CPC Menu Visits")[d] + r("CBA Menu Visits").get(d, 0) for d in days if d in r("CPC Menu Visits")}
    credited = ad_orders(data, o, p)
    both = [d for d in opens if d in credited and all(d in _series(data, o, p, k) for k in ("menu_views", "delivered_orders"))]
    if len(both) >= AD_MIN_DAYS:
        a_open, a_ord = sum(opens[d] for d in both), sum(credited[d] for d in both)
        r_open, r_ord = total("menu_views", both) - a_open, total("delivered_orders", both) - a_ord
        if a_open >= AD_OPENS and r_open >= 0 and r_ord >= 0 and a_ord <= a_open and r_ord <= r_open:
            out["visitors"], out["opens"], out["from_ads"] = a_ord / a_open, a_open, a_open / (a_open + r_open)
        if out["visitors"] is not None and r_open >= AD_OPENS:  # enough other visitors to compare with; an outlet can live on ads alone
            out["others"] = r_ord / r_open
            sure = out["others"] - out["visitors"] > 2 * math.sqrt(out["others"] * (1 - out["others"]) / a_open)
            out["browse"] = out["visitors"] < 0.5 * out["others"] and sure
    out["verdict"] = "weak" if out["per_rupee"] < AD_WEAK or (out.get("browse") and out["per_rupee"] < AD_GOOD) else "good" if out["per_rupee"] >= AD_GOOD else "ok"
    return out


# ---------- are the ads reaching the right people? ----------

def bill(data, o, p) -> float | None:
    """The average bill over AD_DAYS, after discount."""
    sales, orders = (_series(data, o, p, k) for k in (rules.SALES_KPI[p], "delivered_orders"))
    days = [d for d in _span(data.day, AD_DAYS) if d in sales and d in orders]
    n = sum(orders[d] for d in days)
    return sum(sales[d] for d in days) / n if len(days) >= DISC_NOW and n >= DROP_ORDERS else None


def leave(data, o, p) -> tuple | None:
    """(visitors who add a dish, of those the ones who order) over AD_DAYS, for all visitors: the apps don't split it for ads."""
    s = [_series(data, o, p, k) for k in ("menu_views", "add_to_cart", "delivered_orders")]
    days = [d for d in _span(data.day, AD_DAYS) if all(d in x for x in s)]
    opens, carts, orders = (sum(x[d] for d in days) for x in s)
    return (carts / opens, orders / carts) if len(days) >= DISC_NOW and 0 < orders <= carts <= opens else None


BENCH = "action-points-bench"


def benchmark(data, rows) -> list[dict]:
    """Every outlet on every app: its bill, where visitors leave, and how often ad visitors and others order when that is known."""
    out = []
    for o, p in data.pairs():
        b = bill(data, o, p)
        if b:
            a = ad_view(rows, data, o, p) or {}
            out.append({"id": o.id, "p": p, "bill": b, "leave": leave(data, o, p), "visitors": a.get("visitors"), "others": a.get("others")})
    if settings.RESPONSE_CACHE:
        cache.set(BENCH, (data.day, out), 3600)
    return out


def everyone(day) -> list[dict]:
    """The benchmark of all clients, for one brand's page. The demo client is never in it."""
    kept = cache.get(BENCH) if settings.RESPONSE_CACHE else None
    if kept and kept[0] == day:
        return kept[1]
    return benchmark(*read(_outlets(brand__is_active=True, brand__client__is_active=True, brand__client__is_demo=False), day))


def audience(data, a, bench) -> dict | None:
    """Ad visitors at a higher-priced outlet against outlets with a similar bill: {state: wrong | fine | unknown, peers, rate}. None when the outlet is
    not higher priced, or the app doesn't say how often ad visitors order."""
    same = [b for b in bench if b["p"] == a["p"]]
    if a["visitors"] is None or not a["bill"] or len(same) < HIGH_OUTLETS or a["bill"] < sorted(b["bill"] for b in same)[int(HIGH * len(same))]:
        return None
    near = [b for b in same if b["id"] != a["o"].id and abs(b["bill"] / a["bill"] - 1) <= NEAR]
    peers = [b for b in near if b["visitors"] is not None]
    gaps = [b["visitors"] / b["others"] for b in peers if b["others"]]
    out = {"state": "unknown", "peers": len(peers), "rate": None, "leave": None}
    if len(peers) < PEERS:
        return out
    rate = statistics.median(b["visitors"] for b in peers)
    # if its other visitors order as rarely, it is the outlet, not the audience. Not asked when it has hardly any other visitors
    apart = not a["others"] or len(gaps) < PEERS or a["visitors"] / a["others"] <= FEWER_GAP * statistics.median(gaps)
    sure = rate - a["visitors"] > 2 * math.sqrt(rate * (1 - rate) / a["opens"])
    out |= {"rate": rate, "state": "wrong" if sure and a["visitors"] <= FEWER * rate and apart and a["per_rupee"] < AD_GOOD else "fine"}
    mine, theirs = leave(data, a["o"], a["p"]), [b["leave"] for b in near if b["leave"]]
    if mine and len(theirs) >= PEERS:
        cart, buy = (statistics.median(x[i] for x in theirs) for i in (0, 1))
        low = [mine[0] / cart, mine[1] / buy]
        if min(low) < 0.85:
            out["leave"] = ("menu", mine[0], cart) if low[0] <= low[1] else ("cart", mine[1], buy)
    return out


def message(a, aud) -> str:
    """What to send to the app's account manager: the figures and the questions, nothing we can't show."""
    o, p, app = a["o"], a["p"], NAME[a["p"]]
    res = o.zomato_id if p == "zomato" else o.swiggy_id
    start = a["end"] - timedelta(days=AD_DAYS - 1)
    each = f"Each order credited to the ads cost {rs(a['spend'] / a['ad_orders'])} in ad spend. " if a["ad_orders"] else "No order was credited to the ads. "
    asks = ["Can this ad be shown to customers who usually order at this price? If yes, please set it up. If not, please tell us how the audience is chosen.",
            "How many of the paid clicks came from customers who had already ordered from this outlet?",
            "Which search words and placements did the paid clicks come from?"]
    if p == "zomato":
        asks.insert(1, "How many of the paid clicks came from customers who only saw the ad and opened the restaurant later?")
    where = f"{o.brand.name}, {o.area or o.outlet_name}" + (f" (res ID {res})" if res else "")
    return (f"Hi, please check the ads for {where}.\n\nFrom {start.day} {start:%b} to {a['end'].day} {a['end']:%b}, {rs(a['spend'])} was spent on {app} ads. "
            f"{_pct(a['visitors'])} of the people who came from the ads ordered, against {_pct(aud['rate'])} at other outlets we manage with a similar bill. {each}"
            f"The outlet's average bill is {rs(a['bill'])}.\n\nThe ads are bringing visits but few orders, so we want to be sure they reach the right customers:\n"
            + "\n".join(f"{i}. {x}" for i, x in enumerate(asks, 1)) + "\n\nThank you.")


GROUP = {"new": "new customers", "repeat": "customers who have ordered before", "lapsed": "customers who have stopped ordering"}


def ad_point(a, best) -> dict | None:
    aud = a["audience"] if a["audience"] and a["audience"]["state"] == "wrong" else None
    if a["verdict"] != "weak" and not aud:
        return None
    app, weekly = NAME[a["p"]], a["spend"] / a["days"] * 7
    what = f"{rs(a['spend'])} went on ads in 4 weeks. Sales credited to them were {rs(a['ad_sales'])}, or {rs(a['per_rupee'] * 100)} for every ₹100 spent."
    why, group = [], None
    if aud:
        why.append(f"{_pct(a['visitors'])} of the people who come from ads order. At {aud['peers']} outlets with a similar bill, {_pct(aud['rate'])} do.")
        if a["from_ads"] >= MOSTLY:
            why.append(f"{a['from_ads'] * 100:.0f}% of all menu visits come from ads.")
        if a["ad_orders"]:
            why.append(f"Each order credited to ads cost {rs(a['spend'] / a['ad_orders'])} in ad spend. The average bill is {rs(a['bill'])}.")
        if aud["leave"]:
            step, now, usual = aud["leave"]
            why.append(f"Counting all visitors, fewer add a dish than at those outlets: {_pct(now)}, usually {_pct(usual)}. That can be the price or the wrong audience." if step == "menu"
                       else f"Counting all visitors, more leave at the cart than at those outlets: {_pct(now)} order, usually {_pct(usual)}. That can be the delivery fee or the offer, not only the audience.")
    if a.get("browse"):
        why.append(f"People who come from ads open the menu but rarely order: {_pct(a['visitors'])} of them, against {_pct(a['others'])} of everyone else.")
    if a["mix"]:
        g = max(a["mix"], key=a["mix"].get)
        if a["mix"][g] >= MOSTLY:
            group = g
            why.append(f"{a['mix'][g] * 100:.0f}% of the outlet's orders are from {GROUP[g]}.")
    if aud:
        first = "Check the delivery fee and the offer in the cart first. Then send" if aud["leave"] and aud["leave"][0] == "cart" else "Send"
        do = f"{first} the message below to your {app} account manager, and halve the ad budget here for 2 weeks to see whether total orders hold."
    elif a.get("browse") and group:
        do = f"In {app}'s ads section, aim the ad at {GROUP[group]} if it lets you choose, and keep it for 2 weeks. If you can't choose, halve the budget."
    elif best is not None:
        do = f"Halve the ad budget here for 2 weeks and try the money at {best}, where ads do better."
    else:
        do = "Halve the ad budget here for 2 weeks and see whether total sales hold."
    x = _point(a["o"], a["p"], "ads", CAUSE["ads_audience"] if aud else "Ads are bringing too little", what, why, do, weekly, "spent on ads a week",
               f"This shows that ad visitors aren't ordering, not who they are: {app} doesn't tell us what they usually spend." if aud else "",
               a["end"], {"spend": weekly, "per_rupee": a["per_rupee"], "sales": a["sales"] / a["days"] * 7})
    return {**x, "cause": "ads_audience", "label": CAUSE["ads_audience"], "message": message(a, aud)} if aud else x


# ---------- discounts ----------

def discount_view(data, o, p) -> dict | None:
    """The discount per order and sales after discount, the last DISC_NOW days against the DISC_BEFORE before them."""
    given, sales, orders = (_series(data, o, p, k) for k in ("discount_given", rules.SALES_KPI[p], "delivered_orders"))
    whole = set(given) & set(sales) & set(orders)
    if not whole or (data.day - max(whole)).days > LATE + 2:
        return None
    end = max(whole)
    a = [d for d in _span(end, DISC_NOW) if d in whole]
    b = [d for d in _span(end - timedelta(days=DISC_NOW), DISC_BEFORE) if d in whole]
    if len(a) < 12 or len(b) < 24:
        return None

    def side(days):
        n, g, s = (sum(x[d] for d in days) for x in (orders, given, sales))
        return {"orders": n / len(days), "sales": s / len(days), "per_order": g / n if n else 0, "share": g / (s + g) if s + g else 0}
    now, before = side(a), side(b)
    if before["orders"] < 5 or not now["orders"] or not before["sales"]:
        return None
    return {"o": o, "p": p, "end": end, "now": now, "before": before, "moved": now["sales"] / before["sales"], "others": None, "verdict": "same"}


def judge_discounts(views) -> None:
    changed = {}
    for i, v in enumerate(views):
        diff, was = v["now"]["per_order"] - v["before"]["per_order"], v["before"]["per_order"]
        changed[i] = 1 if diff >= DISC_RS and diff >= DISC_MOVE * was else -1 if -diff >= DISC_RS and -diff >= DISC_MOVE * was else 0
    for i, v in enumerate(views):
        peers = [x["moved"] for j, x in enumerate(views) if j != i and x["p"] == v["p"] and not changed[j]]
        v["others"] = statistics.median(peers) if len(peers) >= 3 else None
        moved = v["moved"] / (v["others"] or 1)
        if changed[i] > 0:
            v["verdict"] = "weak" if moved <= 1.02 else "good"
        elif changed[i] < 0:
            v["verdict"] = "cut_ok" if moved >= 0.98 else "cut_hurt"


def discount_point(v) -> dict | None:
    if v["verdict"] != "weak":
        return None
    now, was = v["now"], v["before"]
    what = (f"The discount went up to {rs(now['per_order'])} an order, from {rs(was['per_order'])}, but sales after discount "
            f"{'fell' if v['moved'] < 0.98 else 'stayed about the same' if v['moved'] <= 1.02 else 'rose no more than elsewhere'}: {rs(now['sales'])} a day, before {rs(was['sales'])}.")
    why = [f"Orders are {now['orders']:.0f} a day, before {was['orders']:.0f}."]
    if v["others"]:
        why.append(f"The brand's other outlets on {NAME[v['p']]} moved {(v['others'] - 1) * 100:+.0f}% in the same time.")
    return _point(v["o"], v["p"], "discount", "A bigger discount isn't paying back", what, why, "Go back to the smaller offer for 2 weeks and see whether orders hold.",
                  (now["per_order"] - was["per_order"]) * now["orders"] * 7, "extra discount a week", "", v["end"],
                  {"per_order": now["per_order"], "sales": now["sales"] * 7})


# ---------- marks ----------

def result(mark, today) -> dict:
    """What happened after a point was marked done: {state: waiting | better | not_yet | unknown, text}."""
    start = mark.marked_on + timedelta(days=1)
    end, f = start + timedelta(days=CHECK_DAYS - 1), mark.facts
    if today <= end + timedelta(days=2):
        return {"state": "waiting", "text": f"Result after {end.day} {end:%b}"}
    kpis = {"sales": rules.SALES_KPI[mark.platform], "orders": "delivered_orders", "spend": "ad_spend", "ad_sales": "ad_sales", "given": "discount_given"}
    need = {"drop": ("sales",), "ads": ("sales", "spend", "ad_sales"), "discount": ("sales", "given", "orders")}[mark.kind]
    got = {}
    for k in need:
        q = MetricDaily.objects.filter(outlet_id=mark.outlet_id, platform_id=mark.platform, kpi__code=kpis[k], metric_date__range=(start, end))
        if q.count() < CHECK_DAYS - 1:
            late = (today - end).days <= 14
            return {"state": "waiting" if late else "unknown", "text": "Waiting for the app's figures" if late else "Some days are missing, so this can't be checked"}
        got[k] = float(q.aggregate(t=Sum("value"))["t"]) / q.count() * 7
    sales = f"Sales {rs(got['sales'])} a week"
    if mark.kind == "drop":
        ok = got["sales"] >= f["sales"] + 0.5 * (f["usual"] - f["sales"])
        text = f"{sales}: {rs(f['sales'])} in the low week, usually {rs(f['usual'])}."
    elif mark.kind == "ads":
        per = got["ad_sales"] / got["spend"] if got["spend"] else None
        ok = (got["spend"] <= 0.8 * f["spend"] and got["sales"] >= 0.9 * f["sales"]) or (per is not None and per >= max(1.2 * f["per_rupee"], AD_WEAK))
        text = f"{sales}, before {rs(f['sales'])}. Ads {rs(got['spend'])} a week, before {rs(f['spend'])}."
    else:
        per = got["given"] / got["orders"] if got["orders"] else 0
        ok = (per <= 0.9 * f["per_order"] and got["sales"] >= 0.95 * f["sales"])
        text = f"{sales}, before {rs(f['sales'])}. Discount {rs(per)} an order, before {rs(f['per_order'])}."
    return {"state": "better" if ok else "not_yet", "text": text}


def _hidden(marks, today) -> set:
    """(outlet, app, kind) not to raise again yet: done and still being checked, or marked not needed lately."""
    keep = {"done": CHECK_DAYS + 2, "not_needed": QUIET}
    return {(m.outlet_id, m.platform, m.kind) for m in marks if (today - m.marked_on).days <= keep[m.status]}


# ---------- the page ----------

def read(outlets, day) -> tuple:
    """(every daily figure, the report rows the ads part needs) for these outlets."""
    rows = defaultdict(dict)
    wanted = ["Ads click-through rate", "New users", "Repeat users", "Lapsed users", "CPC Menu Visits", "CBA Menu Visits", "New Customers", "Repeat Customers", "Dormant Customers"]
    for o, p, m, d, v in ReportRow.objects.filter(outlet__in=outlets, metric__in=wanted, value__isnull=False, metric_date__range=(day - timedelta(days=AD_DAYS + 7 + LATE + 2), day)
                                                  ).values_list("outlet_id", "platform_id", "metric", "metric_date", "value"):
        rows[(o, p, m)][d] = float(v)
    return load(outlets, day), rows


def of_brand(data, outlets) -> rules.Data:
    """The same figures, seen as one brand's: only its outlets, named as they are inside the brand."""
    one = copy.copy(data)
    areas = [(o.area or o.outlet_name or "").strip().lower() for o in outlets]
    one.outlets, one.multi_brand, one.shared_areas = outlets, False, {a for a in areas if a and areas.count(a) > 1}
    return one


def analyse(data, rows, marks, today, bench=None) -> dict:
    """One brand's points, and the views they come from. `bench`: the benchmark of all clients, read here when it is needed and not given."""
    outlets, day = data.outlets, data.day
    names = {o.id: rules.label(o, data) for o in outlets}
    pairs = list(data.pairs())
    moves = [m for m in (sales_move(data, o, p) for o, p in pairs) if m]
    ads = [a for a in (ad_view(rows, data, o, p) for o, p in pairs) if a]
    if bench is None:
        bench = everyone(day) if any(a["visitors"] is not None for a in ads) else []
    for a in ads:
        a["audience"] = audience(data, a, bench)
    discounts = [v for v in (discount_view(data, o, p) for o, p in pairs) if v]
    judge_discounts(discounts)

    note = {}
    for p in rules.PLATFORMS:
        mine = [m for m in moves if m["p"] == p]
        fell = sum(1 for m in mine if m["change"] <= -0.1 * m["usual"]["sales"])
        if len(mine) >= 4 and fell >= 0.6 * len(mine):
            note[p] = f"Sales fell at {fell} of {len(mine)} outlets on {NAME[p]} this week, so part of this may be the week itself, not the outlet."
    fell = [m["o"] for m in moves if m["change"] <= -DROP * m["usual"]["sales"]]
    top = rules.top_dishes(fell, day) if fell else {}
    points = [drop_point(data, m, top, note.get(m["p"], ""), rows) for m in moves]
    for a in ads:
        best = max((x for x in ads if x["p"] == a["p"] and x["o"].id != a["o"].id and x["verdict"] == "good"), key=lambda x: x["per_rupee"], default=None)
        points.append(ad_point(a, names[best["o"].id] if best else None))
    points += [discount_point(v) for v in discounts]
    points = sorted((x for x in points if x), key=lambda x: -x["rupees"])
    for x in points:
        x["outlet"] = names[x["outlet_id"]]

    hidden = _hidden(marks, today)
    points = [x for x in points if (x["outlet_id"], x["platform"], x["kind"]) not in hidden]
    return {"names": names, "pairs": pairs, "moves": moves, "ads": ads, "discounts": discounts, "points": points}


def _outlets(**where):
    return list(BrandOutlet.objects.filter(is_active=True, **where).select_related("brand").order_by("outlet_name"))


def _marks(today, **where):
    return list(ActionMark.objects.filter(marked_on__gte=today - timedelta(days=60), **where).select_related("marked_by"))


ALL = "action-points-all"  # the portfolio's answer, kept for a few minutes; a mark clears it


def build_all(today=None) -> dict:
    """Every outlet of every client: {outlets: [{id, brand_id, judged: the apps we could judge, points}]}. The figures are read once for all."""
    today = today or timezone.localdate()
    outlets = _outlets(brand__is_active=True, brand__client__is_active=True, brand__client__is_demo=False)
    data, rows = read(outlets, today - timedelta(days=1))
    marks, brands, out, bench = defaultdict(list), defaultdict(list), [], benchmark(data, rows)
    where = {o.id: o.brand_id for o in outlets}
    for m in _marks(today, outlet__in=outlets):
        marks[where[m.outlet_id]].append(m)
    for o in outlets:
        brands[o.brand_id].append(o)
    for brand_id, mine in brands.items():
        a = analyse(of_brand(data, mine), rows, marks[brand_id], today, bench)
        points, judged = defaultdict(list), defaultdict(set)
        for x in a["points"]:
            points[x["outlet_id"]].append(x)
        for m in a["moves"]:
            judged[m["o"].id].add(m["p"])
        out += [{"id": o.id, "brand_id": brand_id, "judged": sorted(judged[o.id]), "points": points[o.id]} for o in mine]
    return {"outlets": out}


def build(brand, today=None) -> dict:
    today = today or timezone.localdate()
    outlets = _outlets(brand=brand)
    data, rows = read(outlets, today - timedelta(days=1))
    marks = _marks(today, outlet__in=outlets)
    names, pairs, moves, ads, discounts, points = analyse(of_brand(data, outlets), rows, marks, today).values()
    side = lambda m, t: {**{k: round(v) for k, v in m[t].items()}, "open": m[t]["opens"] / m[t]["views"] if m[t]["views"] else None,
                         "order": m[t]["orders"] / m[t]["opens"] if m[t]["opens"] else None, "bill": m[t]["sales"] / m[t]["orders"] if m[t]["orders"] else None}
    base = lambda x: {"outlet_id": x["o"].id, "outlet": names[x["o"].id], "platform": x["p"], "till": x["end"]}
    return {
        "brand": brand.name, "top": TOP, "points": points, "outlets": len(pairs), "judged": len(moves),
        "till": max((m["end"] for m in moves), default=None),
        "sales": [{**base(m), "now": side(m, "now"), "usual": side(m, "usual"), "change": round(m["change"]), "change_pct": _change(m["now"]["sales"], m["usual"]["sales"]),
                   "steps": {k: round(v["rupees"]) for k, v in m["steps"].items()} if m["steps"] else None} for m in sorted(moves, key=lambda m: m["change"])],
        "ads": [{**base(a), **{k: a[k] for k in ("spend", "ad_sales", "per_rupee", "visitors", "others", "mix", "verdict", "bill", "audience")}} for a in sorted(ads, key=lambda a: a["per_rupee"])],
        "discounts": [{**base(v), **{k: v[k] for k in ("now", "before", "others", "verdict")}, "change_pct": _change(v["now"]["sales"], v["before"]["sales"])}
                      for v in sorted(discounts, key=lambda v: ("weak", "cut_hurt", "good", "cut_ok", "same").index(v["verdict"]))],
        "marks": [{"id": m.id, "outlet": names[m.outlet_id], "platform": m.platform, "kind": m.kind, "status": m.status, "title": m.title, "do": m.do, "on": m.marked_on,
                   "by": (m.marked_by.get_full_name() or m.marked_by.username) if m.marked_by else "", "result": result(m, today) if m.status == "done" else None} for m in marks],
    }


@api_view(["GET"])
@permission_classes([IsStaff])
def all_action_points(request):
    d = cache.get(ALL) if settings.RESPONSE_CACHE else None
    if d is None:
        d = build_all()
        if settings.RESPONSE_CACHE:
            cache.set(ALL, d, 600)
    return Response(d)


@api_view(["GET", "POST", "DELETE"])
@permission_classes([IsStaff])
def action_points(request, brand_id):
    brand = get_object_or_404(Brand.objects.select_related("client"), id=brand_id)
    if brand.client.is_demo:
        return Response({"demo": True, "brand": brand.name, "points": [], "sales": [], "ads": [], "discounts": [], "marks": []})
    if request.method == "DELETE":
        get_object_or_404(ActionMark, id=request.data.get("id"), outlet__brand=brand).delete()
        cache.delete(ALL)
        return Response(build(brand))
    d = build(brand)
    if request.method == "GET":
        return Response(d)
    if request.data.get("status") not in ("done", "not_needed"):
        return Response({"detail": "Choose Done or Not needed."}, status=400)
    key = (request.data.get("outlet"), request.data.get("platform"), request.data.get("kind"))
    x = next((x for x in d["points"] if (x["outlet_id"], x["platform"], x["kind"]) == key), None)
    if x is None:
        return Response({"detail": "This point is no longer there. Refresh the page."}, status=404)
    ActionMark.objects.create(outlet_id=x["outlet_id"], platform=x["platform"], kind=x["kind"], status=request.data["status"], title=x["title"], do=x["do"], facts=x["facts"],
                              marked_on=timezone.localdate(), marked_by=request.user)
    cache.delete(ALL)
    return Response(build(brand))
