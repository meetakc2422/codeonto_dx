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


STEP = {"open": ("people who saw you", "opened the menu"), "cart": ("menu opens", "added to the cart"), "buy": ("carts", "became orders"), "order": ("menu opens", "became orders")}
STEP_HI = {"open": "मेन्यू खोलने", "cart": "कार्ट में डालने", "buy": "कार्ट से ऑर्डर बनने", "order": "ऑर्डर करने"}
DEEP_DISCOUNT = 0.20     # the same line the D2 rule draws
LIGHT_DISCOUNT = 0.08
SLIP = 0.10              # a step that moved this much (relative) against the 4 weeks before is said to have slipped or improved
ADS_DEPEND = 0.6         # share of views paid for from which visibility is said to depend on ads
MIN_PRIOR_VIEWS = 15000


def _rates(t, cart: bool) -> dict:
    r = {"open": t["menu_views"] / t["impressions"] if t["impressions"] else None}
    if cart:
        r["cart"] = t["add_to_cart"] / t["menu_views"] if t["menu_views"] else None
        r["buy"] = t["delivered_orders"] / t["add_to_cart"] if t["add_to_cart"] else None
    else:
        r["order"] = t["delivered_orders"] / t["menu_views"] if t["menu_views"] else None
    return r


def _reading(app, p, tot, prior, cart) -> tuple[list[str], list[str]]:
    """What the app's 4 weeks mean, not just what they were: one line of numbers, then what it says about where the business slipped,
    what discounts and ads cost, and what to look at. Lines starting with an arrow are the reading. (English lines, Hindi lines.)"""
    now = _rates(tot, cart)
    steps = " ".join(f"of every 100 {STEP[k][0]}, {_pct(v)} {STEP[k][1]};" for k, v in now.items() if v is not None).rstrip(";") + "."
    en = [f"{app}: {big(tot['impressions'])} views became {big(tot['delivered_orders'])} orders in 4 weeks. {steps[0].upper() + steps[1:]}"]
    hi = [f"{app}: पिछले 4 हफ़्तों में {big(tot['impressions'])} लोगों ने आपको देखा, {big(tot['menu_views'])} ने मेन्यू खोला और {big(tot['delivered_orders'])} ने ऑर्डर किया।"]
    before = _rates(prior, cart) if prior["impressions"] >= MIN_PRIOR_VIEWS else {}
    moved = {k: now[k] / before[k] - 1 for k in now if now[k] and before.get(k)}
    if moved:
        worst, best = min(moved, key=moved.get), max(moved, key=moved.get)
        if moved[worst] <= -SLIP:
            who, what = STEP[worst]
            en.append(f"→ Of every 100 {who}, {_pct(now[worst])} {what}, down from {_pct(before[worst])} in the 4 weeks before. That is the step that slipped.")
            hi.append(f"{app}: {STEP_HI[worst]} का अनुपात पिछले 4 हफ़्तों के {_pct(before[worst])} से घटकर {_pct(now[worst])} हो गया।")
        elif moved[best] >= SLIP:
            who, what = STEP[best]
            en.append(f"→ Of every 100 {who}, {_pct(now[best])} {what}, up from {_pct(before[best])} in the 4 weeks before. That step improved.")
            hi.append("")
        else:
            en.append("→ Every step is about where it was in the 4 weeks before: nothing has slipped.")
            hi.append("")
    billed, given, spend = tot["billed"], tot["given"], tot["ad_spend"]
    if billed >= MIN_BILLED and given > 0:
        share = given / billed
        if share >= DEEP_DISCOUNT:
            en.append(f"→ Discounts are deep: {_pct(share)} of every 100 of order value ({rules.rs(given)}). Offers are already generous, so a bigger discount is unlikely to bring "
                      f"more carts. Photos, stock and delivery time are the better levers.")
            hi.append(f"{app}: डिस्काउंट बहुत ज़्यादा है, हर 100 रुपये में {_pct(share)} रुपये। और डिस्काउंट से कार्ट नहीं बढ़ेंगे; फोटो, स्टॉक और डिलीवरी समय देखें।")
        elif share < LIGHT_DISCOUNT and cart and now.get("buy") is not None and now["buy"] < 0.5:
            en.append(f"→ Discounts are light ({_pct(share)} of every 100) and more than half of the carts are not ordered. An offer may help turn them into orders.")
            hi.append("")
        if spend > 0:
            en.append(f"→ Together, discounts and ads take {_pct((given + spend) / billed)} of every 100 of order value.")
            hi.append("")
    if spend > 0:
        can_split = (tot["ad_orders"] > 0 and tot["ad_orders"] <= tot["delivered_orders"] and tot["ad_sales"] <= tot[rules.SALES_KPI[p]]
                     and 0 < tot["ad_impressions"] <= tot["impressions"])
        if can_split:
            views, orders_share, cost = tot["ad_impressions"] / tot["impressions"], tot["ad_orders"] / tot["delivered_orders"], spend / tot["ad_orders"]
            aov = billed / tot["delivered_orders"] if billed and tot["delivered_orders"] else 0
            of_order = f", about {_pct(cost / aov * 100)}% of an average order of {rules.rs(aov)}" if aov else ""
            depend = " Your visibility depends on ads: if the budget stops, expect views to fall." if views >= ADS_DEPEND else ""
            en.append(f"→ Ads paid for {_pct(views)} of every 100 views, and {_pct(orders_share)} of every 100 orders are credited to them, at {rules.rs(cost)} each{of_order}.{depend}")
            hi.append(f"{app}: {round(orders_share * 100)} ऑर्डर प्रति 100 ऐड से जुड़े थे। ऐड पर {rules.rs(spend)} खर्च हुए।")
        else:
            en.append(f"→ You spent {rules.rs(spend)} on {app} ads, but {app} credits more to ads than it recorded in all, so we can't tell how much they brought.")
            hi.append(f"{app}: ऐड पर {rules.rs(spend)} खर्च हुए।")
    return en, hi


def compute(data: rules.Data, day) -> dict:
    """{lines, hi, voice, note, leaks, short, focus}: the funnel for the 4 weeks to `day`, and the outlets losing customers."""
    start, end = day - timedelta(days=WINDOW - 1), day
    p_start, p_end = day - timedelta(days=2 * WINDOW - 1), day - timedelta(days=WINDOW)
    lines, hi, voice, rows = [], [], [], defaultdict(dict)
    use_cart = {}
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
        got, got_hi = _reading(app, p, tot, prior, use_cart[p])
        for text, text_hi in zip(got, got_hi):
            lines.append(text)
            voice.append(text.removeprefix("→ "))
            if text_hi:
                hi.append(text_hi)
    out = {"lines": lines, "hi": hi, "voice": voice, "note": NOTE if any("credited" in x for x in lines) else "", "leaks": [], "short": "", "focus": []}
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
                what = {"open": "opened your menu", "cart": "added something to the cart", "buy": "ordered", "order": "ordered"}[stage]
                from_ = {"open": "saw you", "cart": "opened your menu", "buy": "added something to the cart", "order": "opened your menu"}[stage]
                said = (f"{label} ({rules.PLATFORM_NAME[p]}): of every 100 people who {from_}, {_pct(mine)} {what}. Your typical outlet: {_pct(typical)}. "
                        f"At that rate, about {_gap(gap)} more orders in 4 weeks.")
                hi_said = (f"{label} ({rules.PLATFORM_NAME[p]}): {HI_STAGE[stage]}। हर 100 में से {_pct(mine)}, आपके आम आउटलेट पर {_pct(typical)}।")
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
