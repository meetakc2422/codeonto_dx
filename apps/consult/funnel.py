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
MIN_PEERS = 5           # outlets needed to say what a typical outlet does
BELOW = 0.6             # a rate under this share of the typical outlet's is a leak (on frozen fun: 20 of about 80 outlet-apps)
SIGMAS = 2              # and the gap must be this many standard errors wide
MIN_GAP = 10            # orders a leak must cost over WINDOW to be worth mentioning
LEAKS = 3               # outlets named
EVIDENCE_DAYS = 14
RATING_GAP = 0.3
NOTE = ("Credited to ads means the app counted the order after an ad was seen or clicked. Some of those would have come anyway.")

HI_STAGE = {"seen": "कम लोगों ने आपको देखा", "open": "मेन्यू कम खुला", "order": "मेन्यू खोलने वालों ने कम ऑर्डर किया"}
EN_STAGE = {"seen": "Fewer people saw you", "open": "Fewer menu opens than your typical outlet", "order": "Fewer orders from menu opens than your typical outlet"}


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


def _evidence(data, o, p, stage, day, ratings) -> list[str]:
    """What our own checks found at this outlet that could explain the weak step."""
    out = []
    start = day - timedelta(days=EVIDENCE_DAYS - 1)
    if stage in ("seen", "order"):
        n = len(plans._offline_days([o.id], p, start, day).get(o.id, ()))
        if n >= 2:
            out.append(f"Offline at lunch or dinner on {n} of the last {EVIDENCE_DAYS} days.")
    if stage == "order":
        top = rules.top_dishes([o], day).get((o.id, p), [])
        names = {rules._norm(s.item_name): s.item_name for s in plans.StockOut.objects.filter(outlet_id=o.id, platform_id=p, log_date__range=(start, day))}
        for (oid, item), days in sorted(plans._out_days([o.id], p, start, day).items(), key=lambda x: -len(x[1])):
            if item in top and len(days) >= 3 and len(out) < 3:
                out.append(f"{names.get(item, item)} was out of stock for an hour or more on {len(days)} of the last {EVIDENCE_DAYS} days.")
    if stage in ("open", "order"):
        v = rules.latest_photos([o.id], p, day).get(o.id)
        if v is not None and v < rules.PHOTOS_DONE:
            out.append(f"Only {v:.0f} of every 100 menu items have a photo.")
    if stage in ("open", "order"):
        spend, got = data.total(o, p, "ad_spend", day - timedelta(days=WINDOW - 1), day), data.total(o, p, "ad_sales", day - timedelta(days=WINDOW - 1), day)
        if spend >= rules.A1_MIN_SPEND and got / spend < rules.A1_ROI:
            out.append(f"Ads: {rules.rs(spend)} spent in 4 weeks brought {rules.rs(got)} of sales credited to them, {rules.rs(got / spend * 100)} for every ₹100.")
    if stage in ("seen", "open"):
        r, typical = data.wavg(o, p, "listing_rating", day - timedelta(days=WINDOW - 1), day), ratings.get(p)
        if r and typical and r <= typical - RATING_GAP:
            out.append(f"Rating {r:.1f}, your outlets' typical {typical:.1f}.")
    return out


