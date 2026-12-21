"""The consultation playbook's rules: what in a client's data is worth telling the owner, worked out in code.

Every number in a finding comes from the database and is formatted here; nothing is invented and no AI is involved. Each finding
says what happened (counts and rupees, not percentages), what to do, how much money is at stake, and how to check later whether
the advice worked. Rule ids match the playbook (F1, O1, D1 ...).

Baselines: daily rules compare a day with the same weekday over the 4 weeks before (the median, needing at least 3 of the 4);
weekly rules compare the last 7 days with the weeks before them.
"""

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from apps.alerts.notify import IST
from apps.insights.models import ItemSalesDaily
from apps.metrics.models import MetricDaily
from apps.outlets.models import BrandOutlet
from apps.stockouts.models import StockOut
from apps.uptime.models import OfflineEpisode

PLATFORMS = ("zomato", "swiggy")
PLATFORM_NAME = {"zomato": "Zomato", "swiggy": "Swiggy"}
SALES_KPI = {"zomato": "gross_revenue", "swiggy": "net_revenue"}  # each app's own sales figure, as the report uses them
KPIS = ["delivered_orders", "gross_revenue", "net_revenue", "avg_order_value", "impressions", "menu_views", "add_to_cart",
        "funnel_orders", "menu_to_order_pct", "discount_given", "ad_spend", "ad_sales", "cancellation_loss", "avg_prep_time",
        "listing_rating", "ad_impressions", "ad_orders"]
HISTORY_DAYS = 56  # two 4-week funnel windows, and more than the 6 weeks the weekly rules compare with

# Rules with no rupee figure are ranked as if they were worth this much (₹), so a top seller running out at dinner still
# outranks a small discount finding. Tune with the team.
RANK = {"O2": 2500, "P1": 100, "R1_low": 2000, "R1": 1200, "O4": 900, "A3": 300}
# How long the same rule on the same outlet stays quiet once told, unless it gets worse (₹ up by WORSE)
REPEAT_DAYS = {"F1": 3, "O1": 3, "O2": 3}
REPEAT_DAYS_WEEKLY = 7
WORSE = 1.25

# thresholds (playbook v1, first guesses)
F1_DROP, F1_MIN_ORDERS = 0.85, 10
STAGE_DROP = 0.85
O1_MIN_MINUTES = 30
MEALTIMES = ((time(12), time(16)), (time(19), time(23)))  # lunch and dinner, India time
O2_ALL_DAY = 480  # a dish out this many minutes was gone for most of the day
O2_TOP, O2_MIN_MINUTES = 10, 60
D1_UP, D1_MIN_RS, D1_FLAT = 1.2, 10, 0.05
D2_SHARE = 0.20
A1_MIN_SPEND, A1_ROI = 1000, 3.0
A3_ROI, A3_MAX_SHARE = 6.0, 0.10
O6_MIN_LOSS, O6_SHARE = 500, 0.01
O4_SLOWER, O4_MIN_SECONDS, O4_MIN_ORDERS = 1.2, 180, 20
F6_DROP, F6_MIN_ORDERS = 0.9, 30
R1_DROP = 0.2
PHOTOS_LOW, PHOTOS_GOOD, PHOTOS_DONE = 80, 95, 90  # share of menu items with a photo: flagged, good, fixed
OPEN_MINUTES = 720  # a typical day's opening hours, to put an offline hour in rupees


@dataclass
class Finding:
    rule: str
    outlet: BrandOutlet
    platform: str
    problem: str
    action: str
    rupees: float | None = None
    level: str = "act"  # act (red), watch (yellow), good (green)
    when: str = "Today"  # Today for daily rules, This week for weekly ones
    facts: dict = field(default_factory=dict)
    followup: dict = field(default_factory=dict)
    key: str = ""
    brands: list = field(default_factory=list)  # a shared kitchen: every brand it hit
    title: str = ""  # a few words for the WhatsApp summary, e.g. "Discounts too high"
    hi_problem: str = ""  # the same, in simple spoken Hindi, for the Hindi voice note
    hi_action: str = ""

    @property
    def hi_when(self) -> str:
        return {"Today": "आज", "This week": "इस हफ़्ते"}.get(self.when, self.when)

    @property
    def rank(self) -> float:
        if self.rupees is not None:
            return self.rupees
        return RANK.get(self.rule if self.rule != "R1" or self.facts.get("now", 5) >= 4 else "R1_low", 0)


