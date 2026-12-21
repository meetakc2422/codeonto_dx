"""The funnel, the backbone of a consultation: how many people saw the client's outlets, how many opened a menu, how many ordered,
and how much of that the ads paid for. Then, outlet by outlet, the step where customers are lost, with the checks that might explain it.

Every outlet is compared with the client's own other outlets (their typical outlet) and with its own last few weeks, never with
the market. "Credited to ads" is the app's own count of orders after an ad was seen or clicked: some would have come anyway, so
it is never written as "brought by ads". A step is only called a leak when the gap is bigger than chance could explain.
"""

import math
import statistics
from collections import defaultdict
from datetime import timedelta

from . import plans, rules

WINDOW = 28             # days of figures shown, and the 3 weeks before them for an outlet's own history
MIN_VIEWS = 3000        # an outlet needs this many views in WINDOW to be judged on views to menu opens
MIN_OPENS = 300         # and this many menu opens to be judged on menu opens to orders
MIN_CARTS = 150         # and this many carts to be judged on carts to orders
DISCOUNT_GAP = 0.03     # a discount this far (3 in 100) under the typical outlet's is worth saying; the typical outlet must give at least MIN_DISCOUNT
MIN_DISCOUNT = 0.02
MIN_BILLED = 5000
MIN_PEERS = 5           # outlets needed to say what a typical outlet does
BELOW = 0.6             # a rate under this share of the typical outlet's is a leak (on frozen fun: 20 of about 80 outlet-apps)
SIGMAS = 2              # and the gap must be this many standard errors wide
MIN_GAP = 10            # orders a leak must cost over WINDOW to be worth mentioning
LEAKS = 3               # outlets named
EVIDENCE_DAYS = 14
RATING_GAP = 0.3
NOTE = ("Credited to ads means the app counted the order after an ad was seen or clicked. Some of those would have come anyway.")

HI_STAGE = {"cart": "मेन्यू खोलने वालों ने कम कार्ट में डाला", "buy": "कार्ट में डालने वालों ने कम ऑर्डर किया", "seen": "कम लोगों ने आपको देखा", "open": "मेन्यू कम खुला", "order": "मेन्यू खोलने वालों ने कम ऑर्डर किया"}
EN_STAGE = {"seen": "Fewer people saw you", "open": "Fewer menu opens than your typical outlet", "order": "Fewer orders from menu opens than your typical outlet",
            "cart": "Fewer carts from menu opens than your typical outlet", "buy": "Fewer carts turn into orders than your typical outlet"}


def big(v: float) -> str:
    """A count the way it is said: 1.34 million, 38,200."""
    if v >= 1e6:
        return f"{v / 1e6:.2f} million"
    digits = len(str(int(v)))
    return f"{round(v, 3 - digits) if digits > 3 else v:,.0f}"


def _pct(x: float) -> str:
    return f"{x * 100:.1f}".rstrip("0").rstrip(".") if x * 100 < 10 else f"{x * 100:.0f}"


def _gap(v: float) -> str:
    return f"{round(v, -1):,.0f}" if v >= 100 else f"{v:,.0f}"


def _se(rate: float, n: float) -> float:
    return math.sqrt(max(rate * (1 - rate), 0) / n) if n else 0


