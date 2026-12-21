"""The plan that goes with a consultation: one problem at a time, at a few outlets, checked after two weeks.

Which plan depends on what is wrong. They are tried in the order a customer meets them, and the first one the figures support
is suggested: outlets going offline at mealtimes, then a top dish running out, then missing menu photos, then ads that earn
little. A client has at most one plan that is suggested or running. Staff mark when the owner starts it; while it runs the
consultation reports on it, and when the two weeks' figures are in it says whether it worked.
"""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from apps.alerts.notify import IST
from apps.metrics.models import MetricDaily
from apps.stockouts.models import StockOut
from apps.uptime.models import OfflineEpisode, UptimeDaily

from . import rules
from .models import ConsultPlan

DAYS = 14               # how long a change is tried
OUTLETS = 3             # outlets in one plan
STALE = 14              # a suggestion not started in this many days is dropped; a dismissed kind isn't repeated for as long
RESULT_SHOWN = 7        # days a finished plan's result stays in the message
COOL = 28               # outlets just worked on aren't picked for the same kind again for this long

# offline / stock: bad days in the last 7
MEALTIMES = ((time(12), time(16)), (time(19), time(23)))  # lunch and dinner
OFF_MINUTES, OFF_DAYS = 30, 2
OUT_MINUTES, OUT_DAYS = 60, 3
FIXED = 0.25            # a problem is fixed when it happens at most this share as often as before
CHECKED_DAYS = 10       # days of our own checks needed to say an outlet stayed online
# ads
LOOKBACK = 28           # days of figures
MIN_DAYS = 21
MIN_SPEND = 4000        # ₹ over LOOKBACK
WEAK = 3.0              # ad sales per rupee below this is weak (the same line as the A1 finding)
MIN_ORDERS = 40         # the changed outlets' usual orders over DAYS: fewer can't show anything
KEEP_DROP = 0.25        # keep the change if orders fell less than this against the outlets left alone
SPEND_CAME_DOWN = 0.75


def _d(day: date) -> str:
    return f"{day.day} {day:%b}"


# ---------- what each kind of plan reads ----------

def _offline_days(ids, platform, start, end) -> dict[int, set]:
    """{outlet: days it was offline for OFF_MINUTES or more inside lunch or dinner}."""
    out = defaultdict(set)
    rows = OfflineEpisode.objects.filter(outlet_id__in=ids, platform_id=platform, log_date__range=(start - timedelta(days=1), end))
    for e in rows:
        a = e.first_detected_at.astimezone(IST)
        b = (e.restored_at or e.last_detected_at).astimezone(IST)
        day = a.date()
        while day <= b.date():
            for h1, h2 in MEALTIMES:
                lo, hi = datetime.combine(day, h1, tzinfo=IST), datetime.combine(day, h2, tzinfo=IST)
                if start <= day <= end and (min(b, hi) - max(a, lo)).total_seconds() >= OFF_MINUTES * 60:
                    out[e.outlet_id].add(day)
            day += timedelta(days=1)
    return out


def _out_days(ids, platform, start, end) -> dict[tuple, set]:
    """{(outlet, dish): days it was out of stock for OUT_MINUTES or more}."""
    out = defaultdict(set)
    rows = StockOut.objects.filter(outlet_id__in=ids, platform_id=platform, log_date__range=(start, end))
    for s in rows:
        end_at = s.restored_at or s.last_detected_at
        if (s.downtime_minutes or (end_at - s.first_detected_at).total_seconds() / 60) >= OUT_MINUTES:
            out[(s.outlet_id, rules._norm(s.item_name))].add(s.log_date)
    return out


def _ad_figures(ids, platform, start, end) -> dict:
    out = defaultdict(lambda: defaultdict(dict))
    rows = MetricDaily.objects.filter(outlet_id__in=ids, platform_id=platform, kpi__code__in=("ad_spend", "ad_sales", "delivered_orders"),
                                      metric_date__range=(start, end))
    for o, k, d, v in rows.values_list("outlet_id", "kpi__code", "metric_date", "value"):
        out[o][k][d] = float(v)
    return out


def _sum(figures, ids, kpi) -> float:
    return sum(sum(figures[i][kpi].values()) for i in ids)


# ---------- the kinds ----------

class Kind:
    code, lag = "", 1
    holds = ()  # finding rules not to show for the plan's outlets while it is open
    problem, hi = "", ""  # the problem in a few words, and the plan in spoken Hindi

    def suggest(self, by_id, day, data, skip, focus=None) -> tuple[float, dict] | None:
        """(how much it matters, {platform, outlets, compare}) or None. With `focus`, only those outlets are changed."""
        raise NotImplementedError


