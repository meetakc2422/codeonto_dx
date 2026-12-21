"""Yesterday's reviews, emailed at 10:00 to each client that switched it on (Client.review_report) at its contact email.

One email per brand per day, from 10:00 India time (`manage.py send_daily_reports` runs every half hour and calls run()).
It shows the rating summary (how many reviews, average, 1-2 vs 4-5 stars, by outlet and app), what customers talked about
(topics, with how many of those reviews were 1-2 stars) and the reviews that need action (1-2 stars, with their text and
whether they have a reply). A brand with no reviews and no complaints yesterday gets no email. The
same figures, with complaints, outlet scorecard and a 7-day trend, are attached as an infographic PDF (review_pdf.py). Not sent when the client cannot open Reviews.
Every send is logged in alert_deliveries, so nothing is sent twice; a failed send is retried, up to MAX_TRIES."""

import logging
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from django.core.mail import EmailMultiAlternatives
from django.utils import timezone as djtz

from apps.billing.access import unlocked
from apps.complaints.models import Complaint
from apps.outlets.models import Brand
from apps.reviews.models import ReplyService, Review, ReviewReply
from apps.reviews.topics import TOPIC_LABELS, topics_of

from . import opens
from .models import AlertDelivery
from .review_email import html_body
from .review_pdf import build_review_pdf
from .notify import IST, MAX_TRIES, _cfg

log = logging.getLogger(__name__)
KIND = "review_report"
SEND_FROM, SEND_UNTIL = time(10), time(20)
TOP_TOPICS = 6
MAX_ACTION = 10  # low-rated reviews listed in full (written ones first); the rest are counted
MAX_OUTLETS = 8  # outlets listed: the ones with most 1-2 star reviews, then most reviews
APP = {"zomato": "Zomato", "swiggy": "Swiggy", "google": "Google"}
ISSUE = {"missing_items": "Missing items", "wrong_items": "Wrong items", "quality": "Food quality", "quantity": "Quantity",
         "packaging": "Packaging", "other": "Other", "": "Other"}
TREND_DAYS = 7
MAX_EXAMPLES = 3  # reviews shown with the reply we sent


def _outlet(o) -> str:
    return o.area or o.outlet_name


def _trend(brand, day: date, with_complaints: bool) -> list[dict]:
    """One row per day for the last TREND_DAYS days plus the one before them, oldest first: {day, reviews, low, avg, complaints}."""
    first = day - timedelta(days=TREND_DAYS)
    start, end = datetime.combine(first, time(0), tzinfo=IST), datetime.combine(day, time(0), tzinfo=IST) + timedelta(days=1)
    ratings, complaints = defaultdict(list), Counter()
    for at, rating in Review.objects.filter(outlet__brand=brand, outlet__is_active=True, reviewed_at__gte=start, reviewed_at__lt=end).values_list("reviewed_at", "rating"):
        ratings[at.astimezone(IST).date()].append(None if rating is None else float(rating))
    if with_complaints:
        for at in Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=start, raised_at__lt=end).values_list("raised_at", flat=True):
            complaints[at.astimezone(IST).date()] += 1
    out = []
    for i in range(TREND_DAYS + 1):
        d = first + timedelta(days=i)
        rated = [v for v in ratings[d] if v is not None]
        out.append({"day": d, "reviews": len(ratings[d]), "low": sum(v < 3 for v in rated),
                    "avg": round(sum(rated) / len(rated), 2) if rated else None, "complaints": complaints[d]})
    return out