# ---------- formatting: the only place numbers become words ----------

def rs(v: float) -> str:
    """₹ the way owners read it: ₹640, ₹6,400, ₹1.84 L. Amounts over ₹1,000 are rounded to the nearest 100."""
    v = float(v or 0)
    if abs(v) >= 1e5:
        return f"₹{v / 1e5:.2f} L"
    if abs(v) >= 1000:
        return f"₹{round(v, -2):,.0f}"
    return f"₹{v:,.0f}"


def minutes(m: float) -> str:
    m = int(round(m))
    h, r = divmod(m, 60)
    if not h:
        return f"{r} minutes"
    return f"{h} hour{'s' if h > 1 else ''}" + (f" {r} minutes" if r else "")


def hi_minutes(m: float) -> str:
    m = int(round(m))
    h, r = divmod(m, 60)
    if not h:
        return f"{r} मिनट"
    return f"{h} {'घंटा' if h == 1 else 'घंटे'}" + (f" {r} मिनट" if r else "")


HI_MEAL = {"lunch": "लंच", "dinner": "डिनर", "breakfast": "नाश्ते", "snacks": "स्नैक्स", "evening snacks": "शाम के स्नैक्स"}


def n(v: float) -> str:
    return f"{round(v):,}"


# ---------- data ----------

class Data:
    """Every daily figure a client's rules need, loaded once: v[(outlet, platform, kpi)][day] = value."""

    def __init__(self, outlets: list[BrandOutlet], day: date):
        self.day, self.outlets = day, outlets
        self.multi_brand = len({o.brand_id for o in outlets}) > 1
        areas = [(o.area or o.outlet_name or "").strip().lower() for o in outlets]
        self.shared_areas = {a for a in areas if a and areas.count(a) > 1}
        self.v = defaultdict(dict)
        self.w = defaultdict(dict)
        rows = MetricDaily.objects.filter(outlet__in=outlets, platform_id__in=PLATFORMS, kpi__code__in=KPIS,
                                          metric_date__range=(day - timedelta(days=HISTORY_DAYS), day))
        for o, p, k, d, val, wt in rows.values_list("outlet_id", "platform_id", "kpi__code", "metric_date", "value", "weight"):
            self.v[(o, p, k)][d] = float(val)
            self.w[(o, p, k)][d] = float(wt) if wt is not None else 1.0

    def pairs(self):
        """(outlet, platform) that had any orders in the 4 weeks."""
        for o in self.outlets:
            for p in PLATFORMS:
                if any(self.v.get((o.id, p, "delivered_orders"), {}).values()):
                    yield o, p

    def has_day(self) -> bool:
        """Are there any figures for the day itself?"""
        return any(self.get(o, p, "delivered_orders", self.day) is not None for o, p in self.pairs())

    def get(self, o, p, k, d):
        return self.v.get((o.id, p, k), {}).get(d)

    def same_weekdays(self, o, p, k, d=None) -> float | None:
        """Median of the same weekday over the 4 weeks before (needs 3 of the 4)."""
        d = d or self.day
        vals = [x for x in (self.get(o, p, k, d - timedelta(days=7 * i)) for i in range(1, 5)) if x is not None]
        return statistics.median(vals) if len(vals) >= 3 else None

    def total(self, o, p, k, start, end) -> float:
        s = self.v.get((o.id, p, k), {})
        return sum(x for d, x in s.items() if start <= d <= end)

    def days_with(self, o, p, k, start, end) -> int:
        return sum(1 for d in self.v.get((o.id, p, k), {}) if start <= d <= end)

    def wavg(self, o, p, k, start, end) -> float | None:
        s, w = self.v.get((o.id, p, k), {}), self.w.get((o.id, p, k), {})
        pts = [(x, w.get(d, 1.0)) for d, x in s.items() if start <= d <= end]
        tw = sum(wt for _, wt in pts)
        return sum(x * wt for x, wt in pts) / tw if tw else None

    def sales(self, o, p, d) -> float | None:
        return self.get(o, p, SALES_KPI[p], d)

    def sales_total(self, o, p, start, end) -> float:
        return self.total(o, p, SALES_KPI[p], start, end)

    def before_discount(self, o, p, start, end) -> tuple[float, float, float]:
        """(order value before discount, discount, orders). Both apps report sales after discount, so the discount is added back.
        Only days with both figures count: discounts arrive about two days after sales."""
        sales, given = self.v.get((o.id, p, SALES_KPI[p]), {}), self.v.get((o.id, p, "discount_given"), {})
        days = [d for d in sales if start <= d <= end and d in given]
        off = sum(given[d] for d in days)
        return sum(sales[d] for d in days) + off, off, sum(self.get(o, p, "delivered_orders", d) or 0 for d in days)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def meal_minutes(a, b) -> float:
    """Minutes between datetimes `a` and `b` that fall inside lunch or dinner (India time)."""
    a, b = a.astimezone(IST), b.astimezone(IST)
    total, day = 0.0, a.date()
    while day <= b.date():
        for h1, h2 in MEALTIMES:
            lo, hi = datetime.combine(day, h1, tzinfo=IST), datetime.combine(day, h2, tzinfo=IST)
            total += max(0.0, (min(b, hi) - max(a, lo)).total_seconds() / 60)
        day += timedelta(days=1)
    return total


