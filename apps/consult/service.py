"""The daily consultation: build it from the rules, write the owner's message, send it, and check earlier advice.

`manage.py run_consultations` runs every half hour (cron), like the daily sales report. Between SEND_FROM and SEND_UNTIL (India
time) it builds one consultation per switched-on client for yesterday, once yesterday's figures are in for every brand (or at
WAIT_UNTIL with what is there, naming what is missing), and sends it at once. No one approves it: a failed send is retried on
the next runs, up to MAX_TRIES. Staff can see every message on the dashboard's Consultations page.

The message is written by code from the findings, so every number in it is one the rules worked out from the database.
"""

import logging
import secrets
from pathlib import Path
from datetime import date, time, timedelta

from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone as djtz

from apps.alerts.daily_report import readiness
from apps.alerts.models import AlertDelivery
from apps.alerts.notify import IST, MAX_TRIES, _cfg, _whatsapp
from apps.outlets.models import BrandOutlet
from apps.stockouts.models import StockOut
from apps.uptime.models import OfflineEpisode

from . import funnel, plans, rules, templates
from .models import Advice, Consultation, ConsultSetting

log = logging.getLogger(__name__)
SEND_FROM, WAIT_UNTIL, SEND_UNTIL = time(8), time(11), time(20)
TOP = 3  # lines in the owner's message, the plan's among them
# What the owner is told, most urgent first: only what needs no interpreting. Every other finding stays on the staff page.
OWNER_RULES = {"O2": 1, "P1": 2}  # an outage is not listed: how long an outlet was off is not the owner's business here, and the funnel names it as a reason when it matters
LINK_DAYS = 7  # the owner's page and its voice notes are gone a week after sending


# ---------- writing ----------

GREETING = "Greetings from Codeonto."
DOT = {"act": "🔴", "watch": "🟡", "good": "🟢"}
HI_WEEKDAY = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]


def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def link(c: Consultation) -> str:
    return _cfg("SITE_URL", "https://compass.codeonto.com").rstrip("/") + f"/c/{c.token}"


def where(f: rules.Finding, data: rules.Data) -> str:
    return f"Kitchen at {(f.outlet.area or f.outlet.outlet_name).strip()}" if f.rule == "O7" else rules.label(f.outlet, data)


def line(f: rules.Finding, data: rules.Data, more: int = 0) -> str:
    """One finding in full: where, what happened, what to do."""
    also = f" The same at {more} more outlet{'s' if more > 1 else ''}." if more else ""
    return f"{where(f, data)} ({rules.PLATFORM_NAME[f.platform]}): {f.problem} {f.when}: {f.action}{also}"


def short(f: rules.Finding, data: rules.Data, more: int = 0) -> str:
    """One finding as a WhatsApp summary line: a colour mark, a few words, and where."""
    place = where(f, data)
    at = f"the {place[0].lower() + place[1:]}" if f.rule == "O7" else place
    also = f" and {more} more outlet{'s' if more > 1 else ''}" if more else ""
    return f"{DOT[f.level]} {f.title} at {at} ({rules.PLATFORM_NAME[f.platform]}){also}"


def headlines(data: rules.Data) -> tuple[str, str]:
    """Yesterday's sales against a usual day of the same weekday, in English and Hindi."""
    total = usual = 0.0
    have_usual = True
    for o, p in data.pairs():
        total += data.sales(o, p, data.day) or 0
        u = data.same_weekdays(o, p, rules.SALES_KPI[p])
        if u is None:
            have_usual = False
        usual += u or 0
    en = f"Yesterday ({_day(data.day)}): sales {rules.rs(total)}."
    hi = f"कल ({data.day.day} {data.day:%b}) की बिक्री: {rules.rs(total)}।"
    if have_usual and usual:
        en += f" A usual {data.day:%A}: {rules.rs(usual)}."
        hi += f" आम {HI_WEEKDAY[data.day.weekday()]} को: {rules.rs(usual)}।"
    return en, hi