def compute(data: rules.Data, day) -> dict:
    """{lines, hi, voice, note, leaks, short, focus}: the funnel for the 4 weeks to `day`, and the outlets losing customers."""
    start, end = day - timedelta(days=WINDOW - 1), day
    p_start, p_end = day - timedelta(days=2 * WINDOW - 1), day - timedelta(days=WINDOW)
    lines, hi, voice, rows = [], [], [], defaultdict(dict)
    for p in rules.PLATFORMS:
        app = rules.PLATFORM_NAME[p]
        tot = defaultdict(float)
        for o in data.outlets:
            r = rows[(o.id, p)]
            for k in ("impressions", "menu_views", "delivered_orders"):
                r[k] = data.total(o, p, k, start, end)
            r["days"] = data.days_with(o, p, "impressions", start, end)
            r["prior_days"] = data.days_with(o, p, "impressions", p_start, p_end)
            r["prior_imp"] = data.total(o, p, "impressions", p_start, p_end)
            r["o"] = o
            for k in ("impressions", "menu_views", "delivered_orders", "ad_impressions", "ad_orders", "ad_spend", "ad_sales", rules.SALES_KPI[p]):
                tot[k] += data.total(o, p, k, start, end)
        if tot["impressions"] <= 0 or tot["menu_views"] <= 0:
            continue
        opens, orders = tot["menu_views"] / tot["impressions"], tot["delivered_orders"] / tot["menu_views"]
        lines.append(f"{app}, last 4 weeks: {big(tot['impressions'])} views, {big(tot['menu_views'])} menu opens ({_pct(opens)} of every 100 views), "
                     f"{big(tot['delivered_orders'])} orders ({_pct(orders)} of every 100 menu opens).")
        hi.append(f"{app}: पिछले 4 हफ़्तों में {big(tot['impressions'])} लोगों ने आपको देखा, {big(tot['menu_views'])} ने मेन्यू खोला और {big(tot['delivered_orders'])} ने ऑर्डर किया।")
        voice.append(lines[-1])
        if tot["ad_spend"] > 0:
            can_split = (tot["ad_orders"] > 0 and tot["ad_orders"] <= tot["delivered_orders"] and tot["ad_sales"] <= tot[rules.SALES_KPI[p]]
                         and 0 < tot["ad_impressions"] <= tot["impressions"])
            if can_split:
                lines.append(f"{app}: ads paid for {_pct(tot['ad_impressions'] / tot['impressions'])} of every 100 views. {big(tot['ad_orders'])} of the "
                             f"{big(tot['delivered_orders'])} orders were credited to ads and {big(tot['delivered_orders'] - tot['ad_orders'])} came without them. "
                             f"You spent {rules.rs(tot['ad_spend'])} on ads, {rules.rs(tot['ad_spend'] / tot['ad_orders'])} for each credited order.")
                hi.append(f"{app}: {tot['delivered_orders'] and round(tot['ad_orders'] / tot['delivered_orders'] * 100)} ऑर्डर प्रति 100 ऐड से जुड़े थे। ऐड पर {rules.rs(tot['ad_spend'])} खर्च हुए।")
            else:
                lines.append(f"{app}: you spent {rules.rs(tot['ad_spend'])} on ads. {app} credits more to ads than it recorded in all, so we can't split ads from organic here.")
                hi.append(f"{app}: ऐड पर {rules.rs(tot['ad_spend'])} खर्च हुए।")
    out = {"lines": lines, "hi": hi, "voice": voice, "note": NOTE if any("credited" in x for x in lines) else "", "leaks": [], "short": "", "focus": []}
    if not lines:
        return out

    leaks, ratings = [], {}
    for p in rules.PLATFORMS:
        rated = [data.wavg(r["o"], p, "listing_rating", start, end) for (oid, pl), r in rows.items() if pl == p]
        rated = [x for x in rated if x]
        ratings[p] = statistics.median(rated) if len(rated) >= MIN_PEERS else None
        a = [r["menu_views"] / r["impressions"] for (oid, pl), r in rows.items() if pl == p and r["impressions"] >= MIN_VIEWS and r["days"] >= 14]
        b = [r["delivered_orders"] / r["menu_views"] for (oid, pl), r in rows.items() if pl == p and r["menu_views"] >= MIN_OPENS and r["days"] >= 14]
        m_open = statistics.median(a) if len(a) >= MIN_PEERS else None
        m_ord = statistics.median(b) if len(b) >= MIN_PEERS else None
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
            if m_ord and mv >= MIN_OPENS and r_ord < BELOW * m_ord and m_ord - r_ord > SIGMAS * _se(m_ord, mv):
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
                what = "opened your menu" if stage == "open" else "ordered"
                from_ = "saw you" if stage == "open" else "opened your menu"
                said = (f"{label} ({rules.PLATFORM_NAME[p]}): of every 100 people who {from_}, {_pct(mine)} {what}. Your typical outlet: {_pct(typical)}. "
                        f"At that rate, about {_gap(gap)} more orders in 4 weeks.")
                hi_said = (f"{label} ({rules.PLATFORM_NAME[p]}): {HI_STAGE[stage]}। हर 100 में से {_pct(mine)}, आपके आम आउटलेट पर {_pct(typical)}।")
            leaks.append({"outlet_id": o.id, "outlet": label, "platform": p, "stage": stage, "gap": round(gap), "line": said, "hi": hi_said,
                          "evidence": _evidence(data, o, p, stage, day, ratings)})
    leaks.sort(key=lambda x: -x["gap"])
    out["leaks"] = leaks[:LEAKS]
    out["focus"] = [x["outlet_id"] for x in leaks[:LEAKS * 2]]
    if leaks:
        first = leaks[0]
        more = len({x["outlet_id"] for x in leaks}) - 1
        out["short"] = f"🔴 {EN_STAGE[first['stage']]} at {first['outlet']} ({rules.PLATFORM_NAME[first['platform']]})" + (f" and {more} more outlet{'s' if more > 1 else ''}" if more else "")
    return out