# ---------- daily rules ----------

def orders_fell(data: Data) -> list[Finding]:
    """F1 with F2-F5: orders well below a usual day, and the funnel stage where customers were lost."""
    out = []
    for o, p in data.pairs():
        today, base = data.get(o, p, "delivered_orders", data.day), data.same_weekdays(o, p, "delivered_orders")
        if today is None or not base or base < F1_MIN_ORDERS or today > base * F1_DROP:
            continue
        aov = data.same_weekdays(o, p, "avg_order_value") or 0
        imp, b_imp = data.get(o, p, "impressions", data.day), data.same_weekdays(o, p, "impressions")
        mv, b_mv = data.get(o, p, "menu_views", data.day), data.same_weekdays(o, p, "menu_views")
        conv, b_conv = data.get(o, p, "menu_to_order_pct", data.day), data.same_weekdays(o, p, "menu_to_order_pct")
        stages = []
        if imp is not None and b_imp:
            stages.append((imp / b_imp, "seen"))
        if imp and mv is not None and b_imp and b_mv:
            stages.append(((mv / imp) / (b_mv / b_imp), "opened"))
        if conv is not None and b_conv:
            stages.append((conv / b_conv, "ordered"))
        drop, stage = min(stages) if stages else (1, None)
        problem = f"{n(today)} orders yesterday, usually {n(base)}."
        hi = f"कल {n(today)} ऑर्डर आए, आम तौर पर {n(base)}।"
        if stage == "seen" and drop <= STAGE_DROP:
            problem += f" Fewer people saw you in the app: {n(imp)}, usually {n(b_imp)}."
            hi += f" ऐप में कम लोगों ने आपको देखा: {n(imp)}, आम तौर पर {n(b_imp)}।"
            action = "check you were online all day and your rating. If both are fine, try a small ad."
            hi_action = "देखें कि आप पूरे दिन ऑनलाइन थे और आपकी रेटिंग ठीक है। अगर दोनों ठीक हैं, तो एक छोटा ऐड चलाकर देखें।"
        elif stage == "opened" and drop <= STAGE_DROP:
            problem += f" People saw you, but only {n(mv)} opened your menu, usually {n(b_mv)}."
            hi += f" लोगों ने आपको देखा, पर सिर्फ़ {n(mv)} ने मेन्यू खोला, आम तौर पर {n(b_mv)}।"
            action = "compare your cover photo, offer and delivery time with places near you."
            hi_action = "अपनी कवर फ़ोटो, ऑफ़र और डिलीवरी टाइम को आस-पास की जगहों से मिलाकर देखें।"
        elif stage == "ordered" and drop <= STAGE_DROP:
            problem += f" Out of 100 people who opened your menu, {conv:.0f} ordered. Usually {b_conv:.0f}."
            hi += f" मेन्यू खोलने वाले हर 100 लोगों में से {conv:.0f} ने ऑर्डर किया। आम तौर पर {b_conv:.0f}।"
            action = "check your top dishes are in stock, and their photos and prices."
            hi_action = "देखें कि आपकी टॉप डिश स्टॉक में हैं, और उनकी फ़ोटो और दाम ठीक हैं।"
        else:
            action = "check you were online all day and your best sellers were in stock."
            hi_action = "देखें कि आप पूरे दिन ऑनलाइन थे और आपकी बेस्ट सेलर डिश स्टॉक में थीं।"
        out.append(Finding("F1", o, p, problem, action, rupees=(base - today) * aov, title="Fewer orders", hi_problem=hi, hi_action=hi_action,
                           facts={"orders": today, "usual": base, "stage": stage, "aov": aov},
                           followup={"type": "metric", "kpi": "delivered_orders", "base": base, "target": 0.9, "direction": "up", "days": 7, "weekday": True}))
    return out