def _as_dict(f: rules.Finding, data: rules.Data, repeat: bool = False) -> dict:
    return {"key": f.key, "rule": f.rule, "outlet_id": f.outlet.id, "outlet": rules.label(f.outlet, data), "where": where(f, data),
            "brand": f.outlet.brand.name, "brands": f.brands, "platform": f.platform, "problem": f.problem, "action": f.action,
            "when": f.when, "level": f.level, "rupees": round(f.rupees) if f.rupees is not None else None, "line": line(f, data),
            "title": f.title, "hi_problem": f.hi_problem, "hi_action": f.hi_action, "hi_when": f.hi_when,
            "repeat": repeat, "top": False, "more": 0, "facts": f.facts}


def earlier_advice(client, day: date) -> list[Advice]:
    return list(Advice.objects.filter(consultation__client=client, checked_at__date__gt=day - timedelta(days=7)).exclude(result="pending")
                .select_related("outlet__brand").order_by("-checked_at"))


def email_text(c: Consultation, top: list[dict], earlier: list[Advice]) -> str:
    out = [GREETING, c.header, "", f"Listen and see the details: {link(c)} (this link works for {LINK_DAYS} days)", ""]
    if c.missing:
        out += [f"Some figures were not in yet: {c.missing}.", ""]
    if c.funnel.get("lines"):
        out += ["WHAT IS HAPPENING, LAST 4 WEEKS"] + [f"- {x}" for x in c.funnel["lines"]] + ([c.funnel["note"]] if c.funnel.get("note") else []) + [""]
    if c.funnel.get("actions"):
        out += ["WHAT TO DO"] + [f"{i}. {x}" for i, x in enumerate(c.funnel["actions"], 1)] + [""]
    if c.funnel.get("leaks"):
        out.append("OUTLETS TO FIX FIRST")
        for i, x in enumerate(c.funnel["leaks"], 1):
            out.append(f"{i}. {x['line']}")
            out += [f"   - {e}" for e in x["evidence"]] or ["   - Nothing in our checks explains it yet: we can see where, not why."]
        out.append("")
    if c.plan:
        out += [c.plan["title"].upper()] + [f"- {x}" for x in c.plan["lines"]] + [""]
    if top:
        out += ["ALSO TODAY" if c.plan else "MOST IMPORTANT TODAY"] + [f"{i}. {f['line']}" for i, f in enumerate(top, 1)] + [""]
    elif not c.plan and not c.funnel.get("leaks"):
        out += ["No sold-out best sellers or missing menu photos to flag.", ""]
    if earlier:
        out.append("EARLIER ADVICE: DID IT WORK?")
        out += [f"- {a.outlet.brand.name}, {a.outlet.area or a.outlet.outlet_name}: {a.action[0].upper() + a.action[1:]} {a.result_text}" for a in earlier]
        out.append("")
    out.append("Reply to the WhatsApp message with any question.")
    return "\n".join(out)


# ---------- building ----------

def outlets_of(client) -> list[BrandOutlet]:
    return list(BrandOutlet.objects.filter(brand__client=client, brand__is_active=True, is_active=True).select_related("brand"))


def _told_recently(client, day: date) -> dict:
    """key -> (day told, ₹) for advice sent in the last week."""
    rows = (Advice.objects.filter(consultation__client=client, consultation__status="sent",
                                  given_on__range=(day - timedelta(days=rules.REPEAT_DAYS_WEEKLY), day - timedelta(days=1)))
            .values_list("key", "given_on", "rupees"))
    out = {}
    for k, d, r in rows:
        if k not in out or d > out[k][0]:
            out[k] = (d, float(r) if r is not None else None)
    return out


def _is_repeat(f: rules.Finding, told: dict, day: date) -> bool:
    if f.key not in told:
        return False
    when, rupees = told[f.key]
    quiet = rules.REPEAT_DAYS.get(f.rule, rules.REPEAT_DAYS_WEEKLY)
    if (day - when).days >= quiet:
        return False
    return not (f.rupees and rupees and f.rupees >= rupees * rules.WORSE)


def missing_data(client, day: date) -> str:
    out = []
    for brand in client.brands.filter(is_active=True):
        ready, what = readiness(brand, day)
        if not ready and what != "no orders in the week before":
            out.append(f"{brand.name}: {what}")
    return "; ".join(out)