def _evidence(data, o, p, stage, day, ratings, discounts=None) -> list[str]:
    """What our own checks found at this outlet that could explain the weak step. The discount comes first for the steps where people
    are looking at a price: it is the reason an owner can act on in a minute."""
    out = []
    start = day - timedelta(days=EVIDENCE_DAYS - 1)
    if stage in ("open", "cart", "buy", "order") and discounts:
        mine, typical = discounts["mine"].get((o.id, p)), discounts["typical"].get(p)
        if mine is not None and typical and typical >= MIN_DISCOUNT and mine <= typical - DISCOUNT_GAP:
            gives = f"gives {_pct(mine)} off" if mine > 0 else "gives no discount"
            out.append(f"Discount: this outlet {gives} on every ₹100 of orders, your typical outlet gives {_pct(typical)}. "
                       f"People who see a smaller offer than elsewhere are more likely to leave the cart.")
    if stage in ("seen", "order", "buy"):
        n = len(plans._offline_days([o.id], p, start, day).get(o.id, ()))
        if n >= 2:
            out.append(f"Offline at lunch or dinner on {n} of the last {EVIDENCE_DAYS} days.")
    if stage in ("order", "cart", "buy"):
        top = rules.top_dishes([o], day).get((o.id, p), [])
        names = {rules._norm(s.item_name): s.item_name for s in plans.StockOut.objects.filter(outlet_id=o.id, platform_id=p, log_date__range=(start, day))}
        for (oid, item), days in sorted(plans._out_days([o.id], p, start, day).items(), key=lambda x: -len(x[1])):
            if item in top and len(days) >= 3 and len(out) < 3:
                out.append(f"{names.get(item, item)} was out of stock for an hour or more on {len(days)} of the last {EVIDENCE_DAYS} days.")
    if stage in ("open", "cart", "order"):
        v = rules.latest_photos([o.id], p, day).get(o.id)
        if v is not None and v < rules.PHOTOS_DONE:
            out.append(f"Only {v:.0f} of every 100 menu items have a photo.")
    if stage in ("open", "cart", "order"):
        spend, got = data.total(o, p, "ad_spend", day - timedelta(days=WINDOW - 1), day), data.total(o, p, "ad_sales", day - timedelta(days=WINDOW - 1), day)
        if spend >= rules.A1_MIN_SPEND and got / spend < rules.A1_ROI:
            out.append(f"Ads: {rules.rs(spend)} spent in 4 weeks brought {rules.rs(got)} of sales credited to them, {rules.rs(got / spend * 100)} for every ₹100.")
    if stage in ("seen", "open", "buy"):
        r, typical = data.wavg(o, p, "listing_rating", day - timedelta(days=WINDOW - 1), day), ratings.get(p)
        if r and typical and r <= typical - RATING_GAP:
            out.append(f"Rating {r:.1f}, your outlets' typical {typical:.1f}.")
    return out


STEP_LABEL = {"open": "People opening your menu", "cart": "Menu opens turning into carts", "buy": "Carts turning into orders", "order": "Menu opens turning into orders"}
STEP_DO = {"open": "Check your rating, your listing photo and the offer shown on the listing card.",
           "cart": "Check your menu photos, your prices and that your best sellers are in stock.",
           "buy": "Check the delivery fee and delivery time shown at checkout, and the offer applied there.",
           "order": "Check delivery time, rating and the offer shown."}
STEP_HI = {"open": "मेन्यू खुलने", "cart": "कार्ट में डालने", "buy": "कार्ट से ऑर्डर बनने", "order": "ऑर्डर करने"}
DEEP_DISCOUNT = 0.20     # the same line the D2 rule draws
LIGHT_DISCOUNT = 0.08
SLIP = 0.10              # a step that moved this much (relative) against the 4 weeks before is said to have slipped
ADS_DEPEND = 0.6         # share of views paid for from which visibility is said to depend on ads
HEAVY_COST = 0.35        # discounts and ads together taking this share of order value is worth a check against margin
MIN_PRIOR_VIEWS = 15000


def _rates(t, cart: bool) -> dict:
    r = {"open": t["menu_views"] / t["impressions"] if t["impressions"] else None}
    if cart:
        r["cart"] = t["add_to_cart"] / t["menu_views"] if t["menu_views"] else None
        r["buy"] = t["delivered_orders"] / t["add_to_cart"] if t["add_to_cart"] else None
    else:
        r["order"] = t["delivered_orders"] / t["menu_views"] if t["menu_views"] else None
    return r


