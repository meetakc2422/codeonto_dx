"""Yesterday's reviews, emailed at 10:00 to each client that switched it on (Client.review_report) at its contact email.

One email per brand per day, from 10:00 India time (`manage.py send_daily_reports` runs every half hour and calls run()).
It shows the rating summary (how many reviews, average, 1-2 vs 4-5 stars, by outlet and app), what customers talked about
(topics, with how many of those reviews were 1-2 stars) and the reviews that need action (1-2 stars, with their text and
whether they have a reply). A brand with no reviews and no complaints yesterday gets no email. The
same figures, with complaints, outlet scorecard and a 7-day trend, are attached as an infographic PDF (review_pdf.py). Not sent when the client cannot open Reviews.
Every send is logged in alert_deliveries, so nothing is sent twice; a failed send is retried, up to MAX_TRIES."""

import logging
import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from django.core.mail import EmailMultiAlternatives
from django.utils import timezone as djtz

from apps.billing.access import unlocked
from apps.complaints.models import Complaint
from apps.metrics.report import keep_shared_pdf
from apps.outlets.models import Brand
from apps.reviews.models import ReplyService, Review, ReviewReply
from apps.reviews.topics import topics_of as keyword_topics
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
MAX_SCORE = 12   # outlets in the scorecard once there are more than SCORE_ALL: only those needing a look, the worst first
SCORE_ALL = 10   # up to this many outlets, the scorecard lists them all
MAX_OUTLETS = 8  # outlets listed: the ones with most 1-2 star reviews, then most reviews
APP = {"zomato": "Zomato", "swiggy": "Swiggy", "google": "Google"}
ISSUE = {"missing_items": "Missing items", "wrong_items": "Wrong items", "quality": "Food quality", "quantity": "Quantity",
         "packaging": "Packaging", "other": "Other", "": "Other"}
TREND_DAYS = 7
OPEN_DAYS = 7  # still-open complaints are listed from the report day and the six before it
MAX_OPEN = 15
HANDLED = ("RESOLVED", "FEEDBACK_SUBMITTED")  # Zomato states that no longer wait on the restaurant (it sends no closing time)
MAX_EXAMPLES = 3  # reviews shown with the reply we sent
LINK_DAYS = 30  # how long the report link in the email works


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


# Topics that make sense as praise (a 5-star review saying "cold" is about ice cream, not a fault)
PRAISE = ("taste", "freshness", "quality", "cooking", "quantity", "price", "packaging", "service")
WEEK_DAYS = 7
QUOTES = 3         # reviews quoted per side
QUOTE_CHARS = 150
SMALL_WEEK = 15    # a week with fewer reviews than this is shown as the customers' own words; busier weeks as topic counts
# Illness or something unsafe in the food. Stricter than the Food safety topic: "sick of waiting" or "hairstyle" do not count.
SAFETY = re.compile(r"(^|[^a-z])(vomit|puk(e|ed|ing)|food.?poison|stomach|diarrh|nause|gagg|sick(?! (of|and tired))|ill(ness)?($|[^a-z])|hospital|infection|allerg|insect|cockroach|worm|fung|mou?ld"
                    r"|(a |found |strand of |long )hair|hair (in|on|strand)|ulti|bimar|beemar|pet (dard|kharab)|keed(a|e)|baal )", re.I)