def offline(data: Data) -> list[Finding]:
    """O1 and O7: offline in opening hours, from our own checks. Outlets at one address (a shared kitchen) become one finding."""
    by_pair = defaultdict(list)
    eps = OfflineEpisode.objects.filter(outlet__in=data.outlets, platform_id__in=PLATFORMS, log_date=data.day).order_by("first_detected_at")
    for e in eps:
        end = e.restored_at or e.last_detected_at
        mins = e.downtime_minutes or max(0, (end - e.first_detected_at).total_seconds() / 60)
        by_pair[(e.outlet_id, e.platform_id)].append((e, mins, meal_minutes(e.first_detected_at, end)))
    outlets = {o.id: o for o in data.outlets}
    found = []
    for (oid, p), eps in by_pair.items():
        total = sum(m for _, m, _ in eps)
        if total < O1_MIN_MINUTES:
            continue
        o = outlets[oid]
        base_sales = data.same_weekdays(o, p, SALES_KPI[p]) or 0
        times = ", ".join(f"{e.first_detected_at.astimezone(IST):%-I:%M %p}" for e, _, _ in eps[:3])
        found.append((o, p, total, base_sales * total / OPEN_MINUTES, times, sum(x for _, _, x in eps)))
    groups = defaultdict(list)
    for f in found:
        addr = _norm(f[0].address)
        groups[(addr or f"outlet{f[0].id}", f[1], round(f[2] / 15))].append(f)  # same address, app and about the same downtime
    out = []
    for items in groups.values():
        o, p, total, _, times, meals = items[0]
        brands = sorted({i[0].brand.name for i in items})
        shared = len(brands) > 1
        problem = f"{PLATFORM_NAME[p]} was off for {minutes(total)} (from {times})" + (f" for {len(brands)} brands: {', '.join(brands)}." if shared else ".")
        hi = f"{PLATFORM_NAME[p]} {hi_minutes(total)} तक बंद रहा ({times} से)" + (f", {len(brands)} ब्रांड के लिए: {', '.join(brands)}।" if shared else "।")
        out.append(Finding("O7" if shared else "O1", o, p, problem, "keep the tablet on and charged, and check the internet.",
                           title="Store offline", hi_problem=hi, hi_action="टैबलेट चालू और चार्ज रखें, और इंटरनेट चेक करें।",
                           rupees=sum(i[3] for i in items), facts={"minutes": total, "meal_minutes": meals, "outlets": [i[0].id for i in items]}, brands=brands,
                           followup={"type": "offline", "outlets": [i[0].id for i in items], "platform": p, "days": 7}))
    return out


def top_dishes(outlets, day: date) -> dict[tuple, list]:
    """{(outlet id, platform): its O2_TOP best-selling dishes of the 4 weeks before `day`, best first (normalised names)}."""
    rows = (ItemSalesDaily.objects.filter(outlet__in=outlets, platform_id__in=PLATFORMS, day__range=(day - timedelta(days=28), day - timedelta(days=1)))
            .values_list("outlet_id", "platform_id", "item_name", "quantity"))
    qty = defaultdict(float)
    for o, p, item, q in rows:
        qty[(o, p, _norm(item))] += float(q)
    top = defaultdict(list)
    for (o, p, item), _ in sorted(qty.items(), key=lambda x: -x[1]):
        if len(top[(o, p)]) < O2_TOP:
            top[(o, p)].append(item)
    return top