def _replies(brand, day: date) -> dict | None:
    """What the reply service did for `day`: replies posted that day (they can answer older reviews) and that day's reviews
    still waiting. None when no outlet of the brand is switched on in Reply service, so only paying clients see it."""
    on = set(ReplyService.objects.filter(is_active=True).values_list("platform", "res_id"))
    ids = {p: [o.id for o in brand.outlets.filter(is_active=True) if (p, str(getattr(o, f"{p}_id") or "")) in on] for p in ("zomato", "swiggy")}
    if not any(ids.values()):
        return None
    start = datetime.combine(day, time(0), tzinfo=IST)
    end = start + timedelta(days=1)
    sent, waiting = [], 0
    for platform, outlets in ids.items():
        sent += ReviewReply.objects.filter(review__outlet_id__in=outlets, review__platform_id=platform, status="published",
                                           source__in=("manual", "template", "ai"), published_at__gte=start, published_at__lt=end).select_related("review", "review__outlet")
        open_now = Review.objects.filter(outlet_id__in=outlets, platform_id=platform, reply_status__in=("pending", "drafted"),
                                         reviewed_at__gte=start, reviewed_at__lt=end)
        if platform == "swiggy":
            open_now = open_now.filter(rating__gte=4)  # Swiggy lets a restaurant answer good ratings only
        waiting += open_now.count()
    stars = lambda r: None if r.review.rating is None else float(r.review.rating)
    thanks = [r for r in sent if r.review.platform_id == "swiggy" and r.source == "template"]  # Swiggy's ready-made thank-you
    hours = sorted((r.published_at - r.review.reviewed_at).total_seconds() / 3600 for r in sent)
    written = sorted((r for r in sent if r not in thanks), key=lambda r: (stars(r) if stars(r) is not None else 9, not r.review.body.strip(), -r.published_at.timestamp()))
    return {"sent": len(sent), "good": sum((stars(r) or 0) >= 4 for r in sent), "low": sum(stars(r) is not None and stars(r) < 3 for r in sent),
            "thanks": len(thanks), "open": waiting, "hours": max(0.0, hours[len(hours) // 2]) if hours else None,
            "examples": [{"stars": int(stars(r)) if stars(r) is not None else None, "outlet": _outlet(r.review.outlet),
                          "app": APP.get(r.review.platform_id, r.review.platform_id), "review": r.review.body.strip()[:220],
                          "reply": r.body.strip()[:320]} for r in written[:MAX_EXAMPLES]]}


def reply_speed(hours: float) -> str:
    return "within an hour" if hours < 1 else f"about {round(hours)} hour{'s' if round(hours) != 1 else ''}" if hours < 48 else f"about {round(hours / 24)} days"


def build(brand, day: date) -> dict | None:
    """The figures for `day` (India time), or None when the brand had no reviews, complaints or replies of ours that day. Complaints are
    left out (has_complaints False) for a client whose plan or sidebar does not include them."""
    start = datetime.combine(day, time(0), tzinfo=IST)
    rows = list(Review.objects.filter(outlet__brand=brand, outlet__is_active=True, reviewed_at__gte=start, reviewed_at__lt=start + timedelta(days=1))
                .select_related("outlet").order_by("rating", "-reviewed_at"))
    with_complaints = unlocked(brand.client, "tickets")
    cases = list(Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=start, raised_at__lt=start + timedelta(days=1))
                 .select_related("outlet").order_by("expires_at", "-raised_at")) if with_complaints else []
    replies = _replies(brand, day)
    if not rows and not cases and not (replies and replies["sent"]):
        return None
    if replies:
        replies["speed"] = reply_speed(replies["hours"]) if replies["hours"] is not None else ""
    rated = [float(r.rating) for r in rows if r.rating is not None]
    band = lambda r: "" if r.rating is None else "low" if r.rating < 3 else "mid" if r.rating < 4 else "high"
    bands = Counter(band(r) for r in rows)
    by_app, by_outlet = defaultdict(list), defaultdict(list)
    for r in rows:
        by_app[r.platform_id].append(r)
        by_outlet[_outlet(r.outlet)].append(r)
    avg = lambda rs: (lambda v: round(sum(v) / len(v), 2) if v else None)([float(x.rating) for x in rs if x.rating is not None])
    topics, topic_low, no_text = Counter(), Counter(), 0
    for r in rows:
        if not (r.body or "").strip():
            no_text += 1
            continue
        for t in topics_of(r.body) or ["other"]:
            topics[t] += 1
            topic_low[t] += band(r) == "low"
    low = sorted((r for r in rows if band(r) == "low"), key=lambda r: (not (r.body or "").strip(), r.rating, -r.reviewed_at.timestamp()))
    outlets = sorted(by_outlet.items(), key=lambda kv: (-sum(band(x) == "low" for x in kv[1]), -len(kv[1])))
    case_outlets = Counter(_outlet(c.outlet) for c in cases)
    scorecard = []  # every outlet with a review or a complaint that day, the worst first
    for n in set(by_outlet) | set(case_outlets):
        rs = by_outlet.get(n, [])
        scorecard.append({"name": n, "reviews": len(rs), "avg": avg(rs), "low": sum(band(x) == "low" for x in rs), "complaints": case_outlets[n]})
    scorecard.sort(key=lambda o: (-(o["low"] + o["complaints"]), o["avg"] if o["avg"] is not None else 9, -o["reviews"], o["name"]))
    stars = Counter(min(5, max(1, int(float(r.rating) + 0.5))) for r in rows if r.rating is not None)
    trend = _trend(brand, day, with_complaints)
    money = lambda cs: round(sum(float(c.refund_amount or 0) for c in cs))
    return {
        "replies": replies,
        "low_unreplied": sum(r.reply_status != "replied" for r in low), "has_complaints": with_complaints, "complaints": len(cases), "refunds": money(cases), "trend": trend, "scorecard": scorecard,
        "stars": {n: stars[n] for n in (5, 4, 3, 2, 1)},
        "complaint_types": [{"name": ISSUE.get(t, t.replace("_", " ").title()), "count": n} for t, n in Counter(c.issue_type for c in cases).most_common()],
        "cases": [{"type": ISSUE.get(c.issue_type, c.issue_type), "outlet": _outlet(c.outlet), "app": APP.get(c.platform_id, c.platform_id),
                   "order": c.order_id, "items": c.items[:160], "text": c.issue_detail.strip()[:300], "amount": float(c.refund_amount or 0),
                   "state": c.platform_status, "open": c.platform_resolved_at is None,
                   "expires": c.expires_at.astimezone(IST) if c.expires_at else None} for c in cases[:MAX_ACTION]],
        "cases_more": max(0, len(cases) - MAX_ACTION),
        "brand": brand.name, "day": day, "count": len(rows), "avg": round(sum(rated) / len(rated), 2) if rated else None,
        "low": bands["low"], "mid": bands["mid"], "high": bands["high"], "no_text": no_text,
        "apps": [{"name": APP.get(p, p.title()), "count": len(rs), "avg": avg(rs)} for p, rs in sorted(by_app.items(), key=lambda kv: -len(kv[1]))],
        "outlets": [{"name": n, "count": len(rs), "avg": avg(rs), "low": sum(band(x) == "low" for x in rs)} for n, rs in outlets[:MAX_OUTLETS]],
        "outlets_more": max(0, len(outlets) - MAX_OUTLETS),
        "topics": [{"name": TOPIC_LABELS.get(t, "No specific topic" if t == "other" else t), "count": n, "low": topic_low[t]}
                   for t, n in topics.most_common(TOP_TOPICS)],
        "action": [{"stars": int(r.rating) if r.rating is not None else None, "outlet": _outlet(r.outlet), "app": APP.get(r.platform_id, r.platform_id),
                    "author": r.author_name or "A customer", "text": (r.body or "").strip()[:400], "replied": r.reply_status == "replied"}
                   for r in low[:MAX_ACTION]],
        "action_more": max(0, len(low) - MAX_ACTION),
    }


def render(d: dict) -> tuple[str, str, str]:
    """(subject, plain text, HTML). The HTML uses tables and inline styles only, so it looks the same in every mail app."""
    when = f"{d['day'].day} {d['day']:%b %Y}"
    avg = f"{d['avg']:.1f}★" if d["avg"] is not None else "no ratings"
    cases = f", {d['complaints']} complaint{'' if d['complaints'] == 1 else 's'}" if d.get("has_complaints") else ""
    subject = f"{d['brand']}: yesterday's reviews{' and complaints' if d.get('has_complaints') else ''}, {when} ({d['count']} reviews, {avg}{cases})"
    pct = lambda n: f"{round(100 * n / d['count'])}%" if d["count"] else "0%"
    text = [f"{d['brand']}: reviews on {when}", "", f"{d['count']} reviews, average {avg}",
            f"4-5 stars: {d['high']} ({pct(d['high'])}) · 3 stars: {d['mid']} · 1-2 stars: {d['low']} ({pct(d['low'])})", "",
            "By app: " + ", ".join(f"{a['name']} {a['count']}" + (f" ({a['avg']:.1f}★)" if a["avg"] is not None else "") for a in d["apps"]),
            "By outlet: " + ", ".join(f"{o['name']} {o['count']}" + (f" ({o['avg']:.1f}★)" if o["avg"] is not None else "") for o in d["outlets"])
            + (f", +{d['outlets_more']} more" if d["outlets_more"] else ""), "",
            "Most talked about: " + (", ".join(f"{t['name']} {t['count']}" + (f" ({t['low']} at 1-2★)" if t["low"] else "") for t in d["topics"]) or "nothing specific"), ""]
    if d["action"]:
        text.append("Needs action (1-2 stars):")
        for a in d["action"]:
            text.append(f"- {a['stars']}★ {a['author']} · {a['outlet']} · {a['app']}{' · replied' if a['replied'] else ' · NOT REPLIED'}: {a['text'] or '(no text)'}")
        if d["action_more"]:
            text.append(f"...and {d['action_more']} more on the Reviews page.")
    else:
        text.append("No 1-2 star reviews yesterday.")
    site = _cfg("SITE_URL", "https://compass.codeonto.com").rstrip("/")
    if d.get("has_complaints"):
        text.append(f"Complaints: {d['complaints']}" + (": " + ", ".join(f"{t['name']} {t['count']}" for t in d["complaint_types"]) if d["complaint_types"] else ""))
    if d.get("replies"):
        ours = d["replies"]
        text.append(f"Replies we sent for you: {ours['sent']}" + (f", typically {ours['speed']} after the review" if ours["sent"] else "")
                    + (f". {ours['open']} of yesterday's reviews still waiting" if ours["open"] else ""))
    text.append("The full picture is in the attached PDF.")
    reviews_link = d.get("link") or f"{site}/#/reviews"  # the tracked address when sending
    text += ["", f"All reviews: {reviews_link}"]

    return subject, "\n".join(text), html_body(d, when, reviews_link, MAX_OUTLETS)


def send(brand, day: date, to: list[str]) -> tuple[str | None, str]:
    """Email `day`'s review report. (None when sent or there was nothing to send, else the error; a one-line summary)."""
    d = build(brand, day)
    if d is None:
        return None, "no reviews"
    d["link"] = _cfg("SITE_URL", "https://compass.codeonto.com").rstrip("/") + opens.new_go_link(brand.id, ", ".join(to))
    subject, text, html = render(d)
    msg = EmailMultiAlternatives(subject, text, None, to)
    msg.attach_alternative(html, "text/html")
    msg.attach(f"{brand.name} - Reviews and complaints - {day:%d %b %Y}.pdf".replace("/", "-"), build_review_pdf(d), "application/pdf")
    msg.send()
    return None, (f"{d['count']} reviews, {d['low']} at 1-2★" + (f", {d['complaints']} complaints" if d["has_complaints"] else "")
                  + (f", {d['replies']['sent']} replies" if d["replies"] else ""))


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
        if done.filter(status__in=("sent", "empty")).exists() or done.filter(status="failed").count() >= MAX_TRIES:
            continue
        if not unlocked(brand.client, "reviews"):
            continue
        addresses = brand.client.report_emails or brand.client.contact_email or ""
        to = [x.strip() for x in addresses.replace(";", ",").split(",") if x.strip()]
        if not to:
            said.append(f"{brand.name}: review report switched on but the client has no contact email")
            continue
        if dry_run:
            d = build(brand, day)
            said.append(f"{brand.name}: would email {', '.join(to)}" if d else f"{brand.name}: no reviews yesterday, nothing to send")
            continue
        try:
            error, summary = send(brand, day, to)
        except Exception as e:  # noqa: BLE001  one brand's failure must not stop the rest
            log.exception("review report failed for brand %s", brand.id)
            error, summary = str(e) or e.__class__.__name__, ""
        status = "failed" if error else "empty" if summary == "no reviews" else "sent"
        AlertDelivery.objects.create(client=brand.client, kind=KIND, ref=ref, channel="email", address=", ".join(to),
                                     status=status, summary=summary, error=error or "")
        said.append(f"{brand.name}: {'FAILED ' + error if error else summary + (' · emailed ' + ', '.join(to) if status == 'sent' else '')}")
    return said