def _reading(app, p, tot, prior, cart) -> dict:
    """One app's 4 weeks as {line, hi, app, actions}: `app` is what the picture draws (stages with their rates against the 4 weeks before,
    what discounts and ads take of the order value, what depends on ads); `actions` are the things to do about it, in the order that
    matters; `line` is the same stages as one plain sentence, for the email and the voice note."""
    now = _rates(tot, cart)
    before = _rates(prior, cart) if prior["impressions"] >= MIN_PRIOR_VIEWS else {}
    counts = {"open": tot["menu_views"], "cart": tot["add_to_cart"], "buy": tot["delivered_orders"], "order": tot["delivered_orders"]}
    names = {"open": "Menu opens", "cart": "Added to cart", "buy": "Orders", "order": "Orders"}
    stages = [{"name": "Views", "count": tot["impressions"], "rate": None, "before": None}]
    stages += [{"name": names[k], "count": counts[k], "rate": v, "before": before.get(k)} for k, v in now.items() if v is not None]
    line = f"{app}: " + ", ".join(f"{big(x['count'])} {x['name'].lower()}" + (f" ({_pct(x['rate'])}%)" if x["rate"] is not None else "") for x in stages) + "."
    hi_line = f"{app}: पिछले 4 हफ़्तों में {big(tot['impressions'])} लोगों ने आपको देखा, {big(tot['menu_views'])} ने मेन्यू खोला और {big(tot['delivered_orders'])} ने ऑर्डर किया।"
    moved = {k: now[k] / before[k] - 1 for k in now if now[k] and before.get(k)}
    billed, given, spend = tot["billed"], tot["given"], tot["ad_spend"]
    actions, hi, cards = [], [], []
    if moved and min(moved.values()) <= -SLIP:
        k = min(moved, key=moved.get)
        cards.append({"app": app, "kind": "slip", "title": f"Fix this first: {STEP_LABEL[k].lower()}", "why": f"Fell from {_pct(before[k])}% to {_pct(now[k])}% against the 4 weeks before.", "do": STEP_DO[k]})
        actions.append(f"{app}: fix this first. {STEP_LABEL[k]} fell from {_pct(before[k])}% to {_pct(now[k])}%. {STEP_DO[k]}")
        hi.append(f"{app}: पहले यह ठीक करें। {STEP_HI[k]} का अनुपात {_pct(before[k])}% से घटकर {_pct(now[k])}% हो गया।")
    share = given / billed if billed >= MIN_BILLED and given > 0 else None
    if share is not None:
        if share >= DEEP_DISCOUNT:
            cards.append({"app": app, "kind": "discount", "title": "Do not raise discounts", "why": f"They already take {_pct(share)}% of order value.", "do": "Put the effort into photos, stock and delivery time."})
            actions.append(f"{app}: do not raise discounts. They already take {_pct(share)}% of order value. Put the effort into photos, stock and delivery time.")
            hi.append(f"{app}: डिस्काउंट न बढ़ाएं। यह पहले से ऑर्डर की कीमत का {_pct(share)}% है। फोटो, स्टॉक और डिलीवरी समय सुधारें।")
        elif share < LIGHT_DISCOUNT and cart and now.get("buy") is not None and now["buy"] < 0.5:
            cards.append({"app": app, "kind": "discount", "title": "Try an offer", "why": f"Discounts are only {_pct(share)}% of order value, and more than half of the carts are never ordered.", "do": "Test one at your weakest outlet."})
            actions.append(f"{app}: try an offer. Discounts are only {_pct(share)}% of order value and more than half of the carts are never ordered. Test one at your weakest outlet.")
    ads = {"spend": spend, "split": False}
    can_split = (spend > 0 and tot["ad_orders"] > 0 and tot["ad_orders"] <= tot["delivered_orders"] and tot["ad_sales"] <= tot[rules.SALES_KPI[p]]
                 and 0 < tot["ad_impressions"] <= tot["impressions"])
    if can_split:
        views, orders_share, cost = tot["ad_impressions"] / tot["impressions"], tot["ad_orders"] / tot["delivered_orders"], spend / tot["ad_orders"]
        aov = billed / tot["delivered_orders"] if billed and tot["delivered_orders"] else 0
        ads = {"spend": spend, "split": True, "views": views, "orders": orders_share, "cost": cost, "aov": aov, "of_order": cost / aov if aov else None}
        if views >= ADS_DEPEND:
            cards.append({"app": app, "kind": "ads", "title": "Do not cut ads suddenly", "why": f"They paid for {_pct(views)}% of your views, so visibility falls with the budget.", "do": "Grow your rating, photos and offers first."})
            actions.append(f"{app}: do not cut ads suddenly. They paid for {_pct(views)}% of your views, so visibility falls with the budget. Grow your rating, photos and offers first.")
            hi.append(f"{app}: ऐड अचानक न घटाएं। {_pct(views)}% व्यू ऐड से आते हैं। पहले रेटिंग, फोटो और ऑफ़र सुधारें।")
    if billed >= MIN_BILLED and (given + spend) / billed >= HEAVY_COST:
        cards.append({"app": app, "kind": "cost", "title": "Check your margin", "why": f"Discounts and ads together take {_pct((given + spend) / billed)}% of order value.", "do": "Compare that with what you keep on each order."})
        actions.append(f"{app}: discounts and ads together take {_pct((given + spend) / billed)}% of order value. Check that against your margin.")
    cost = {"discount": given / billed, "ads": spend / billed} if billed >= MIN_BILLED else None
    return {"line": line, "hi": hi_line, "hi_actions": hi, "actions": actions, "cards": cards,
            "app": {"id": p, "name": app, "stages": stages, "discount": share, "cost": cost, "ads": ads, "slipped": min(moved, key=moved.get) if moved and min(moved.values()) <= -SLIP else None}}