class Open(Kind):
    code = "open"
    holds = ("O1", "O7")
    problem, hi = "Offline at mealtimes", "लंच और डिनर के समय ऑनलाइन रहें"

    def suggest(self, by_id, day, data, skip, focus=None):
        best = None
        for platform in rules.PLATFORMS:
            bad = _offline_days(by_id, platform, day - timedelta(days=6), day)
            picked = sorted(((len(v), o) for o, v in bad.items() if len(v) >= OFF_DAYS and o not in skip and (focus is None or o in focus)), reverse=True)[:OUTLETS]
            score = sum(n for n, _ in picked)
            if picked and (best is None or score > best[0]):
                best = (score, {"platform": platform, "compare": [], "outlets": [{"id": o, "name": rules.label(by_id[o], data), "days": n} for n, o in picked]})
        return best

    def title(self, app):
        return f"stay online at lunch and dinner ({app})"

    def proposed(self, plan):
        lines = [f"{x['name']}: offline for {OFF_MINUTES} minutes or more at lunch or dinner on {x['days']} of the last 7 days." for x in plan.outlets]
        lines.append("Change, for 2 weeks: keep the order tablet charged and online through lunch (12 to 4) and dinner (7 to 11), and name one person on each shift to check it.")
        lines.append("It worked if these spells almost stop.")
        return lines

    def _counts(self, plan, end):
        ids = [x["id"] for x in plan.outlets]
        days = (end - plan.started_on).days + 1
        during = sum(len(v) for v in _offline_days(ids, plan.platform, plan.started_on, end).values())
        before = sum(x["days"] for x in plan.outlets) * days / 7
        return days, during, before

    def progress(self, plan, end):
        days, during, before = self._counts(plan, end)
        return f"First {days} days: {during} outlet-days with a mealtime spell (at the old rate it would be about {before:.0f})."

    def verdict(self, plan):
        end = plan.started_on + timedelta(days=DAYS - 1)
        for x in plan.outlets:
            checked = UptimeDaily.objects.filter(outlet_id=x["id"], platform_id=plan.platform, day__range=(plan.started_on, end), checks__gt=0).count()
            if checked < CHECKED_DAYS:
                return "unclear", f"Our checks covered only {checked} of the {DAYS} days at {x['name']}, so we can't tell."
        _, during, before = self._counts(plan, end)
        said = f"Days with a mealtime spell: {during} in 2 weeks, against about {before:.0f} at the old rate."
        return ("worked", said) if during <= before * FIXED else ("not_yet", said + " Still happening: check the internet and the tablet at these outlets.")


class Stock(Kind):
    code = "stock"
    holds = ("O2",)
    problem, hi = "Best sellers running out", "सबसे ज़्यादा बिकने वाली चीज़ें खत्म न होने दें"

    def suggest(self, by_id, day, data, skip, focus=None):
        best = None
        for platform in rules.PLATFORMS:
            out = _out_days(by_id, platform, day - timedelta(days=6), day)
            if not out:
                continue
            top = rules.top_dishes(by_id.values(), day)
            picked, seen = [], set()
            for n, o, item in sorted(((len(v), o, i) for (o, i), v in out.items()), reverse=True):
                if n >= OUT_DAYS and o not in skip and (focus is None or o in focus) and o not in seen and item in top.get((o, platform), []):
                    name = StockOut.objects.filter(outlet_id=o, platform_id=platform).order_by("-log_date").values_list("item_name", flat=True)
                    real = next((x for x in name if rules._norm(x) == item), item)
                    picked.append({"id": o, "name": rules.label(by_id[o], data), "days": n, "item": item, "dish": real})
                    seen.add(o)
                if len(picked) == OUTLETS:
                    break
            score = sum(x["days"] for x in picked)
            if picked and (best is None or score > best[0]):
                best = (score, {"platform": platform, "compare": [], "outlets": picked})
        return best

    def title(self, app):
        return f"stop best sellers running out ({app})"

    def proposed(self, plan):
        lines = [f"{x['name']}: {x['dish']} was out of stock for an hour or more on {x['days']} of the last 7 days." for x in plan.outlets]
        lines.append("Change, for 2 weeks: count these dishes before lunch and before dinner, and prepare or reorder when they are low.")
        lines.append("It worked if they almost stop running out.")
        return lines

    def _counts(self, plan, end):
        ids = [x["id"] for x in plan.outlets]
        days = (end - plan.started_on).days + 1
        out = _out_days(ids, plan.platform, plan.started_on, end)
        during = sum(len(out.get((x["id"], x["item"]), ())) for x in plan.outlets)
        return days, during, sum(x["days"] for x in plan.outlets) * days / 7

    def progress(self, plan, end):
        days, during, before = self._counts(plan, end)
        return f"First {days} days: these dishes ran out {during} times (at the old rate it would be about {before:.0f})."

    def verdict(self, plan):
        _, during, before = self._counts(plan, plan.started_on + timedelta(days=DAYS - 1))
        said = f"These dishes ran out on {during} days in 2 weeks, against about {before:.0f} at the old rate."
        return ("worked", said) if during <= before * FIXED else ("not_yet", said + " Still running out: order more, or plan the quantity by day.")