def top_seller_out(data: Data) -> list[Finding]:
    """O2: one of the outlet's 10 best sellers out of stock for an hour or more."""
    top = top_dishes(data.outlets, data.day)
    outlets = {o.id: o for o in data.outlets}
    worst = {}
    for s in StockOut.objects.filter(outlet__in=data.outlets, platform_id__in=PLATFORMS, log_date=data.day):
        ranked = top.get((s.outlet_id, s.platform_id), [])
        name = _norm(s.item_name)
        if name not in ranked:
            continue
        end = s.restored_at or s.last_detected_at
        mins = s.downtime_minutes or max(0, (end - s.first_detected_at).total_seconds() / 60)
        k = (s.outlet_id, s.platform_id, name)
        if mins >= O2_MIN_MINUTES and mins > worst.get(k, (0,))[0]:
            worst[k] = (mins, s, ranked.index(name) + 1)
    out = []
    for (oid, p, name), (mins, s, pos) in worst.items():
        all_day = mins >= O2_ALL_DAY
        when = f" at {s.mealtime.lower()}" if s.mealtime and not all_day else ""
        meal = s.mealtime.lower() if s.mealtime else "service"
        hi_meal = HI_MEAL.get(meal, meal)
        out.append(Finding("O2", outlets[oid], p, f"{s.item_name}, one of your top {O2_TOP} dishes, was out of stock for {minutes(mins)}{' (most of the day)' if all_day else when}.",
                           f"restock {s.item_name} today, or switch it off on the app until it is back." if all_day else f"check {s.item_name} stock before {meal}.",
                           key=f"O2:{oid}:{p}:{name}", title=f"{s.item_name} ran out",
                           hi_problem=f"{s.item_name}, आपकी टॉप {O2_TOP} डिश में से एक, " + (f"{hi_meal} में " if s.mealtime and not all_day else "") + f"{hi_minutes(mins)} तक स्टॉक में नहीं थी।",
                           hi_action=f"आज {s.item_name} का स्टॉक भरें, या वापस आने तक ऐप पर बंद रखें।" if all_day else f"{hi_meal} से पहले {s.item_name} का स्टॉक चेक करें।",
                           facts={"item": s.item_name, "minutes": mins, "position": pos},
                           followup={"type": "stockout", "outlet": oid, "platform": p, "item": name, "days": 7}))
    return out


# ---------- weekly rules (last 7 days) ----------

def _week(data):
    d = data.day
    return d - timedelta(days=6), d


def deeper_discount(data: Data) -> list[Finding]:
    """D1: more discount per order than the 2 weeks before, but no more orders."""
    out = []
    s7, e7 = _week(data)
    s14, e14 = s7 - timedelta(days=14), s7 - timedelta(days=1)
    for o, p in data.pairs():
        o7, o14 = data.total(o, p, "delivered_orders", s7, e7), data.total(o, p, "delivered_orders", s14, e14)
        if data.days_with(o, p, "delivered_orders", s14, e14) < 12 or o14 / 14 < 5 or not o7:
            continue
        d7, d14 = data.total(o, p, "discount_given", s7, e7) / o7, data.total(o, p, "discount_given", s14, e14) / o14
        per7, per14 = o7 / 7, o14 / 14
        if d7 >= d14 * D1_UP and d7 - d14 >= D1_MIN_RS and abs(per7 / per14 - 1) <= D1_FLAT:
            out.append(Finding("D1", o, p, f"You now give about {rs(d7)} off per order (it was {rs(d14)}), but orders stayed the same: {per7:.0f} a day, before {per14:.0f}.",
                               "go back to the smaller offer.", rupees=(d7 - d14) * o7, when="This week", title="Bigger discount, same orders",
                               hi_problem=f"अब आप हर ऑर्डर पर लगभग {rs(d7)} की छूट देते हैं (पहले {rs(d14)}), पर ऑर्डर उतने ही रहे: रोज़ {per7:.0f}, पहले {per14:.0f}।",
                               hi_action="पुराना छोटा ऑफ़र वापस लगाएँ।",
                               facts={"per_order": d7, "before": d14, "orders_day": per7},
                               followup={"type": "dpo", "base": d14, "orders_day": per14, "target": 1.05, "direction": "down", "days": 7}))
    return out