@transaction.atomic
def build(client, day: date, missing: str = "") -> Consultation | None:
    """Work out the day's consultation and save it, unsent. One already sent is left alone, and nothing is built for a day with
    no figures at all (the message would say all is normal when we simply don't know)."""
    existing = Consultation.objects.filter(client=client, day=day).first()
    if existing and existing.status == "sent":
        return None
    outlets = outlets_of(client)
    found, data = rules.findings(outlets, day)
    if not data.has_day():
        return None
    flow = funnel.compute(data, day)
    plan = plans.current(client, day, outlets, focus=flow["focus"])
    found = [f for f in found if not plans.held(plan, f)]
    told = _told_recently(client, day)
    everything, owner = [], []
    for f in found:
        d = _as_dict(f, data, _is_repeat(f, told, day))
        everything.append(d)
        if f.rule in OWNER_RULES and not d["repeat"] and (f.rule not in ("O1", "O7") or f.facts.get("meal_minutes", 0) >= rules.O1_MIN_MINUTES):
            owner.append((f, d))
    # worst first within a kind: longest offline, fewest photos
    owner.sort(key=lambda x: (OWNER_RULES[x[0].rule], -x[0].facts.get("minutes", 0), x[0].facts.get("photos", 0)))
    section = plans.section(plan, day)
    slots = TOP - bool(section) - bool(flow["short"])
    top = []
    for f, d in owner:
        # one line per kind of problem
        if len(top) < slots and not any(OWNER_RULES[t.rule] == OWNER_RULES[f.rule] for t, _ in top):
            top.append((f, d))
    more = {}  # other outlets with the same kind of problem (an outlet with three dishes out counts once)
    for f, d in top:
        more[f.key] = len({g.outlet.id for g, _ in owner if OWNER_RULES[g.rule] == OWNER_RULES[f.rule]} - {f.outlet.id})
        d["top"], d["more"], d["line"] = True, more[f.key], line(f, data, more[f.key])
    shorts = ([flow["short"]] if flow["short"] else []) + ([section["short"]] if section else [])
    shorts += [short(f, data, more[f.key]) for f, _ in top]
    c = existing or Consultation(client=client, day=day, token=secrets.token_urlsafe(24))
    c.header, c.header_hi = headlines(data)
    c.findings, c.missing = everything, missing
    c.plan, c.funnel = section, flow
    c.whatsapp_params = [c.header] + shorts if shorts else [c.header]
    c.text = templates.render(c.whatsapp_params)  # exactly what the owner sees on WhatsApp
    c.email_text = email_text(c, [d for _, d in top], earlier_advice(client, day))
    c.save()
    c.advice.all().delete()
    for f, d in top:
        Advice.objects.create(consultation=c, outlet=f.outlet, platform=f.platform, rule=f.rule, key=f.key, given_on=day, problem=f.problem,
                              action=f.action, rupees=round(f.rupees, 2) if f.rupees is not None else None, followup=f.followup,
                              due=day + timedelta(days=f.followup.get("days", 7)))
    return c


# ---------- sending ----------

def template(c: Consultation) -> str:
    """One approved template per number of findings (Meta refuses empty parameters): daily_account_report_0 ... _3."""
    return f"{_cfg('WHATSAPP_TEMPLATE_CONSULT', 'daily_account_report')}_{len(c.whatsapp_params) - 1}"