class Photos(Kind):
    code, lag = "photos", 3
    holds = ("P1",)
    problem, hi = "Menu photos missing", "मेन्यू में बची हुई फोटो जोड़ें"

    def suggest(self, by_id, day, data, skip, focus=None):
        best = None
        for platform in rules.PLATFORMS:
            share = rules.latest_photos(by_id, platform, day)
            good = [o for o, v in share.items() if v >= rules.PHOTOS_GOOD]
            low = sorted((v, o) for o, v in share.items() if v < rules.PHOTOS_LOW and o not in skip and (focus is None or o in focus))[:OUTLETS]
            if not good or not low:
                continue
            score = sum(100 - v for v, _ in low)
            if best is None or score > best[0]:
                best = (score, {"platform": platform, "compare": [{"id": o, "name": rules.label(by_id[o], data)} for o in good[:OUTLETS]],
                                "outlets": [{"id": o, "name": rules.label(by_id[o], data), "photos": round(v)} for v, o in low]})
        return best

    def title(self, app):
        return f"add the missing menu photos ({app})"

    def proposed(self, plan):
        have = "; ".join(x["name"] for x in plan.compare)
        lines = [f"{x['name']}: only {x['photos']} of every 100 menu items have a photo." for x in plan.outlets]
        lines.append(f"Change, within 2 weeks: add the missing photos. {have} already have nearly all: copy their photos across.")
        lines.append(f"Done when each has photos on at least {rules.PHOTOS_DONE} of every 100 items.")
        return lines

    def progress(self, plan, end):
        share = rules.latest_photos([x["id"] for x in plan.outlets], plan.platform, end)
        return "Now: " + ", ".join(f"{x['name']} {round(share[x['id']])}%" if x["id"] in share else f"{x['name']} no new figure" for x in plan.outlets) + " with photos."

    def verdict(self, plan):
        share = rules.latest_photos([x["id"] for x in plan.outlets], plan.platform, plan.started_on + timedelta(days=DAYS + self.lag - 1))
        if len(share) < len(plan.outlets):
            return "unclear", "The menu figures for some of these outlets aren't in."
        said = self.progress(plan, plan.started_on + timedelta(days=DAYS + self.lag - 1))
        return ("worked", said) if all(v >= rules.PHOTOS_DONE for v in share.values()) else ("not_yet", said + " Photos are still missing.")