def discount_share(data: Data) -> list[Finding]:
    """D2: discounts take a large share of sales."""
    out = []
    s7, e7 = _week(data)
    for o, p in data.pairs():
        billed, given, orders = data.before_discount(o, p, s7, e7)
        if billed < 5000 or not orders or given / billed < D2_SHARE:
            continue
        aov = billed / orders
        out.append(Finding("D2", o, p, f"{rs(given / billed * 100)} of every ₹100 of orders went on discounts in the last 7 days ({rs(given)} in all).",
                           f"set the offer's minimum order a little above your average bill before discount, {rs(aov)}.", rupees=given - billed * D2_SHARE,
                           when="This week", title="Discounts too high",
                           hi_problem=f"पिछले 7 दिनों में ऑर्डर के हर ₹100 में से {rs(given / billed * 100)} छूट में गए (कुल {rs(given)})।",
                           hi_action=f"ऑफ़र का मिनिमम ऑर्डर छूट से पहले के औसत बिल {rs(aov)} से थोड़ा ऊपर रखें।",
                           facts={"given": given, "billed": billed, "aov": aov},
                           followup={"type": "share", "kpi": "discount_given", "base": given / billed, "target": D2_SHARE, "direction": "down", "days": 14}))
    return out


def ads(data: Data) -> list[Finding]:
    """A1 weak ad return (and where the money would do better), A3 strong ads with room to grow."""
    out, rois = [], {}
    s7, e7 = _week(data)
    s14 = data.day - timedelta(days=13)
    for o, p in data.pairs():
        spend, got = data.total(o, p, "ad_spend", s7, e7), data.total(o, p, "ad_sales", s7, e7)
        if spend >= A1_MIN_SPEND:
            rois[(o.id, p)] = (got / spend, o)
    for o, p in data.pairs():
        spend, got = data.total(o, p, "ad_spend", s7, e7), data.total(o, p, "ad_sales", s7, e7)
        if spend >= A1_MIN_SPEND and got / spend < A1_ROI:
            roi = got / spend
            best = max(((r, bo) for (bid, bp), (r, bo) in rois.items() if bp == p and bid != o.id and r >= 5), default=None, key=lambda x: x[0])
            action = f"cut the ad budget here and move it to {label(best[1], data)}, where ads bring {rs(best[0] * 100)} for every ₹100." if best else "pause or cut the ad budget here."
            hi_action = f"यहाँ ऐड का बजट कम करें और {label(best[1], data)} में लगाएँ, जहाँ हर ₹100 पर {rs(best[0] * 100)} की बिक्री आती है।" if best else "यहाँ ऐड का बजट रोकें या कम करें।"
            out.append(Finding("A1", o, p, f"Ads: {rs(spend)} spent in 7 days brought {rs(got)} of sales, {rs(roi * 100)} for every ₹100.", action,
                               title="Ads not paying back", hi_action=hi_action,
                               hi_problem=f"ऐड: 7 दिनों में {rs(spend)} खर्च हुए और {rs(got)} की बिक्री आई, यानी हर ₹100 पर {rs(roi * 100)}।",
                               rupees=spend * (1 - roi / A1_ROI), when="This week", facts={"spend": spend, "ad_sales": got},
                               followup={"type": "roi", "base": roi, "target": A1_ROI, "direction": "up", "days": 7}))
        spend14, got14 = data.total(o, p, "ad_spend", s14, e7), data.total(o, p, "ad_sales", s14, e7)
        sales14 = data.sales_total(o, p, s14, e7)
        if spend14 >= A1_MIN_SPEND and got14 / spend14 >= A3_ROI and sales14 and spend14 / sales14 < A3_MAX_SHARE:
            out.append(Finding("A3", o, p, f"Ads are working: {rs(spend14)} in 2 weeks brought {rs(got14)} of sales, {rs(got14 / spend14 * 100)} for every ₹100.",
                               "raise the ad budget by a quarter for 2 weeks and watch the return.", level="good", when="This week", title="Ads working well",
                               hi_problem=f"ऐड अच्छा चल रहा है: 2 हफ़्तों में {rs(spend14)} से {rs(got14)} की बिक्री आई, यानी हर ₹100 पर {rs(got14 / spend14 * 100)}।",
                               hi_action="2 हफ़्तों के लिए ऐड का बजट एक चौथाई बढ़ाएँ और नतीजा देखें।",
                               facts={"spend": spend14, "ad_sales": got14},
                               followup={"type": "roi", "base": got14 / spend14, "target": 4.0, "direction": "up", "days": 14}))
    return out


