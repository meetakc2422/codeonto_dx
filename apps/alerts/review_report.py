"""Yesterday's bad news, emailed at 10:00 to each client that switched it on (Client.review_report) at its report emails.

One email per brand per day, from 10:00 India time (`manage.py send_daily_reports` runs every half hour and calls run()).
It tells only what went wrong, as pictures with hardly any text: yesterday's 1-2 star reviews and complaints, the 7-day
trend, and which dishes and outlets had which problem. Praise, overall figures and the reviews' own words are left out. A brand with no low review and
no complaint yesterday, and nothing still open, gets no email. The email is short; the one-page infographic is the PDF behind its
button (review_pdf.py). Not sent when the client cannot open Reviews.
Every send is logged in alert_deliveries, so nothing is sent twice; a failed send is retried, up to MAX_TRIES."""

import logging
import re
from datetime import date, datetime, time, timedelta

from django.core.mail import EmailMultiAlternatives
from django.utils import timezone as djtz

from apps.billing.access import unlocked
from apps.complaints.models import Complaint
from apps.metrics.report import keep_shared_pdf
from apps.outlets.models import Brand
from apps.reviews.models import Review
from apps.reviews.topics import topics_of

from . import opens
from .models import AlertDelivery
from .review_dishes import VOCAB_DAYS, complaint_dishes, key, review_dishes, vocabulary
from .review_email import html_body
from .review_pdf import build_review_pdf
from .notify import IST, MAX_TRIES, _cfg

log = logging.getLogger(__name__)
KIND = "review_report"
SEND_FROM, SEND_UNTIL = time(10), time(20)
MAX_DISHES = 8   # dishes and outlets drawn, the worst first
MAX_OUTLETS = 8
# The columns of the two grids, and which complaint types and review topics fall under each
PROBLEMS = (("missing", "Missing / wrong", {"missing_items", "wrong_items", "items"}),
            ("taste", "Taste / quality", {"quality", "taste", "freshness", "cooking"}),
            ("cold", "Cold", {"cold"}),
            ("quantity", "Quantity", {"quantity"}),
            ("packaging", "Packaging", {"packaging"}),
            ("safety", "Unsafe", set()))
APP = {"zomato": "Zomato", "swiggy": "Swiggy", "google": "Google"}
ISSUE = {"missing_items": "Missing items", "wrong_items": "Wrong items", "quality": "Food quality", "quantity": "Quantity",
         "packaging": "Packaging", "other": "Other", "": "Other"}
DISH_DAYS = 7   # dishes are counted over the report day and the six before it: one day is too few to show a pattern
OPEN_DAYS = 7  # still-open complaints are listed from the report day and the six before it
HANDLED = ("RESOLVED", "FEEDBACK_SUBMITTED")  # Zomato states that no longer wait on the restaurant (it sends no closing time)
QUOTES = 3         # illness reviews quoted
QUOTE_CHARS = 110
LINK_DAYS = 30  # how long the report link in the email works
# Illness or something unsafe in the food. Stricter than the Food safety topic: "sick of waiting" or "hairstyle" do not count.
SAFETY = re.compile(r"(^|[^a-z])(vomit|puk(e|ed|ing)|food.?poison|stomach|diarrh|nause|gagg|sick(?! (of|and tired))|ill(ness)?($|[^a-z])|hospital|infection|allerg|insect|cockroach|worm|fung|mou?ld"
                    r"|(a |found |strand of |long )hair|hair (in|on|strand)|ulti|bimar|beemar|pet (dard|kharab)|keed(a|e)|baal )", re.I)


def _outlet(o) -> str:
    return o.area or o.outlet_name


def _case(c, now: datetime) -> dict:
    """What the report needs to know of one complaint that may still be waiting."""
    return {"open": c.platform_resolved_at is None and c.platform_status.upper() not in HANDLED and c.status != "resolved",
            "late": bool(c.expires_at and c.expires_at <= now)}


def _still_open(brand, day: date, now: datetime) -> list[dict]:
    """Complaints of the last OPEN_DAYS days that still wait on the restaurant."""
    end = datetime.combine(day, time(0), tzinfo=IST) + timedelta(days=1)
    qs = Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=end - timedelta(days=OPEN_DAYS), raised_at__lt=end,
                                  platform_resolved_at__isnull=True).exclude(status="resolved")
    return [x for x in (_case(c, now) for c in qs) if x["open"]]


def _low_reviews(brand, start: datetime, end: datetime) -> list:
    """1-2 star reviews, those with words first, then the lowest and newest."""
    qs = Review.objects.filter(outlet__brand=brand, outlet__is_active=True, rating__lt=3, reviewed_at__gte=start, reviewed_at__lt=end).select_related("outlet")
    return sorted(qs, key=lambda r: (not (r.body or "").strip(), r.rating, -r.reviewed_at.timestamp()))