def week_voice(brand, day: date, with_complaints: bool) -> dict:
    """What customers said over the 7 days to `day`: topics in 4-5 star reviews (praised), topics in 1-2 star reviews (complained
    about), and the complaints raised by type. A review is about a topic when its words say so (reviews.topics); how it felt is
    its rating."""
    end = datetime.combine(day, time(0), tzinfo=IST) + timedelta(days=1)
    start = end - timedelta(days=WEEK_DAYS)
    praised, criticised, reviews = Counter(), Counter(), 0
    where_bad, where_good = defaultdict(Counter), defaultdict(Counter)  # topic -> outlet -> mentions: names the worst outlet for each topic
    quotes = {"safety": [], "praised": [], "complained": []}
    rows = Review.objects.filter(outlet__brand=brand, outlet__is_active=True, reviewed_at__gte=start, reviewed_at__lt=end).select_related("outlet").order_by("-reviewed_at")
    for r in rows:
        rating, body = r.rating, r.body
        reviews += 1
        text = " ".join((body or "").split())
        if text and rating is not None:
            q = {"text": text[:QUOTE_CHARS] + ("…" if len(text) > QUOTE_CHARS else ""), "stars": int(rating), "outlet": _outlet(r.outlet), "app": APP.get(r.platform_id, r.platform_id),
                 "day": r.reviewed_at.astimezone(IST).strftime("%-d %b")}
            if rating <= 2 and SAFETY.search(text):
                quotes["safety"].append(q)
            elif rating <= 2:
                quotes["complained"].append(q)
            elif rating >= 4 and len(text) >= 12:
                quotes["praised"].append(q)
        if rating is None or 3 <= rating < 4:
            continue
        for t in keyword_topics(body or ""):
            if rating >= 4 and t in PRAISE:
                praised[t] += 1
                where_good[t][_outlet(r.outlet)] += 1
            elif rating < 3:
                criticised[t] += 1
                where_bad[t][_outlet(r.outlet)] += 1
    types, where_type = Counter(), defaultdict(Counter)
    if with_complaints:
        for c in Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=start, raised_at__lt=end).select_related("outlet"):
            types[c.issue_type] += 1
            where_type[c.issue_type][_outlet(c.outlet)] += 1

    def top_of(where):
        """The outlet with most mentions, only worth naming when there is more than one outlet to choose from."""
        if len(where) < 2:
            return None
        name, n = where.most_common(1)[0]
        return {"outlet": name, "count": n}

    named = lambda c, w: [{"name": TOPIC_LABELS[t], "count": n, "top": top_of(w[t])} for t, n in c.most_common(TOP_TOPICS)]
    safety_outlets = sorted({q["outlet"] for q in quotes["safety"]})
    return {"days": WEEK_DAYS, "reviews": reviews, "praised": named(praised, where_good), "criticised": named(criticised, where_bad),
            "safety_count": len(quotes["safety"]), "safety_outlets": safety_outlets,
            "quotes": {"safety": quotes["safety"][:QUOTES], "praised": sorted(quotes["praised"], key=lambda q: -q["stars"])[:QUOTES], "complained": quotes["complained"][:QUOTES],
                       "praised_more": max(0, len(quotes["praised"]) - QUOTES), "complained_more": max(0, len(quotes["complained"]) - QUOTES)},
            "small": reviews < SMALL_WEEK,
            "complaints": sum(types.values()), "complaint_types": [{"name": ISSUE.get(t, t.replace("_", " ").title()), "count": n, "top": top_of(where_type[t])} for t, n in types.most_common()]}


def status(o: dict) -> str:
    """Act today: two or more 1-2 star reviews or complaints. Watch: one, or an average under 4. Good: the rest."""
    bad = o["low"] + o["complaints"]
    return "Act today" if bad >= 2 else "Watch" if bad or (o["avg"] is not None and o["avg"] < 4) else "Good"