def cancellations(data: Data) -> list[Finding]:
    """O6: cancelled orders cost real money."""
    out = []
    s7, e7 = _week(data)
    for o, p in data.pairs():
        loss, sales = data.total(o, p, "cancellation_loss", s7, e7), data.sales_total(o, p, s7, e7)
        if loss >= O6_MIN_LOSS and sales and loss >= sales * O6_SHARE:
            out.append(Finding("O6", o, p, f"Cancelled orders lost {rs(loss)} in the last 7 days.",
                               "switch off dishes that run out, and check the kitchen at peak hours.", rupees=loss, when="This week",
                               title="Cancellations costing money", hi_problem=f"पिछले 7 दिनों में कैंसल ऑर्डर से {rs(loss)} का नुकसान हुआ।",
                               hi_action="जो डिश खत्म हो जाएँ उन्हें बंद करें, और पीक टाइम पर किचन चेक करें।",
                               facts={"loss": loss, "sales": sales},
                               followup={"type": "metric", "kpi": "cancellation_loss", "base": loss / 7, "target": 0.5, "direction": "down", "days": 7}))
    return out


def slow_kitchen(data: Data) -> list[Finding]:
    """O4: food takes much longer to prepare than usual."""
    out = []
    s7, e7 = _week(data)
    s28, e28 = s7 - timedelta(days=28), s7 - timedelta(days=1)
    for o, p in data.pairs():
        if data.total(o, p, "delivered_orders", s7, e7) < O4_MIN_ORDERS:
            continue
        now, before = data.wavg(o, p, "avg_prep_time", s7, e7), data.wavg(o, p, "avg_prep_time", s28, e28)
        if now and before and now >= before * O4_SLOWER and now - before >= O4_MIN_SECONDS:
            out.append(Finding("O4", o, p, f"Food took {now / 60:.0f} minutes to get ready in the last 7 days. Usually {before / 60:.0f}.",
                               "add a hand at the busiest hour, or pause slow dishes at peak.", level="watch", when="This week", title="Kitchen slower",
                               hi_problem=f"पिछले 7 दिनों में खाना तैयार होने में {now / 60:.0f} मिनट लगे। आम तौर पर {before / 60:.0f}।",
                               hi_action="सबसे व्यस्त घंटे में एक हाथ और लगाएँ, या पीक टाइम पर धीमी डिश रोकें।",
                               facts={"seconds": now, "usual": before},
                               followup={"type": "metric", "kpi": "avg_prep_time", "base": before, "target": 1.1, "direction": "down", "days": 7}))
    return out


def smaller_bills(data: Data) -> list[Finding]:
    """F6: the average bill fell."""
    out = []
    s7, e7 = _week(data)
    s28, e28 = s7 - timedelta(days=28), s7 - timedelta(days=1)
    for o, p in data.pairs():
        b7, _, o7 = data.before_discount(o, p, s7, e7)  # before discount, so a bigger offer doesn't read as a smaller bill
        b28, _, o28 = data.before_discount(o, p, s28, e28)
        if o7 < F6_MIN_ORDERS or o28 < F6_MIN_ORDERS:
            continue
        a7, a28 = b7 / o7, b28 / o28
        if a28 and a7 <= a28 * F6_DROP:
            out.append(Finding("F6", o, p, f"The average bill before discount was {rs(a7)} in the last 7 days. Usually {rs(a28)}.",
                               "add a combo of your two best sellers.", rupees=(a28 - a7) * o7, level="watch", when="This week", title="Smaller average bill",
                               hi_problem=f"पिछले 7 दिनों में छूट से पहले औसत बिल {rs(a7)} रहा। आम तौर पर {rs(a28)}।", hi_action="अपनी दो बेस्ट सेलर डिश का एक कॉम्बो जोड़ें।",
                               facts={"aov": a7, "usual": a28},
                               followup={"type": "aov", "base": a28, "target": 0.95, "direction": "up", "days": 14}))
    return out


