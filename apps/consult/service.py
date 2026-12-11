"""The daily consultation: build it from the rules, write the owner's message, send it, and check earlier advice.

`manage.py run_consultations` runs every half hour (cron), like the daily sales report. Between SEND_FROM and SEND_UNTIL (India
time) it builds one consultation per switched-on client for yesterday, once yesterday's figures are in for every brand (or at
WAIT_UNTIL with what is there, naming what is missing), and sends it at once. No one approves it: a failed send is retried on
the next runs, up to MAX_TRIES. Staff can see every message on the dashboard's Consultations page.

The message is written by code from the findings, so every number in it is one the rules worked out from the database.
"""

import logging
from collections import defaultdict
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

from . import rules
from .models import Advice, Consultation, ConsultSetting

log = logging.getLogger(__name__)
SEND_FROM, WAIT_UNTIL, SEND_UNTIL = time(8), time(11), time(20)
TOP = 3


# ---------- writing ----------

def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def line(f: rules.Finding, data: rules.Data, more: int = 0) -> str:
    """One finding as one WhatsApp line: where, what happened, what to do."""
    where = f"Kitchen at {(f.outlet.area or f.outlet.outlet_name).strip()}" if f.rule == "O7" else rules.label(f.outlet, data)
    also = f" The same at {more} more outlet{'s' if more > 1 else ''}: see your email." if more else ""
    return f"{where} ({rules.PLATFORM_NAME[f.platform]}): {f.problem} {f.when}: {f.action}{also}"


def headline(data: rules.Data) -> str:
    total = usual = 0.0
    have_usual = True
    for o, p in data.pairs():
        total += data.sales(o, p, data.day) or 0
        u = data.same_weekdays(o, p, rules.SALES_KPI[p])
        if u is None:
            have_usual = False
        usual += u or 0
    out = f"Yesterday ({_day(data.day)}): sales {rules.rs(total)}."
    if have_usual and usual:
        out += f" A usual {data.day:%A}: {rules.rs(usual)}."
    return out


def _as_dict(f: rules.Finding, data: rules.Data, repeat: bool = False) -> dict:
    return {"key": f.key, "rule": f.rule, "outlet_id": f.outlet.id, "outlet": rules.label(f.outlet, data),
            "brand": f.outlet.brand.name, "brands": f.brands, "platform": f.platform, "problem": f.problem, "action": f.action,
            "when": f.when, "level": f.level, "rupees": round(f.rupees) if f.rupees is not None else None, "line": line(f, data),
            "repeat": repeat, "facts": f.facts}


def earlier_advice(client, day: date) -> list[Advice]:
    return list(Advice.objects.filter(consultation__client=client, checked_at__date__gt=day - timedelta(days=7)).exclude(result="pending")
                .select_related("outlet__brand").order_by("-checked_at"))