def _case(c, now: datetime) -> dict:
    """One complaint as the report shows it."""
    return {"id": c.id, "type": ISSUE.get(c.issue_type, c.issue_type), "outlet": _outlet(c.outlet), "app": APP.get(c.platform_id, c.platform_id),
            "order": c.order_id, "items": c.items[:160], "text": c.issue_detail.strip()[:300], "amount": float(c.refund_amount or 0),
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
    case_apps = Counter(c.platform_id for c in cases)
    case_by_app = Counter((_outlet(c.outlet), c.platform_id) for c in cases)
    scorecard, good = [], []  # every outlet with a review or a complaint that day, the worst first
    for n in set(by_outlet) | set(case_outlets):
        rs = by_outlet.get(n, [])
        row = {"name": n, "reviews": len(rs), "avg": avg(rs), "low": sum(band(x) == "low" for x in rs), "complaints": case_outlets[n]}
        row["status"] = status(row)
        row["apps"] = " · ".join(f"{APP.get(p, p.title())} {sum(x.platform_id == p for x in rs)}" + (f" + {case_by_app[(n, p)]} complaint{'s' if case_by_app[(n, p)] > 1 else ''}" if case_by_app[(n, p)] else "")
                                 for p in sorted({x.platform_id for x in rs} | {p for (o, p) in case_by_app if o == n}))
        scorecard.append(row)
    scorecard.sort(key=lambda o: (-(o["low"] + o["complaints"]), o["avg"] if o["avg"] is not None else 9, -o["reviews"], o["name"]))
    score_good, score_more = None, 0
    if len(scorecard) > SCORE_ALL:  # a big client: list the outlets that need a look, and sum up the good ones in one line
        attention = [o for o in scorecard if o["status"] != "Good"]
        good = [o for o in scorecard if o["status"] == "Good"]
        score_more = max(0, len(attention) - MAX_SCORE)
        scorecard = attention[:MAX_SCORE]
        if good:
            reviewed = [x for o in good for x in by_outlet.get(o["name"], [])]
            score_good = {"outlets": len(good), "reviews": len(reviewed), "avg": avg(reviewed)}
    stars = Counter(min(5, max(1, int(float(r.rating) + 0.5))) for r in rows if r.rating is not None)
    trend = _trend(brand, day, with_complaints)
    money = lambda cs: round(sum(float(c.refund_amount or 0) for c in cs))
    now = djtz.now()
    still_open = _still_open(brand, day, now) if with_complaints else []
    shown = {c.id for c in cases[:MAX_ACTION]}  # those are in the complaints table already, with their state
    unlisted = [x for x in still_open if x["id"] not in shown]
    return {
        "replies": replies,
        "low_unreplied": sum(r.reply_status != "replied" for r in low), "has_complaints": with_complaints, "complaints": len(cases), "refunds": money(cases), "trend": trend, "scorecard": scorecard, "scorecard_good": score_good, "scorecard_more": score_more,
        "stars": {n: stars[n] for n in (5, 4, 3, 2, 1)},
        "complaint_types": [{"name": ISSUE.get(t, t.replace("_", " ").title()), "count": n} for t, n in Counter(c.issue_type for c in cases).most_common()],
        "cases": [_case(c, now) for c in cases[:MAX_ACTION]],
        "open_count": len(still_open), "open_late": sum(x["late"] for x in still_open), "open_above": len(still_open) - len(unlisted),
        "open_list": unlisted[:MAX_OPEN], "open_more": max(0, len(unlisted) - MAX_OPEN),
        "cases_more": max(0, len(cases) - MAX_ACTION),
        "brand": brand.name, "day": day, "count": len(rows), "avg": round(sum(rated) / len(rated), 2) if rated else None,
        "low": bands["low"], "mid": bands["mid"], "high": bands["high"], "no_text": no_text,
        "apps": [{"name": APP.get(p, p.title()), "count": len(by_app.get(p, [])), "avg": avg(by_app.get(p, [])), "low": sum(band(x) == "low" for x in by_app.get(p, [])),
                  "complaints": case_apps[p]} for p in sorted(set(by_app) | set(case_apps), key=lambda p: (-len(by_app.get(p, [])), p))],
        "outlets": [{"name": n, "count": len(rs), "avg": avg(rs), "low": sum(band(x) == "low" for x in rs)} for n, rs in outlets[:MAX_OUTLETS]],
        "outlets_more": max(0, len(outlets) - MAX_OUTLETS),
        "week": week_voice(brand, day, with_complaints),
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
    link = d.get("link") or f"{_cfg('SITE_URL', 'https://compass.codeonto.com').rstrip('/')}/#/reviews"  # their own tracked link when sending
    text = [f"{d['brand']}: {'reviews and complaints' if d['has_complaints'] else 'reviews'} on {when}", "",
            f"{d['count']} reviews, average {avg}, {d['low']} at 1-2 stars" + (f", {d['complaints']} complaints" if d["has_complaints"] else "")]
    if d.get("replies") and d["replies"]["sent"]:
        text.append(f"We sent {d['replies']['sent']} replies for you.")
    text += ["", f"View the full report: {link}"]
    return subject, "\n".join(text), html_body(d, when, link)


def _send_one(brand, day: date, d: dict, pdf: bytes, address: str) -> str | None:
    """One person's copy: its own link to the full report, so the Report opens page shows who read it. None when sent, else the error."""
    try:
        name = f"{brand.name} - Reviews and complaints - {day:%d %b %Y}.pdf".replace("/", "-")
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
    return (f"{d['count']} reviews, {d['low']} at 1-2★" + (f", {d['complaints']} complaints" if d["has_complaints"] else "")
            + (f", {d['replies']['sent']} replies" if d["replies"] else ""))


def send(brand, day: date, to: list[str]) -> tuple[str | None, str]:
    """Email `day`'s review report to each address. (None when all went or there was nothing to send, else the first error; a
    one-line summary)."""
    d = build(brand, day)
    if d is None:
        return None, "no reviews"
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
                AlertDelivery.objects.create(client=brand.client, kind=KIND, ref=ref, channel="email", address=", ".join(due)[:255], status="empty", summary="no reviews")
            said.append(f"{brand.name}: no reviews yesterday, nothing to send")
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