class Ads(Kind):
    code, lag = "ads", 2
    holds = ("A1", "A3")
    problem, hi = "Ads not paying back", "जहाँ ऐड से कम बिक्री आती है वहाँ ऐड का बजट घटाएँ"

    def suggest(self, by_id, day, data, skip, focus=None):
        best = None
        for platform in rules.PLATFORMS:
            figures = _ad_figures(by_id, platform, day - timedelta(days=LOOKBACK - 1), day)
            eligible = []
            for oid, f in figures.items():
                spend = sum(f["ad_spend"].values())
                if len(f["ad_spend"]) >= MIN_DAYS and spend >= MIN_SPEND:
                    sales = sum(f["ad_sales"].values())
                    eligible.append((sales / spend, oid, spend, sales, sum(f["delivered_orders"].values())))
            eligible.sort()
            change = [x for x in eligible if x[0] < WEAK and x[1] not in skip and (focus is None or x[1] in focus)][:OUTLETS]
            compare = [x for x in eligible if x not in change][:OUTLETS]
            share = DAYS / LOOKBACK
            if not change or not compare or sum(x[4] for x in change) * share < MIN_ORDERS or sum(x[4] for x in compare) * share < MIN_ORDERS / 2:
                continue
            wasted = sum(x[2] - x[3] / WEAK for x in change)
            if best is None or wasted > best[0]:
                def row(x):
                    return {"id": x[1], "name": rules.label(by_id[x[1]], data), "spend": round(x[2]), "sales": round(x[3]), "daily": round(x[2] / LOOKBACK, -1)}
                best = (wasted, {"platform": platform, "outlets": [row(x) for x in change], "compare": [row(x) for x in compare]})
        return best

    def title(self, app):
        return f"spend less on ads where they earn least ({app})"

    def proposed(self, plan):
        lines = [f"{x['name']}: {rules.rs(x['spend'])} on ads in the last 4 weeks, {rules.rs(x['sales'])} of sales credited to them." for x in plan.outlets]
        lines.append("Change, for 2 weeks: halve the daily ad budget. " + "; ".join(
            f"{x['name']} from about {rules.rs(x['daily'])} to {rules.rs(round(x['daily'] / 2, -1))}" for x in plan.outlets) + ".")
        lines.append(f"Leave unchanged, to compare: {', '.join(x['name'] for x in plan.compare)}.")
        lines.append("Keep the change if orders fall by less than a quarter against the unchanged outlets. Undo it if they halve in the first week.")
        lines.append("While it runs: stay online, keep best sellers in stock and don't change discounts.")
        return lines

    def measure(self, plan, end) -> dict:
        """Orders and ad spend from the start up to `end`, against the same number of days before the start."""
        days = (end - plan.started_on).days + 1
        ids = [x["id"] for x in plan.outlets + plan.compare]
        before = _ad_figures(ids, plan.platform, plan.started_on - timedelta(days=days), plan.started_on - timedelta(days=1))
        during = _ad_figures(ids, plan.platform, plan.started_on, end)
        out = {"days": days}
        for group, rows in (("change", plan.outlets), ("compare", plan.compare)):
            mine = [x["id"] for x in rows]
            for when, figures in (("before", before), ("during", during)):
                out[f"{group}_orders_{when}"] = _sum(figures, mine, "delivered_orders")
                out[f"{group}_spend_{when}"] = _sum(figures, mine, "ad_spend")
        a, b, c = out["change_orders_before"], out["compare_orders_before"], out["compare_orders_during"]
        out["against_compare"] = (out["change_orders_during"] / a) / (c / b) - 1 if a and b and c else None
        return out

    def progress(self, plan, end):
        m = self.measure(plan, end)
        line = (f"First {m['days']} days: ad spend {rules.rs(m['change_spend_during'])} (it was {rules.rs(m['change_spend_before'])}), "
                f"{rules.n(m['change_orders_during'])} orders (it was {rules.n(m['change_orders_before'])}).")
        if m["days"] >= 7 and m["against_compare"] is not None and m["against_compare"] <= -0.5:
            line += " Orders have halved against the unchanged outlets: put the budget back now."
        return line

    def verdict(self, plan):
        m = self.measure(plan, plan.started_on + timedelta(days=DAYS - 1))
        if m["change_spend_during"] > m["change_spend_before"] * SPEND_CAME_DOWN:
            return "unclear", f"Ad spend didn't come down much ({rules.rs(m['change_spend_before'])} before, {rules.rs(m['change_spend_during'])} after), so this wasn't a real test."
        if m["against_compare"] is None or m["change_orders_before"] < MIN_ORDERS * 0.75:
            return "unclear", "Too few orders to tell."
        said = (f"Ad spend fell by {rules.rs(m['change_spend_before'] - m['change_spend_during'])}. Orders at these outlets went from "
                f"{rules.n(m['change_orders_before'])} to {rules.n(m['change_orders_during'])}; at the unchanged ones from "
                f"{rules.n(m['compare_orders_before'])} to {rules.n(m['compare_orders_during'])}.")
        if m["against_compare"] >= -KEEP_DROP:
            return "worked", said + " Keep the lower budget."
        return "not_yet", said + " Put the budget back."


KINDS = [Open(), Stock(), Photos(), Ads()]  # the order they are tried in
BY_CODE = {k.code: k for k in KINDS}


# ---------- choosing, showing and closing ----------

def open_plan(client) -> ConsultPlan | None:
    return ConsultPlan.objects.filter(client=client, status__in=("proposed", "running")).order_by("-id").first()


def _find(client, day, by_id, data, scopes):
    """The first (kind, suggestion) any kind of plan finds, looking at each scope of outlets in turn (None = anywhere)."""
    for scope in scopes:
        for kind in KINDS:
            past = ConsultPlan.objects.filter(client=client, kind=kind.code)
            if past.filter(status="dismissed", finished_on__gt=day - timedelta(days=STALE)).exists():
                continue
            skip = {x["id"] for p in past.filter(status="done", finished_on__gt=day - timedelta(days=COOL)) for x in p.outlets}
            found = kind.suggest(by_id, day, data, skip, scope)
            if found:
                return kind, found[1]
    return None