def _problems(found: set, text: str) -> list[str]:
    """The grid columns one review or complaint belongs in."""
    out = [k for k, _, of in PROBLEMS if found & of]
    if SAFETY.search(text):
        out.append("safety")
    return out


def _grids(reviews: list, cases: list, names: list[str]) -> tuple[list[dict], list[dict], dict]:
    """(dishes, outlets, how many low reviews and complaints named no dish). Each row counts its complaints and low reviews and,
    of those, how many had each problem; the worst row first."""
    dishes, outlets, unnamed = {}, {}, {"reviews": 0, "complaints": 0}

    def add(rows, k, name, kind, problems):
        row = rows.setdefault(k, {"name": name, "complaints": 0, "reviews": 0, "problems": dict.fromkeys((p[0] for p in PROBLEMS), 0)})
        row[kind] += 1
        for p in problems:
            row["problems"][p] += 1

    def of_review(r):
        return review_dishes(r, names)[0], _problems(set(topics_of(r.body)), r.body or "")

    def of_case(c):
        found = {c.issue_type} | (set(topics_of(f"{c.issue_detail} {c.items}")) & {"cold"})
        return complaint_dishes(c.items), _problems(found, f"{c.issue_detail} {c.items}")

    for kind, rows, of in (("reviews", reviews, of_review), ("complaints", cases, of_case)):
        for x in rows:
            named, problems = of(x)
            unnamed[kind] += not named
            for d in named:
                add(dishes, key(d), d, kind, problems)
            add(outlets, key(_outlet(x.outlet)), _outlet(x.outlet), kind, problems)
    worst = lambda rows: sorted(rows.values(), key=lambda r: (-(r["complaints"] + r["reviews"]), -r["complaints"], r["name"]))
    return worst(dishes), worst(outlets), unnamed


def build(brand, day: date) -> dict | None:
    """What went wrong up to `day` (India time), or None when that day had no low review and no complaint and nothing is still
    open. Complaints are left out (has_complaints False) for a client whose plan or sidebar does not include them."""
    start = datetime.combine(day, time(0), tzinfo=IST)
    end = start + timedelta(days=1)
    week = end - timedelta(days=DISH_DAYS)
    with_complaints = unlocked(brand.client, "tickets")
    complaints = list(Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=week, raised_at__lt=end)
                      .select_related("outlet")) if with_complaints else []
    low_week = _low_reviews(brand, week, end)
    low = [r for r in low_week if r.reviewed_at >= start]
    cases = [c for c in complaints if c.raised_at >= start]
    still_open = _still_open(brand, day, djtz.now()) if with_complaints else []
    if not low and not cases and not still_open:
        return None
    dishes, outlets, unnamed = _grids(low_week, complaints, vocabulary(brand, end - timedelta(days=VOCAB_DAYS), end))
    on = lambda at, d: at.astimezone(IST).date() == d
    trend = [{"day": d, "low": sum(on(r.reviewed_at, d) for r in low_week), "complaints": sum(on(c.raised_at, d) for c in complaints)}
             for d in (day - timedelta(days=i) for i in reversed(range(DISH_DAYS)))]
    apps = [{"name": name, "low": sum(r.platform_id == p for r in low_week), "complaints": sum(c.platform_id == p for c in complaints)}
            for p, name in APP.items()]
    unsafe = sorted((r for r in low_week if SAFETY.search(r.body or "")), key=lambda r: -r.reviewed_at.timestamp())
    quote = None
    if unsafe:
        r = unsafe[0]
        text = " ".join(r.body.split())
        quote = {"text": text[:QUOTE_CHARS] + ("…" if len(text) > QUOTE_CHARS else ""), "outlet": _outlet(r.outlet), "day": r.reviewed_at.astimezone(IST).strftime("%-d %b")}
    return {
        "brand": brand.name, "day": day, "has_complaints": with_complaints,
        "low": len(low), "low_unreplied": sum(r.reply_status != "replied" for r in low),
        "complaints": len(cases), "refunds": round(sum(float(c.refund_amount or 0) for c in cases)),
        "open_count": len(still_open), "open_late": sum(x["late"] for x in still_open),
        "trend": trend, "apps": [a for a in apps if a["low"] or a["complaints"]],
        "problems": [(k, label) for k, label, _ in PROBLEMS],
        "dishes": dishes[:MAX_DISHES], "dishes_more": max(0, len(dishes) - MAX_DISHES),
        "outlets": outlets[:MAX_OUTLETS], "outlets_more": max(0, len(outlets) - MAX_OUTLETS),
        "unnamed_reviews": unnamed["reviews"], "unnamed_complaints": unnamed["complaints"],
        "safety": quote, "safety_count": len(unsafe),
    }


