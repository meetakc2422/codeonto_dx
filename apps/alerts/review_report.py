"""Yesterday's bad news, emailed at 10:00 to each client that switched it on (Client.review_report) at its report emails.

One email per brand per day, from 10:00 India time (`manage.py send_daily_reports` runs every half hour and calls run()).
It tells only what went wrong: the dishes named in low reviews and complaints over the last 7 days, yesterday's 1-2 star
reviews and complaints, and the complaints still open. Praise and overall figures are left out. A brand with no low review and
no complaint yesterday, and nothing still open, gets no email. The email is short; the lists are in the PDF behind its button
(review_pdf.py). Not sent when the client cannot open Reviews.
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

from . import opens
from .models import AlertDelivery
from .review_dishes import VOCAB_DAYS, complaint_dishes, key, review_dishes, vocabulary
from .review_email import html_body
from .review_pdf import build_review_pdf
from .notify import IST, MAX_TRIES, _cfg

log = logging.getLogger(__name__)
KIND = "review_report"
SEND_FROM, SEND_UNTIL = time(10), time(20)
MAX_ACTION = 10  # low-rated reviews and complaints listed in full; the rest are counted
MAX_DISHES = 10  # dishes listed, the most mentioned first
APP = {"zomato": "Zomato", "swiggy": "Swiggy", "google": "Google"}
ISSUE = {"missing_items": "Missing items", "wrong_items": "Wrong items", "quality": "Food quality", "quantity": "Quantity",
         "packaging": "Packaging", "other": "Other", "": "Other"}
DISH_DAYS = 7   # dishes are counted over the report day and the six before it: one day is too few to show a pattern
OPEN_DAYS = 7  # still-open complaints are listed from the report day and the six before it
MAX_OPEN = 15
HANDLED = ("RESOLVED", "FEEDBACK_SUBMITTED")  # Zomato states that no longer wait on the restaurant (it sends no closing time)
QUOTES = 3         # illness reviews quoted
QUOTE_CHARS = 150
LINK_DAYS = 30  # how long the report link in the email works
# Illness or something unsafe in the food. Stricter than the Food safety topic: "sick of waiting" or "hairstyle" do not count.
SAFETY = re.compile(r"(^|[^a-z])(vomit|puk(e|ed|ing)|food.?poison|stomach|diarrh|nause|gagg|sick(?! (of|and tired))|ill(ness)?($|[^a-z])|hospital|infection|allerg|insect|cockroach|worm|fung|mou?ld"
                    r"|(a |found |strand of |long )hair|hair (in|on|strand)|ulti|bimar|beemar|pet (dard|kharab)|keed(a|e)|baal )", re.I)


def _outlet(o) -> str:
    return o.area or o.outlet_name


def _case(c, now: datetime) -> dict:
    """One complaint as the report shows it."""
    return {"id": c.id, "type": ISSUE.get(c.issue_type, c.issue_type), "outlet": _outlet(c.outlet), "app": APP.get(c.platform_id, c.platform_id),
            "order": c.order_id, "items": ", ".join(complaint_dishes(c.items))[:160], "text": c.issue_detail.strip()[:300], "amount": float(c.refund_amount or 0),
            "state": c.platform_status, "open": c.platform_resolved_at is None and c.platform_status.upper() not in HANDLED and c.status != "resolved",
            "raised": c.raised_at.astimezone(IST), "expires": c.expires_at.astimezone(IST) if c.expires_at else None,
            "late": bool(c.expires_at and c.expires_at <= now)}


def _still_open(brand, day: date, now: datetime) -> list[dict]:
    """Complaints of the last OPEN_DAYS days that still wait on the restaurant: those it can still answer first (soonest deadline
    first), then the ones whose time has passed (newest first)."""
    end = datetime.combine(day, time(0), tzinfo=IST) + timedelta(days=1)
    qs = Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=end - timedelta(days=OPEN_DAYS), raised_at__lt=end,
                                  platform_resolved_at__isnull=True).exclude(status="resolved").select_related("outlet")
    cases = [x for x in (_case(c, now) for c in qs) if x["open"]]
    return sorted(cases, key=lambda x: (x["late"], x["expires"].timestamp() if x["expires"] and not x["late"] else -x["raised"].timestamp()))


def _low_reviews(brand, start: datetime, end: datetime) -> list:
    """1-2 star reviews, those with words first, then the lowest and newest."""
    qs = Review.objects.filter(outlet__brand=brand, outlet__is_active=True, rating__lt=3, reviewed_at__gte=start, reviewed_at__lt=end).select_related("outlet")
    return sorted(qs, key=lambda r: (not (r.body or "").strip(), r.rating, -r.reviewed_at.timestamp()))


def _dishes(reviews: list, cases: list, names: list[str]) -> tuple[list[dict], dict]:
    """Every dish named in these low reviews and complaints, the most mentioned first, and how many of each named none."""
    found, unnamed = {}, {"reviews": 0, "complaints": 0}
    def add(dish, kind, outlet):
        row = found.setdefault(key(dish), {"name": dish, "complaints": 0, "reviews": 0, "outlets": {}})
        row[kind] += 1
        row["outlets"][outlet] = row["outlets"].get(outlet, 0) + 1
    for kind, rows, of in (("reviews", reviews, lambda r: review_dishes(r, names)[0]), ("complaints", cases, lambda c: complaint_dishes(c.items))):
        for x in rows:
            dishes = of(x)
            unnamed[kind] += not dishes
            for d in dishes:
                add(d, kind, _outlet(x.outlet))
    out = sorted(found.values(), key=lambda r: (-(r["complaints"] + r["reviews"]), -r["complaints"], r["name"]))
    for row in out:
        row["outlets"] = [o for o, _ in sorted(row["outlets"].items(), key=lambda kv: (-kv[1], kv[0]))]
    return out, unnamed


def build(brand, day: date) -> dict | None:
    """What went wrong up to `day` (India time), or None when that day had no low review and no complaint and nothing is still
    open. Complaints are left out (has_complaints False) for a client whose plan or sidebar does not include them."""
    start = datetime.combine(day, time(0), tzinfo=IST)
    end = start + timedelta(days=1)
    week = end - timedelta(days=DISH_DAYS)
    with_complaints = unlocked(brand.client, "tickets")
    complaints = list(Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=week, raised_at__lt=end)
                      .select_related("outlet").order_by("expires_at", "-raised_at")) if with_complaints else []
    low_week = _low_reviews(brand, week, end)
    low = [r for r in low_week if r.reviewed_at >= start]
    cases = [c for c in complaints if c.raised_at >= start]
    now = djtz.now()
    still_open = _still_open(brand, day, now) if with_complaints else []
    if not low and not cases and not still_open:
        return None
    names = vocabulary(brand, end - timedelta(days=VOCAB_DAYS), end)
    dishes, unnamed = _dishes(low_week, complaints, names)
    unsafe = [r for r in low_week if SAFETY.search(r.body or "")]
    quotes = []
    for r in sorted(unsafe, key=lambda r: -r.reviewed_at.timestamp())[:QUOTES]:
        text = " ".join(r.body.split())
        quotes.append({"text": text[:QUOTE_CHARS] + ("…" if len(text) > QUOTE_CHARS else ""), "stars": int(r.rating), "outlet": _outlet(r.outlet),
                       "app": APP.get(r.platform_id, r.platform_id), "day": r.reviewed_at.astimezone(IST).strftime("%-d %b")})
    action = []
    for r in low[:MAX_ACTION]:
        named, ordered = review_dishes(r, names)
        action.append({"stars": int(r.rating), "outlet": _outlet(r.outlet), "app": APP.get(r.platform_id, r.platform_id), "author": r.author_name or "A customer",
                       "text": (r.body or "").strip()[:400], "replied": r.reply_status == "replied",
                       "dishes": ", ".join(named)[:160], "ordered": "" if named else ", ".join(ordered)[:160]})
    shown = {c.id for c in cases[:MAX_ACTION]}  # those are in the complaints table already, with their state
    unlisted = [x for x in still_open if x["id"] not in shown]
    return {
        "brand": brand.name, "day": day, "has_complaints": with_complaints,
        "low": len(low), "low_unreplied": sum(r.reply_status != "replied" for r in low),
        "complaints": len(cases), "refunds": round(sum(float(c.refund_amount or 0) for c in cases)),
        "dishes": dishes[:MAX_DISHES], "dishes_more": max(0, len(dishes) - MAX_DISHES), "dish_days": DISH_DAYS,
        "unnamed_reviews": unnamed["reviews"], "unnamed_complaints": unnamed["complaints"],
        "safety": quotes, "safety_count": len(unsafe), "safety_outlets": sorted({_outlet(r.outlet) for r in unsafe}),
        "action": action, "action_more": max(0, len(low) - MAX_ACTION),
        "cases": [_case(c, now) for c in cases[:MAX_ACTION]], "cases_more": max(0, len(cases) - MAX_ACTION),
        "open_count": len(still_open), "open_late": sum(x["late"] for x in still_open), "open_above": len(still_open) - len(unlisted),
        "open_list": unlisted[:MAX_OPEN], "open_more": max(0, len(unlisted) - MAX_OPEN),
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