def send(c: Consultation) -> str | None:
    """Send by WhatsApp and email. None when at least one went, else the errors."""
    setting = ConsultSetting.objects.filter(client=c.client).first()
    phone, mail = (setting.phone(), setting.mail()) if setting else (c.client.contact_phone.strip(), c.client.contact_email.strip())
    errors, sent = [], False
    if phone:
        err = _whatsapp(phone, template(c), c.whatsapp_params, url_suffix=c.token)
        AlertDelivery.objects.create(client=c.client, kind="consult", ref=f"consult:{c.id}", channel="whatsapp", address=phone,
                                     status="failed" if err else "sent", summary=c.header, error=err or "")
        errors += [f"WhatsApp: {err}"] if err else []
        sent = sent or not err
    if mail:
        try:
            send_mail(f"Codeonto consultation · {_day(c.day)}", c.email_text, None, [mail])
            err = None
        except Exception as e:  # noqa: BLE001
            err = str(e) or e.__class__.__name__
        AlertDelivery.objects.create(client=c.client, kind="consult", ref=f"consult:{c.id}", channel="email", address=mail,
                                     status="failed" if err else "sent", summary=c.header, error=err or "")
        errors += [f"Email: {err}"] if err else []
        sent = sent or not err
    if not phone and not mail:
        errors.append("No WhatsApp number or email for this client")
    c.status, c.error, c.tries = ("sent" if sent else "failed"), "; ".join(errors), c.tries + 1
    c.sent_at = djtz.now() if sent else None
    c.save()
    return None if sent else c.error


# ---------- the owner's page: 7 days, then gone ----------

def expires_at(c: Consultation):
    return (c.sent_at or c.created_at) + timedelta(days=LINK_DAYS)


def is_live(c: Consultation) -> bool:
    return djtz.now() < expires_at(c)