def current(client, day: date, outlets, focus=None) -> ConsultPlan | None:
    """The plan the consultation for `day` talks about: the open one, else one that just finished, else a new suggestion.
    A new one is looked for first at the outlets where the funnel is losing customers (`focus`), then anywhere. A suggestion
    nobody has started is replaced when it doesn't touch those outlets and one that does can be made."""
    data = rules.Data(outlets, day)  # only for the outlets' names
    by_id = {o.id: o for o in outlets}
    plan = open_plan(client)
    if plan and plan.status == "proposed" and focus and not {x["id"] for x in plan.outlets} & set(focus):
        better = _find(client, day, by_id, data, [set(focus)])
        if better:
            plan.delete()
            return ConsultPlan.objects.create(client=client, kind=better[0].code, proposed_on=day, **better[1])
    if plan:
        return plan
    done = ConsultPlan.objects.filter(client=client, status="done", finished_on__gt=day - timedelta(days=RESULT_SHOWN)).order_by("-finished_on", "-id").first()
    if done:
        return done
    found = _find(client, day, by_id, data, [set(focus), None] if focus else [None])
    return ConsultPlan.objects.create(client=client, kind=found[0].code, proposed_on=day, **found[1]) if found else None


def held(plan: ConsultPlan | None, finding) -> bool:
    """Should this finding be left out because it would contradict the open plan, or spoil its comparison?"""
    if plan is None or plan.status == "done":
        return False
    return (finding.rule in BY_CODE[plan.kind].holds and finding.platform == plan.platform
            and finding.outlet.id in {x["id"] for x in plan.outlets + plan.compare})


def section(plan: ConsultPlan | None, day: date) -> dict:
    """What the consultation says about the plan: {} or {id, state, title, lines}."""
    if plan is None:
        return {}
    kind, app = BY_CODE[plan.kind], rules.PLATFORM_NAME[plan.platform]
    names = ", ".join(x["name"] for x in plan.outlets)
    def out(state, title, lines):
        """`short` is the plan's line in the WhatsApp message; `hi` is what the Hindi voice note says."""
        more = len(plan.outlets) - 1
        where = f"{kind.problem} at {plan.outlets[0]['name']} ({app})" + (f" and {more} more outlet{'s' if more > 1 else ''}" if more else "")
        if state == "new":
            short, hi = f"🔴 {where}", "आपके लिए एक प्लान"
        elif state == "running":
            day_n = min(max((day - plan.started_on).days + 1, 0), DAYS)
            short, hi = f"🟡 Plan running, day {day_n} of {DAYS}: {where}", "आपका प्लान चल रहा है"
        else:
            short, hi = f"🟡 Plan result is in: {where}", "आपके प्लान का नतीजा रिपोर्ट में है"
        return {"id": plan.id, "state": state, "title": title, "lines": lines, "short": short, "hi": f"{hi}: {kind.hi}। {names}, {app}।"}
    if plan.status == "done":
        return out("result", f"Your plan: the result ({app})", [f"{names}. {plan.result_text}"])
    if plan.status == "proposed":
        return out("new", f"Suggested plan: {kind.title(app)}", kind.proposed(plan))
    title = f"Your plan: {kind.title(app)}"
    if day < plan.started_on:
        return out("running", title, [f"Starts {_d(plan.started_on)} at {names}."])
    elapsed = (day - plan.started_on).days + 1
    if elapsed >= DAYS + kind.lag:
        return out("result", title + ": the result", [f"{names}. {kind.verdict(plan)[1]}"])
    lines = [f"Day {min(elapsed, DAYS)} of {DAYS} at {names}."]
    end = plan.started_on + timedelta(days=min(elapsed - kind.lag + 1, DAYS) - 1)
    if end >= plan.started_on:
        lines.append(kind.progress(plan, end))
    return out("running", title, lines)


def finish(today: date) -> int:
    """Close running plans whose figures are all in, and drop suggestions nobody started."""
    done = 0
    for plan in ConsultPlan.objects.filter(status="running"):
        kind = BY_CODE[plan.kind]
        if today < plan.started_on + timedelta(days=DAYS + kind.lag):
            continue
        plan.result, plan.result_text = kind.verdict(plan)
        plan.status, plan.finished_on = "done", today
        plan.save()
        done += 1
    ConsultPlan.objects.filter(status="proposed", proposed_on__lt=today - timedelta(days=STALE)).update(status="dismissed", finished_on=today)
    return done
