"""Yesterday's bad news, emailed at 10:00 to each client that switched it on (Client.review_report) at its report emails.

One email per brand per day, from 10:00 India time (`manage.py send_daily_reports` runs every half hour and calls run()).
It says three things and no more: how many 1-2 star reviews and complaints yesterday, the three dishes and the three outlets
with the most of them over the last 7 days (with the usual problem), and unsafe food when someone reported it. A brand with no
low review and no complaint yesterday gets no email. The email and the page behind its button (review_pdf.py) say the same.
Not sent when the client cannot open Reviews.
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
TOP = 3          # dishes and outlets shown, the worst first
# The kinds of problem, as the report words them, and which complaint types and review topics fall under each
PROBLEMS = (("missing", "missing or wrong", {"missing_items", "wrong_items", "items"}),
            ("taste", "taste or quality", {"quality", "taste", "freshness", "cooking"}),
            ("cold", "served cold", {"cold"}),
            ("quantity", "small portion", {"quantity"}),
            ("packaging", "packaging", {"packaging"}),
            ("safety", "unsafe to eat", set()))
APP = {"zomato": "Zomato", "swiggy": "Swiggy", "google": "Google"}
ISSUE = {"missing_items": "Missing items", "wrong_items": "Wrong items", "quality": "Food quality", "quantity": "Quantity",
         "packaging": "Packaging", "other": "Other", "": "Other"}
DISH_DAYS = 7   # dishes and outlets are counted over the report day and the six before it: one day is too few to show a pattern
LINK_DAYS = 30  # how long the report link in the email works
# Illness or something unsafe in the food. Stricter than the Food safety topic: "sick of waiting" or "hairstyle" do not count.
SAFETY = re.compile(r"(^|[^a-z])(vomit|puk(e|ed|ing)|food.?poison|stomach|diarrh|nause|gagg|sick(?! (of|and tired))|ill(ness)?($|[^a-z])|hospital|infection|allerg|insect|cockroach|worm|fung|mou?ld"
                    r"|(a |found |strand of |long )hair|hair (in|on|strand)|ulti|bimar|beemar|pet (dard|kharab)|keed(a|e)|baal )", re.I)


def _outlet(o) -> str:
    return o.area or o.outlet_name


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


def _usual(row: dict) -> dict:
    """One dish or outlet as the report shows it. "mostly" only when at least half of its reviews and complaints say so."""
    total = row["complaints"] + row["reviews"]
    worst, n = max(row["problems"].items(), key=lambda kv: kv[1])
    label = next(label for k, label, _ in PROBLEMS if k == worst)
    return {"name": row["name"], "count": total, "problem": "" if not n else f"mostly {label}" if n * 2 >= total else f"{label}: {n}"}


def build(brand, day: date) -> dict | None:
    """What went wrong up to `day` (India time), or None when that day had no low review and no complaint. Complaints are
    left out (has_complaints False) for a client whose plan or sidebar does not include them."""
    start = datetime.combine(day, time(0), tzinfo=IST)
    end = start + timedelta(days=1)
    week = end - timedelta(days=DISH_DAYS)
    with_complaints = unlocked(brand.client, "tickets")
    complaints = list(Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=week, raised_at__lt=end)
                      .select_related("outlet")) if with_complaints else []
    low_week = _low_reviews(brand, week, end)
    low = sum(r.reviewed_at >= start for r in low_week)
    cases = [c for c in complaints if c.raised_at >= start]
    if not low and not cases:
        return None
    dishes, outlets, _ = _grids(low_week, complaints, vocabulary(brand, end - timedelta(days=VOCAB_DAYS), end))
    unsafe = [r for r in low_week if SAFETY.search(r.body or "")]
    latest = max(unsafe, key=lambda r: r.reviewed_at, default=None)
    return {
        "brand": brand.name, "day": day, "has_complaints": with_complaints, "low": low, "complaints": len(cases),
        "refunds": round(sum(float(c.refund_amount or 0) for c in cases)),
        "dishes": [_usual(x) for x in dishes[:TOP]], "outlets": [_usual(x) for x in outlets[:TOP]],
        "unsafe": len(unsafe), "unsafe_at": _outlet(latest.outlet) if latest else "",
    }


def _counted(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _headline(d: dict) -> str:
    parts = ([_counted(d["low"], "bad review")] if d["low"] else []) + ([_counted(d["complaints"], "complaint")] if d["complaints"] else [])
    return " and ".join(parts)


def render(d: dict) -> tuple[str, str, str]:
    """(subject, plain text, HTML). The HTML uses tables and inline styles only, so it looks the same in every mail app."""
    when = f"{d['day'].day} {d['day']:%b %Y}"
    subject = f"{d['brand']}: {_headline(d)}, {when}"
    link = d.get("link") or f"{_cfg('SITE_URL', 'https://compass.codeonto.com').rstrip('/')}/#/reviews"  # their own tracked link when sending
    text = [f"{d['brand']}: {when}", "", _headline(d)]
    for title, rows in (("Fix this food (7 days)", d["dishes"]), ("Check these outlets (7 days)", d["outlets"])):
        if rows:
            text += ["", title] + [f"- {x['name']}: {x['count']}{', ' + x['problem'] if x['problem'] else ''}" for x in rows]
    text += ["", f"Open the report: {link}"]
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
    return f"{d['low']} at 1-2★" + (f", {d['complaints']} complaints" if d["has_complaints"] else "")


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