def clean_audio(now=None) -> int:
    """Delete voice notes older than LINK_DAYS. Their links have expired, so nobody can play them any more."""
    root = Path(_cfg("CONSULT_AUDIO_DIR", ""))
    if not root.is_dir():
        return 0
    cutoff = (now or djtz.now()).timestamp() - LINK_DAYS * 86400
    gone = 0
    for f in root.glob("*.wav"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
                gone += 1
        except OSError:
            pass
    return gone


# ---------- follow-up ----------

def _window(a: Advice) -> tuple[date, date]:
    return a.given_on + timedelta(days=1), a.due


def check(a: Advice) -> tuple[str, str]:
    """(result, a sentence with the numbers) for advice whose window has ended."""
    fu, (start, end) = a.followup, _window(a)
    o, p = a.outlet, a.platform
    data = rules.Data([o], end)
    kind = fu.get("type")
    if kind == "metric":
        if fu.get("weekday"):
            v = data.get(o, p, fu["kpi"], a.given_on + timedelta(days=7))
            said = "the same day a week later"
        elif fu.get("last"):
            s = data.v.get((o.id, p, fu["kpi"]), {})
            v = s[max(s)] if s else None
            said = "now"
        else:
            days = data.days_with(o, p, fu["kpi"], start, end)
            v = data.total(o, p, fu["kpi"], start, end) / days if days else None
            said = "a day since"
        if v is None:
            return "unclear", "No figures yet to tell."
        ok = v >= fu["base"] * fu["target"] if fu["direction"] == "up" else v <= fu["base"] * fu["target"]
        fmt = {"delivered_orders": lambda x: f"{rules.n(x)} orders", "cancellation_loss": lambda x: f"{rules.rs(x)} lost to cancellations",
               "avg_prep_time": lambda x: f"{x / 60:.0f} minutes to get food ready", "listing_rating": lambda x: f"a {x:.1f} rating"}.get(fu["kpi"], lambda x: f"{x:,.0f}")
        return ("worked" if ok else "not_yet"), f"Then {fmt(fu['base'])}, {said} {fmt(v)}."
    orders = data.total(o, p, "delivered_orders", start, end)
    days = max(1, (end - start).days + 1)
    if kind == "dpo":
        if not orders:
            return "unclear", "No orders in the days after."
        dpo = data.total(o, p, "discount_given", start, end) / orders
        ok = dpo <= fu["base"] * fu["target"] and orders / days >= fu["orders_day"] * 0.95
        return ("worked" if ok else "not_yet"), f"Discount per order now {rules.rs(dpo)} (target {rules.rs(fu['base'])}), {orders / days:.0f} orders a day."
    if kind == "share":
        billed, given, _ = data.before_discount(o, p, start, end)
        if not billed:
            return "unclear", "No sales in the days after."
        share = given / billed
        return ("worked" if share <= fu["target"] else "not_yet"), f"Discounts now {rules.rs(share * 100)} of every ₹100 of orders."
    if kind == "roi":
        spend = data.total(o, p, "ad_spend", start, end)
        if not spend:
            return ("worked" if fu["direction"] == "up" and fu["base"] < fu["target"] else "unclear"), "No ad spend since."
        roi = data.total(o, p, "ad_sales", start, end) / spend
        return ("worked" if roi >= fu["target"] else "not_yet"), f"Ads now bring {rules.rs(roi * 100)} for every ₹100."
    if kind == "aov":
        billed, _, orders = data.before_discount(o, p, start, end)
        if not orders:
            return "unclear", "No orders in the days after."
        aov = billed / orders
        return ("worked" if aov >= fu["base"] * fu["target"] else "not_yet"), f"Average bill now {rules.rs(aov)}, usually {rules.rs(fu['base'])}."
    if kind == "photos":
        v = rules.latest_photos([o.id], p, end).get(o.id)
        if v is None:
            return "unclear", "No menu figure yet to tell."
        return ("worked" if v >= fu["target"] else "not_yet"), f"Now {v:.0f} of every 100 items have a photo."
    if kind == "offline":
        bad = 0
        for d in (start + timedelta(days=i) for i in range(days)):
            mins = sum(e.downtime_minutes or 0 for e in OfflineEpisode.objects.filter(outlet_id__in=fu["outlets"], platform_id=fu["platform"], log_date=d))
            bad += mins >= rules.O1_MIN_MINUTES
        return ("worked" if not bad else "not_yet"), ("No long offline spells since." if not bad else f"Offline for {rules.O1_MIN_MINUTES}+ minutes on {bad} day{'s' if bad > 1 else ''} since.")
    if kind == "stockout":
        bad = set()
        for s in StockOut.objects.filter(outlet_id=fu["outlet"], platform_id=fu["platform"], log_date__range=(start, end)):
            if rules._norm(s.item_name) == fu["item"] and (s.downtime_minutes or 0) >= rules.O2_MIN_MINUTES:
                bad.add(s.log_date)
        return ("worked" if not bad else "not_yet"), ("Not out of stock for long since." if not bad else f"Out of stock for an hour or more on {len(bad)} day{'s' if len(bad) > 1 else ''} since.")
    return "unclear", ""


def followups(today: date) -> int:
    """Check every piece of advice whose window ended before `today` (its figures have had a day to arrive)."""
    done = 0
    plans.finish(today)
    for a in Advice.objects.filter(result="pending", due__lt=today, consultation__status="sent").select_related("outlet__brand"):
        try:
            a.result, a.result_text = check(a)
        except Exception:  # noqa: BLE001  one bad row must not stop the rest
            log.exception("consult follow-up failed for advice %s", a.id)
            a.result, a.result_text = "unclear", ""
        a.checked_at = djtz.now()
        a.save(update_fields=["result", "result_text", "checked_at"])
        done += 1
    return done


# ---------- the daily run ----------

def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    if not SEND_FROM <= now.time() < SEND_UNTIL:
        return []
    day = now.date() - timedelta(days=1)
    said = []
    if not dry_run:
        clean_audio()
        n = followups(now.date())
        if n:
            said.append(f"checked {n} earlier advice")
    for s in ConsultSetting.objects.filter(is_active=True, client__is_active=True, client__is_demo=False).select_related("client"):
        client = s.client
        done = Consultation.objects.filter(client=client, day=day).first()
        if done and (done.status == "sent" or done.tries >= MAX_TRIES):
            continue
        missing = missing_data(client, day)
        if missing and now.time() < WAIT_UNTIL:
            said.append(f"{client.name}: waiting ({missing})")
            continue
        if dry_run:
            said.append(f"{client.name}: would build and send" + (f" (missing {missing})" if missing else ""))
            continue
        try:
            c = build(client, day, missing)
            if c is None:
                said.append(f"{client.name}: no figures for {day}")
                continue
            err = send(c)
        except Exception as e:  # noqa: BLE001  one client's failure must not stop the rest
            log.exception("consultation failed for client %s", client.id)
            said.append(f"{client.name}: FAILED {e}")
            continue
        said.append(f"{client.name}: {'FAILED ' + err if err else 'sent'}")
    return said