def _cell(rate: float, typical: float) -> dict:
    return {"rate": round(rate, 4), "typical": round(typical, 4), "ratio": round(rate / typical, 3) if typical else None}


def _outlet_row(r: dict, p: str, use_cart: bool, typical: tuple, label: str) -> dict | None:
    """One outlet on one app for the heatmap and the scatter: each step's rate against the client's typical outlet (a step is left out when
    the outlet has too few people at it to judge), the discount share and the orders. None when there is nothing to show."""
    m_open, m_cart, m_buy, m_ord = typical
    imp, mv, od, ct = r["impressions"], r["menu_views"], r["delivered_orders"], r["add_to_cart"]
    cells = {}
    if m_open and imp >= MIN_VIEWS:
        cells["open"] = _cell(mv / imp, m_open)
    if use_cart:
        if m_cart and mv >= MIN_OPENS:
            cells["cart"] = _cell(ct / mv, m_cart)
        if m_buy and ct >= MIN_CARTS:
            cells["buy"] = _cell(od / ct, m_buy)
    elif m_ord and mv >= MIN_OPENS:
        cells["order"] = _cell(od / mv, m_ord)
    if r["prior_days"] >= 14 and r["prior_imp"] >= MIN_VIEWS and r["days"]:
        now_day, before_day = imp / r["days"], r["prior_imp"] / r["prior_days"]
        cells["seen"] = _cell(now_day, before_day)
    if not cells and r["discount"] is None:
        return None
    conv = cells.get("buy") or cells.get("order")
    return {"outlet": label, "platform": p, "orders": round(od), "views": round(imp), "discount": round(r["discount"], 4) if r["discount"] is not None else None,
            "cells": cells, "conv": conv, "worst": min((c["ratio"] for c in cells.values() if c["ratio"] is not None), default=None)}