def _counted(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _headline(d: dict) -> str:
    parts = ([_counted(d["low"], "low review")] if d["low"] else []) + ([_counted(d["complaints"], "complaint")] if d["complaints"] else [])
    return " and ".join(parts) or f"{_counted(d['open_count'], 'complaint')} still open"


def render(d: dict) -> tuple[str, str, str]:
    """(subject, plain text, HTML). The HTML uses tables and inline styles only, so it looks the same in every mail app."""
    when = f"{d['day'].day} {d['day']:%b %Y}"
    subject = f"{d['brand']}: {_headline(d)}, {when}"
    link = d.get("link") or f"{_cfg('SITE_URL', 'https://compass.codeonto.com').rstrip('/')}/#/reviews"  # their own tracked link when sending
    text = [f"{d['brand']}: what went wrong on {when}", "", _headline(d)]
    if d["dishes"]:
        text.append("Dishes, last 7 days: " + ", ".join(f"{x['name']} ({x['complaints'] + x['reviews']})" for x in d["dishes"][:5]))
    text += ["", f"View the full report: {link}"]
    return subject, "\n".join(text), html_body(d, when, link)


def _send_one(brand, day: date, d: dict, pdf: bytes, address: str) -> str | None:
    """One person's copy: its own link to the full report, so the Report opens page shows who read it. None when sent, else the error."""
    try:
        name = f"{brand.name} - Low reviews and complaints - {day:%d %b %Y}.pdf".replace("/", "-")
        path = keep_shared_pdf(pdf, name, days=LINK_DAYS)["path"]
        opens.note_link(path, brand.id, opens.ReportLink.REVIEWS, sent_to=address)
        link = _cfg("SITE_URL", "https://compass.codeonto.com").rstrip("/") + path
        subject, text, html = render({**d, "link": link})
        msg = EmailMultiAlternatives(subject, text, None, [address])
        msg.attach_alternative(html, "text/html")
        msg.send()
    except Exception as e:  # noqa: BLE001  one address failing must not stop the rest
        log.exception("review report failed for brand %s", brand.id)
        return str(e) or e.__class__.__name__
    return None


def _summary(d: dict) -> str:
    return f"{d['low']} at 1-2★" + (f", {d['complaints']} complaints, {d['open_count']} open" if d["has_complaints"] else "")


def send(brand, day: date, to: list[str]) -> tuple[str | None, str]:
    """Email `day`'s review report to each address. (None when all went or there was nothing to send, else the first error; a
    one-line summary)."""
    d = build(brand, day)
    if d is None:
        return None, "nothing negative"
    pdf = build_review_pdf(d)
    errors = [e for e in (_send_one(brand, day, d, pdf, address) for address in to) if e]
    return (errors[0] if errors else None), _summary(d)


def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    if not SEND_FROM <= now.time() < SEND_UNTIL:
        return []
    day = now.date() - timedelta(days=1)
    said = []
    brands = Brand.objects.filter(is_active=True, client__is_active=True, client__is_demo=False, client__review_report=True).select_related("client")
    for brand in brands:
        ref = f"reviews:{brand.id}:{day}"
        done = AlertDelivery.objects.filter(kind=KIND, ref=ref)
        if done.filter(status="empty").exists() or not unlocked(brand.client, "reviews"):
            continue
        addresses = brand.client.report_emails or brand.client.contact_email or ""
        to = list(dict.fromkeys(x.strip() for x in addresses.replace(";", ",").split(",") if x.strip()))
        if not to:
            said.append(f"{brand.name}: review report switched on but the client has no contact email")
            continue
        had = {x.strip() for row in done.filter(status="sent") for x in row.address.split(",")}
        due = [a for a in to if a not in had and done.filter(status="failed", address=a).count() < MAX_TRIES]
        if not due:
            continue
        try:
            d = build(brand, day)
            pdf = build_review_pdf(d) if d and not dry_run else b""
        except Exception as e:  # noqa: BLE001  one brand's failure must not stop the rest
            log.exception("review report failed for brand %s", brand.id)
            said.append(f"{brand.name}: FAILED {e}")
            continue
        if d is None:
            if not dry_run:
                AlertDelivery.objects.create(client=brand.client, kind=KIND, ref=ref, channel="email", address=", ".join(due)[:255], status="empty", summary="nothing negative")
            said.append(f"{brand.name}: nothing negative, nothing to send")
            continue
        if dry_run:
            said.append(f"{brand.name}: would email {', '.join(due)}")
            continue
        for address in due:
            error = _send_one(brand, day, d, pdf, address)
            AlertDelivery.objects.create(client=brand.client, kind=KIND, ref=ref, channel="email", address=address,
                                         status="failed" if error else "sent", summary=_summary(d), error=error or "")
            said.append(f"{brand.name}: {'FAILED ' + error if error else _summary(d)} · {address}")
    return said