def rating(data: Data) -> list[Finding]:
    """R1: the app rating slipped, or fell below 4."""
    out = []
    for o, p in data.pairs():
        s = data.v.get((o.id, p, "listing_rating"), {})
        recent = [d for d in s if d <= data.day and d > data.day - timedelta(days=7)]
        old = [d for d in s if data.day - timedelta(days=35) <= d <= data.day - timedelta(days=28)]
        if not recent or not old:
            continue
        now, then = s[max(recent)], s[max(old)]
        if then - now >= R1_DROP - 1e-9 or (now < 4.0 <= then):
            out.append(Finding("R1", o, p, f"Your {PLATFORM_NAME[p]} rating fell from {then:.1f} to {now:.1f} stars in 4 weeks.",
                               "read this week's low-star reviews and fix the most common complaint.", level="act" if now < 4 else "watch", title="Rating slipping",
                               hi_problem=f"आपकी {PLATFORM_NAME[p]} रेटिंग 4 हफ़्तों में {then:.1f} से गिरकर {now:.1f} स्टार हो गई।",
                               hi_action="इस हफ़्ते के कम स्टार वाले रिव्यू पढ़ें और सबसे आम शिकायत ठीक करें।",
                               when="This week", facts={"now": now, "then": then},
                               followup={"type": "metric", "kpi": "listing_rating", "base": now, "target": 1.0, "direction": "up", "days": 14, "last": True}))
    return out


def latest_photos(ids, platform: str, day: date) -> dict[int, float]:
    """{outlet: the latest share of menu items with photos, from the two weeks up to `day`}."""
    rows = (MetricDaily.objects.filter(outlet_id__in=ids, platform_id=platform, kpi__code="menu_images_pct",
                                       metric_date__range=(day - timedelta(days=13), day))
            .order_by("metric_date").values_list("outlet_id", "value"))
    return {o: float(v) for o, v in rows}


def missing_photos(data: Data) -> list[Finding]:
    """P1: menu items without a photo, where another of the client's outlets shows it can be done."""
    out = []
    outlets = {o.id: o for o in data.outlets}
    for p in PLATFORMS:
        share = latest_photos(outlets, p, data.day)
        if not any(v >= PHOTOS_GOOD for v in share.values()):
            continue
        for oid, v in share.items():
            if v < PHOTOS_LOW:
                out.append(Finding("P1", outlets[oid], p, f"Only {v:.0f} of every 100 menu items have a photo.", "add the missing photos.",
                                   level="watch", when="This week", title="Menu photos missing", facts={"photos": v},
                                   hi_problem=f"मेन्यू की हर 100 चीज़ों में से सिर्फ़ {v:.0f} पर फोटो है।", hi_action="बची हुई फोटो जोड़ें।",
                                   followup={"type": "photos", "target": PHOTOS_DONE, "days": 14}))
    return out


RULES = [missing_photos, orders_fell, offline, top_seller_out, deeper_discount, discount_share, ads, cancellations, slow_kitchen, smaller_bills, rating]


def label(o: BrandOutlet, data: "Data") -> str:
    """The outlet as the owner calls it: its area, with the brand in front when the client has several brands, and the listing's
    own name when two of the client's outlets share an area (two kitchens' listings in Sector 59, say)."""
    place = (o.area or o.outlet_name or "").strip() or o.brand.name
    if place.lower() in data.shared_areas and o.outlet_name and o.outlet_name.strip().lower() != place.lower():
        place = f"{o.outlet_name.strip()}, {place}"
    return f"{o.brand.name}, {place}" if data.multi_brand and o.brand.name.lower() not in place.lower() else place


def findings(outlets: list[BrandOutlet], day: date) -> tuple[list[Finding], Data]:
    data = Data(outlets, day)
    out = []
    for rule in RULES:
        out += rule(data)
    for f in out:
        f.key = f.key or f"{f.rule}:{f.outlet.id}:{f.platform}"
    out.sort(key=lambda f: -f.rank)
    return out, data