def email_text(client, header: str, top: list[dict], everything: list[dict], earlier: list[Advice], missing: str) -> str:
    out = [header, ""]
    if missing:
        out += [f"Some figures were not in yet: {missing}.", ""]
    out += ["MOST IMPORTANT TODAY"] + ([f"{i}. {f['line']}" for i, f in enumerate(top, 1)] or ["Nothing needs action today."]) + [""]
    rest = [f for f in everything if f["key"] not in {t["key"] for t in top}]
    if rest:
        out.append("EVERYTHING ELSE WE FOUND")
        by_brand = defaultdict(list)
        for f in rest:
            by_brand[f["brand"]].append(f)
        for brand, fs in sorted(by_brand.items()):
            out.append(brand)
            out += [f"- {f['line']}" + (" (told earlier)" if f["repeat"] else "") for f in fs]
        out.append("")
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
    told = _told_recently(client, day)
    top, everything, more = [], [], defaultdict(int)
    for f in found:
        repeat = _is_repeat(f, told, day)
        d = _as_dict(f, data, repeat)
        everything.append(d)
        if repeat:
            continue
        if any(t.rule == f.rule for t, _ in top):  # one line per kind of problem; the rest of that kind go to the email
            more[f.rule] += 1
        elif len(top) < TOP:
            top.append((f, d))
    for f, d in top:
        d["line"] = line(f, data, more[f.rule])
    header = headline(data)
    lines = [d["line"] for _, d in top]
    text = "\n".join([header, ""] + ([f"{i}. {x}" for i, x in enumerate(lines, 1)] or ["Nothing needs action today. Everything was in line with a usual day."])
                     + (["", f"(Some figures were not in yet: {missing}.)"] if missing else []) + ["", "Full detail in your email. Reply here with any question."])
    c = existing or Consultation(client=client, day=day)
    c.header, c.findings, c.text, c.missing = header, everything, text, missing
    c.whatsapp_params = [header] + (lines + ["-"] * TOP)[:TOP] if lines else [header, "Nothing needs action today.", "-", "-"]
    c.email_text = email_text(client, header, [d for _, d in top], everything, earlier_advice(client, day), missing)
    c.save()
    c.advice.all().delete()
    for f, d in top:
        Advice.objects.create(consultation=c, outlet=f.outlet, platform=f.platform, rule=f.rule, key=f.key, given_on=day, problem=f.problem,
                              action=f.action, rupees=round(f.rupees, 2) if f.rupees is not None else None, followup=f.followup,
                              due=day + timedelta(days=f.followup.get("days", 7)))
    return c


# ---------- sending ----------

def send(c: Consultation) -> str | None:
    """Send by WhatsApp and email. None when at least one went, else the errors."""
    setting = ConsultSetting.objects.filter(client=c.client).first()
    phone, mail = (setting.phone(), setting.mail()) if setting else (c.client.contact_phone.strip(), c.client.contact_email.strip())
    errors, sent = [], False
    if phone:
        err = _whatsapp(phone, _cfg("WHATSAPP_TEMPLATE_CONSULT", "daily_consultation"), c.whatsapp_params)
        AlertDelivery.objects.create(client=c.client, kind="consult", ref=f"consult:{c.id}", channel="whatsapp", address=phone,
                                     status="failed" if err else "sent", summary=c.header, error=err or "")
        errors += [f"WhatsApp: {err}"] if err else []
        sent = sent or not err
    if mail:
        try:
            send_mail(f"SocialSpork consultation · {_day(c.day)}", c.email_text, None, [mail])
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
    sales = data.sales_total(o, p, start, end)
    days = max(1, (end - start).days + 1)
    if kind == "dpo":
        if not orders:
            return "unclear", "No orders in the days after."
        dpo = data.total(o, p, "discount_given", start, end) / orders
        ok = dpo <= fu["base"] * fu["target"] and orders / days >= fu["orders_day"] * 0.95
        return ("worked" if ok else "not_yet"), f"Discount per order now {rules.rs(dpo)} (target {rules.rs(fu['base'])}), {orders / days:.0f} orders a day."
    if kind == "share":
        if not sales:
            return "unclear", "No sales in the days after."
        share = data.total(o, p, "discount_given", start, end) / sales
        return ("worked" if share <= fu["target"] else "not_yet"), f"Discounts now {rules.rs(share * 100)} of every ₹100 of sales."
    if kind == "roi":
        spend = data.total(o, p, "ad_spend", start, end)
        if not spend:
            return ("worked" if fu["direction"] == "up" and fu["base"] < fu["target"] else "unclear"), "No ad spend since."
        roi = data.total(o, p, "ad_sales", start, end) / spend
        return ("worked" if roi >= fu["target"] else "not_yet"), f"Ads now bring {rules.rs(roi * 100)} for every ₹100."
    if kind == "aov":
        if not orders:
            return "unclear", "No orders in the days after."
        aov = sales / orders
        return ("worked" if aov >= fu["base"] * fu["target"] else "not_yet"), f"Average bill now {rules.rs(aov)}, usually {rules.rs(fu['base'])}."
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