def compute(data: rules.Data, day) -> dict:
    """{lines, hi, voice, note, leaks, short, focus}: the funnel for the 4 weeks to `day`, and the outlets losing customers."""
    start, end = day - timedelta(days=WINDOW - 1), day
    p_start, p_end = day - timedelta(days=2 * WINDOW - 1), day - timedelta(days=WINDOW)
    lines, hi, voice, rows = [], [], [], defaultdict(dict)
    use_cart, apps, actions, cards = {}, [], [], []
    for p in rules.PLATFORMS:
        app = rules.PLATFORM_NAME[p]
        tot, prior = defaultdict(float), defaultdict(float)
        for o in data.outlets:
            r = rows[(o.id, p)]
            for k in ("impressions", "menu_views", "delivered_orders", "add_to_cart"):
                prior[k] += data.total(o, p, k, p_start, p_end)
            for k in ("impressions", "menu_views", "delivered_orders", "add_to_cart"):
                r[k] = data.total(o, p, k, start, end)
            billed, given, _ = data.before_discount(o, p, start, end)
            r["discount"] = given / billed if billed >= MIN_BILLED else None
            r["days"] = data.days_with(o, p, "impressions", start, end)
            r["prior_days"] = data.days_with(o, p, "impressions", p_start, p_end)
            r["prior_imp"] = data.total(o, p, "impressions", p_start, p_end)
            r["o"] = o
            for k in ("impressions", "menu_views", "delivered_orders", "add_to_cart", "ad_impressions", "ad_orders", "ad_spend", "ad_sales", rules.SALES_KPI[p]):
                tot[k] += data.total(o, p, k, start, end)
            tot["billed"] += data.before_discount(o, p, start, end)[0]
            tot["given"] += data.before_discount(o, p, start, end)[1]
        if tot["impressions"] <= 0 or tot["menu_views"] <= 0:
            continue
        # the cart step, only when the app's figures hang together (carts between menu opens and orders)
        use_cart[p] = tot["add_to_cart"] > 0 and tot["delivered_orders"] <= tot["add_to_cart"] * 1.05 and tot["add_to_cart"] <= tot["menu_views"] * 1.05
        got = _reading(app, p, tot, prior, use_cart[p])
        lines.append(got["line"])
        hi.append(got["hi"])
        hi += got["hi_actions"]
        voice += [got["line"]] + got["actions"]
        apps.append(got["app"])
        actions += got["actions"]
        cards += got["cards"]
    out = {"lines": lines, "hi": hi, "voice": voice, "apps": apps, "actions": actions, "cards": cards, "note": NOTE if any(x["ads"]["split"] for x in apps) else "", "leaks": [], "short": "", "focus": []}
    if not lines:
        return out

    leaks, ratings = [], {}
    discounts = {"mine": {k: r["discount"] for k, r in rows.items() if r.get("discount") is not None}, "typical": {}}
    for p in rules.PLATFORMS:
        shares = [v for (oid, pl), v in discounts["mine"].items() if pl == p]
        discounts["typical"][p] = statistics.median(shares) if len(shares) >= MIN_PEERS else None
    for p in rules.PLATFORMS:
        rated = [data.wavg(r["o"], p, "listing_rating", start, end) for (oid, pl), r in rows.items() if pl == p]
        rated = [x for x in rated if x]
        ratings[p] = statistics.median(rated) if len(rated) >= MIN_PEERS else None
        a = [r["menu_views"] / r["impressions"] for (oid, pl), r in rows.items() if pl == p and r["impressions"] >= MIN_VIEWS and r["days"] >= 14]
        b = [r["delivered_orders"] / r["menu_views"] for (oid, pl), r in rows.items() if pl == p and r["menu_views"] >= MIN_OPENS and r["days"] >= 14]
        c = [r["add_to_cart"] / r["menu_views"] for (oid, pl), r in rows.items() if pl == p and use_cart.get(p) and r["menu_views"] >= MIN_OPENS and r["days"] >= 14]
        d = [r["delivered_orders"] / r["add_to_cart"] for (oid, pl), r in rows.items() if pl == p and use_cart.get(p) and r["add_to_cart"] >= MIN_CARTS and r["days"] >= 14]
        m_open = statistics.median(a) if len(a) >= MIN_PEERS else None
        m_ord = statistics.median(b) if len(b) >= MIN_PEERS else None
        m_cart = statistics.median(c) if len(c) >= MIN_PEERS else None
        m_buy = statistics.median(d) if len(d) >= MIN_PEERS else None
        out.setdefault("typical", {})[p] = {k: (round(v, 4) if v is not None else None) for k, v in (("open", m_open), ("cart", m_cart), ("buy", m_buy), ("order", m_ord), ("discount", discounts["typical"][p]))}
        for (oid, pl), r in rows.items():
            if pl != p or r["days"] < 14:
                continue
            entry = _outlet_row(r, p, use_cart.get(p), (m_open, m_cart, m_buy, m_ord), rules.label(r["o"], data))
            if entry:
                out.setdefault("outlets", []).append(entry)
        for (oid, pl), r in rows.items():
            if pl != p or r["days"] < 14:
                continue
            imp, mv, od, o = r["impressions"], r["menu_views"], r["delivered_orders"], r["o"]
            r_ord = od / mv if mv else (m_ord or 0)
            cands = []
            if m_open and imp >= MIN_VIEWS:
                r_open = mv / imp
                if r_open < BELOW * m_open and m_open - r_open > SIGMAS * _se(m_open, imp):
                    cands.append(((m_open * imp - mv) * (r_ord or 0), "open", r_open, m_open))
            ct = r["add_to_cart"]
            if m_cart and m_buy and mv >= MIN_OPENS:  # the app's cart figures hang together: judge the two halves of "ordering" separately
                r_cart, r_buy = ct / mv, (od / ct if ct else 0)
                if r_cart < BELOW * m_cart and m_cart - r_cart > SIGMAS * _se(m_cart, mv):
                    cands.append(((m_cart * mv - ct) * (r_buy or m_buy), "cart", r_cart, m_cart))
                if ct >= MIN_CARTS and r_buy < BELOW * m_buy and m_buy - r_buy > SIGMAS * _se(m_buy, ct):
                    cands.append((m_buy * ct - od, "buy", r_buy, m_buy))
            elif m_ord and mv >= MIN_OPENS and r_ord < BELOW * m_ord and m_ord - r_ord > SIGMAS * _se(m_ord, mv):
                cands.append((m_ord * mv - od, "order", r_ord, m_ord))
            if r["prior_days"] >= 14 and r["prior_imp"] >= MIN_VIEWS and m_open and r_ord:
                now_day, before_day = imp / r["days"], r["prior_imp"] / r["prior_days"]
                if now_day < BELOW * before_day:
                    cands.append(((before_day - now_day) * r["days"] * (mv / imp if imp else m_open) * r_ord, "seen", now_day, before_day))
            if not cands:
                continue
            gap, stage, mine, typical = max(cands)
            if gap < MIN_GAP:
                continue
            label = rules.label(o, data)
            if stage == "seen":
                said = f"{label} ({rules.PLATFORM_NAME[p]}): {EN_STAGE[stage]}. {big(mine)} views a day, {big(typical)} a day in the 3 weeks before."
                hi_said = f"{label} ({rules.PLATFORM_NAME[p]}): {HI_STAGE[stage]}। रोज़ {big(mine)}, पहले रोज़ {big(typical)}।"
            else:
                phrase = {"open": "people who saw you opened the menu", "cart": "menu opens became carts", "buy": "carts became orders", "order": "menu opens became orders"}[stage]
                said = (f"{label} ({rules.PLATFORM_NAME[p]}): {_pct(mine)}% of {phrase}, against {_pct(typical)}% at your typical outlet. "
                        f"At that rate, about {_gap(gap)} more orders in 4 weeks.")
                hi_said = (f"{label} ({rules.PLATFORM_NAME[p]}): {HI_STAGE[stage]}। {_pct(mine)}%, आपके आम आउटलेट पर {_pct(typical)}%।")
            leaks.append({"outlet_id": o.id, "outlet": label, "platform": p, "stage": stage, "gap": round(gap), "line": said, "hi": hi_said,
                          "evidence": _evidence(data, o, p, stage, day, ratings, discounts)})
    leaks.sort(key=lambda x: -x["gap"])
    out["leaks"] = leaks[:LEAKS]
    out["focus"] = [x["outlet_id"] for x in leaks[:LEAKS * 2]]
    if leaks:
        first = leaks[0]
        more = len({x["outlet_id"] for x in leaks}) - 1
        out["short"] = f"🔴 {EN_STAGE[first['stage']]} at {first['outlet']} ({rules.PLATFORM_NAME[first['platform']]})" + (f" and {more} more outlet{'s' if more > 1 else ''}" if more else "")
    return out
