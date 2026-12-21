"""Yesterday's bad news, emailed at 10:00 to each client that switched it on (Client.review_report) at its report emails.

One email per brand per day, from 10:00 India time (`manage.py send_daily_reports` runs every half hour and calls run()).
It is an action list: a one-line verdict on yesterday, the three figures against a usual day, up to three things to fix
(outlet, fault, how often, a customer's words, the order and our reply), what got better, and the worst outlets over 7 days. "Usual" is
left out until there is enough history to say it. A brand with no low review and no complaint yesterday gets no email. The
page behind the email's button (review_pdf.py) is the same, with small charts.
Not sent when the client cannot open Reviews.
Every send is logged in alert_deliveries, so nothing is sent twice; a failed send is retried, up to MAX_TRIES."""

import logging
import re
from collections import Counter
from datetime import date, datetime, time, timedelta

from django.core.mail import EmailMultiAlternatives
from django.db.models import Min
from django.utils import timezone as djtz

from apps.billing.access import unlocked
from apps.complaints.models import Complaint
from apps.metrics.report import keep_shared_pdf
from apps.outlets.models import Brand
from apps.reviews.models import Review, ReviewReply
from apps.reviews.topics import topics_of

from . import opens
from .models import AlertDelivery
from .review_dishes import VOCAB_DAYS, key, complaint_dishes, review_dishes, vocabulary, zomato_orders, order_of
from .review_email import html_body
from .review_pdf import build_review_pdf
from .notify import IST, MAX_TRIES, _cfg

log = logging.getLogger(__name__)
KIND = "review_report"
SEND_FROM, SEND_UNTIL = time(10), time(20)
QUOTE_CHARS = 140
MAX_ACTIONS = 3
MAX_OUTLETS = 5
MAX_DISHES = 6
MAX_WRITTEN = 3  # of yesterday's bad reviews, shown in the customers' own words
USUAL_WEEKS = 3  # "usually" for an outlet's fault is the average of this many weeks before the last one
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
FAULT = {"safety": "Food reported unsafe", "missing": "Items missing or wrong", "cold": "Food arriving cold",
         "packaging": "Packaging failing", "quantity": "Portions too small", "taste": "Taste or quality problems"}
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
    """The kinds of problem one review or complaint is about."""
    out = [k for k, _, of in PROBLEMS if found & of]
    if SAFETY.search(text):
        out.append("safety")
    return out


def _items(brand, start: datetime, end: datetime, with_complaints: bool, names: list[str]) -> list[dict]:
    """Every low review and complaint between two times, in one shape: day, outlet, faults, dishes, refund, the customer's words."""
    out = []
    reviews = _low_reviews(brand, start, end)
    orders = zomato_orders(reviews)
    for r in reviews:
        body = " ".join((r.body or "").split())
        out.append({"kind": "review", "id": r.id, "app": APP.get(r.platform_id, r.platform_id), "order": order_of(r, orders), "at": r.reviewed_at, "day": r.reviewed_at.astimezone(IST).date(), "outlet": _outlet(r.outlet), "text": body,
                    "stars": int(r.rating), "dishes": review_dishes(r, names, orders)[0], "faults": _problems(set(topics_of(body)), body), "refund": 0.0})
    if with_complaints:
        for c in Complaint.objects.filter(outlet__brand=brand, outlet__is_active=True, raised_at__gte=start, raised_at__lt=end).select_related("outlet"):
            said = f"{c.issue_detail} {c.items}"
            out.append({"kind": "complaint", "app": APP.get(c.platform_id, c.platform_id), "order": (c.order_id, ", ".join(map(_shown, complaint_dishes(c.items)))), "at": c.raised_at, "day": c.raised_at.astimezone(IST).date(), "outlet": _outlet(c.outlet), "text": "",
                        "dishes": complaint_dishes(c.items), "faults": _problems({c.issue_type} | (set(topics_of(said)) & {"cold"}), said),
                        "refund": float(c.refund_amount or 0)})
    return out


def _history(brand, day: date, with_complaints: bool) -> int:
    """How many days up to `day` we hold this brand's reviews (and complaints): nothing is called usual without them."""
    firsts = [Review.objects.filter(outlet__brand=brand).aggregate(x=Min("reviewed_at"))["x"]]
    if with_complaints:
        firsts.append(Complaint.objects.filter(outlet__brand=brand).aggregate(x=Min("raised_at"))["x"])
    firsts = [x.astimezone(IST).date() for x in firsts if x]  # the later of the two starts
    return (day - max(firsts)).days + 1 if firsts else 0


def _shown(dish: str) -> str:
    """"Fried Chicken 2 Pcs" -> "Fried Chicken (2 pc)", so the number is not read as a count."""
    return re.sub(r"\s*\(?(\d+)\s*pcs?\)?$", r" (\1 pc)", dish, flags=re.I)


def _order_line(x: dict) -> str:
    """"Order 123 · 6 Dec · Ordered: 1 × Dish" for a review; for a complaint, the items it was about."""
    number, items = x["order"]
    if not number and not items:
        return ""
    head = f"{x['app']} order {number} · " if number else f"{x['app']} · "
    what = "Ordered" if x["kind"] == "review" else "Complaint about"
    return f"{head}{x['day'].day} {x['day']:%b}" + (f" · {what}: {items[:160]}" if items else "")


def _answer(x: dict | None) -> dict | None:
    """The reply posted to a review: {"by": "We replied" or "Replied" (written on the app itself), "text"}; None when there is none."""
    if not x or x["kind"] != "review":
        return None
    r = ReviewReply.objects.filter(review_id=x["id"], status="published").order_by("-published_at", "-id").first()
    if not r:
        return None
    app = x["app"]
    return {"by": f"{'Replied' if r.source == 'platform' else 'We replied'} on {app}", "text": _cut(" ".join(r.body.split()))}


def _split(rows: list[dict]) -> str:
    """"7 bad reviews, 4 complaints" """
    reviews = sum(x["kind"] == "review" for x in rows)
    return ", ".join(([_counted(reviews, "bad review")] if reviews else []) + ([_counted(len(rows) - reviews, "complaint")] if len(rows) > reviews else []))


def _written(yesterday: list[dict], used: set) -> list[dict]:
    """Yesterday's bad reviews that have words, unsafe food first then the newest, without those already quoted above."""
    said = sorted((x for x in yesterday if x["kind"] == "review" and len(x["text"]) >= 15 and _cut(x["text"]) not in used),
                  key=lambda x: ("safety" not in x["faults"], -x["at"].timestamp()))
    return [{"text": _cut(x["text"]), "reply": _answer(x), "order": _order_line(x), "dishes": ", ".join(map(_shown, x["dishes"])), "stars": x["stars"], "outlet": x["outlet"], "app": x["app"]} for x in said[:MAX_WRITTEN]]


def _cut(text: str) -> str:
    return text[:QUOTE_CHARS] + ("…" if len(text) > QUOTE_CHARS else "")


def _actions(week: list[dict], before: list[dict], known: bool) -> list[dict]:
    """The outlet faults to fix first: the latest unsafe food, then the ones furthest above their usual week, then the most frequent."""
    groups, usual = {}, Counter((x["outlet"], f) for x in before for f in x["faults"])
    for x in week:
        for f in x["faults"]:
            groups.setdefault((x["outlet"], f), []).append(x)
    def weight(kv):
        (outlet, fault), rows = kv
        return (fault != "safety", -(len(rows) - (usual[(outlet, fault)] / USUAL_WEEKS if known else 0)), -len(rows), -max(x["at"] for x in rows).timestamp(), outlet, fault)
    out, outlets = [], set()
    for (outlet, fault), rows in sorted(groups.items(), key=weight):
        if fault == "safety" and any(x["title"].endswith(FAULT["safety"].lower()) or x["title"] == FAULT["safety"] for x in out):
            continue  # one is enough: the red line above already counts them all
        if outlet in outlets or (len(rows) < 2 and fault != "safety"):
            continue
        title = FAULT[fault]
        fact = f"This week: {_split(rows)}" + (f" · usually {round(usual[(outlet, fault)] / USUAL_WEEKS)}" if known else "")
        dish, n = (Counter(d for x in rows for d in x["dishes"]).most_common(1) or [("", 0)])[0]
        if n < 2 and fault != "safety":
            dish = ""  # one mention among many says nothing
        # the quote has to be about the dish named above it; without one, any words about this fault
        said = sorted((x for x in rows if len(x["text"]) >= 15 and (not dish or dish in x["dishes"])),
                      key=lambda x: (len(x["faults"]), -x["at"].timestamp()))  # words about this fault alone read best
        out.append({"outlet": outlet, "title": title, "fact": fact,
                    "dish": f"{_shown(dish)}: in {n} of {_counted(len(rows), 'report')}" if dish else "",
                    "quote": _cut(said[0]["text"]) if said else "",
                    "quote_dish": ", ".join(map(_shown, said[0]["dishes"])) if said and not dish else ""})
        # the quoted review's order; with no quote, the latest order behind this fault
        shown = said[:1] or sorted((x for x in rows if not dish or dish in x["dishes"]), key=lambda x: -x["at"].timestamp())[:1]
        out[-1]["order"] = _order_line(shown[0]) if shown else ""
        out[-1]["reply"] = _answer(said[0] if said else None)
        outlets.add(outlet)
        if len(out) == MAX_ACTIONS:
            break
    return out


def _dishes(week: list[dict]) -> list[dict]:
    """The dishes named in the week's low reviews and complaints, the most first: how many of each, the usual fault and where."""
    found = {}
    for x in week:
        for d in x["dishes"]:
            found.setdefault(key(d), (d, []))[1].append(x)
    out = []
    for name, rows in sorted(found.values(), key=lambda v: (-len(v[1]), v[0]))[:MAX_DISHES]:
        faults = Counter(f for x in rows for f in x["faults"]).most_common(1)
        outlet, n = Counter(x["outlet"] for x in rows).most_common(1)[0]
        said = ([f"{FAULT[faults[0][0]].lower()}: {faults[0][1]}"] if faults else []) + ([f"most at {outlet}: {n}"] if n >= 2 else [])
        out.append({"name": _shown(name), "reviews": sum(x["kind"] == "review" for x in rows), "complaints": sum(x["kind"] == "complaint" for x in rows), "note": " · ".join(said)})
    return out


def _better(week: list[dict], before: list[dict]) -> str:
    """The outlet fault that fell the most: at most half of a usual week of four or more."""
    now = Counter((x["outlet"], f) for x in week for f in x["faults"])
    usual = {k: n / USUAL_WEEKS for k, n in Counter((x["outlet"], f) for x in before for f in x["faults"]).items()}
    fell = [(u - now[k], k, u) for k, u in usual.items() if u >= 4 and now[k] <= u / 2]
    if not fell:
        return ""
    _, (outlet, fault), u = max(fell)
    return f"{FAULT[fault]} at {outlet} fell from {round(u)} a week to {now[(outlet, fault)]}."


def build(brand, day: date) -> dict | None:
    """The report for `day` (India time), or None when that day had no low review and no complaint. Complaints are left out
    (has_complaints False) for a client whose plan or sidebar does not include them."""
    end = datetime.combine(day, time(0), tzinfo=IST) + timedelta(days=1)
    with_complaints = unlocked(brand.client, "tickets")
    names = vocabulary(brand, end - timedelta(days=VOCAB_DAYS), end)
    items = _items(brand, end - timedelta(days=7 * (USUAL_WEEKS + 1)), end, with_complaints, names)
    yesterday = [x for x in items if x["day"] == day]
    if not yesterday:
        return None
    history = _history(brand, day, with_complaints)
    back = lambda x: (day - x["day"]).days
    week = [x for x in items if back(x) < 7]
    before = [x for x in items if back(x) >= 7]
    last7 = [day - timedelta(days=i) for i in range(6, -1, -1)]

    def figure(label, of, money=False):
        value = of(yesterday)
        usual = round(of([x for x in items if 1 <= back(x) <= 7]) / 7) if history >= 8 else None
        show = (lambda v: f"₹{round(v):,}") if money else (lambda v: str(round(v)))
        return {"label": label, "value": show(value), "usual": None if usual is None else show(usual),
                "change": 0 if usual is None else (round(value) > usual) - (round(value) < usual), "series": [of([x for x in week if x["day"] == d]) for d in last7]}

    count = lambda kind: lambda xs: sum(x["kind"] == kind for x in xs)
    figures = [figure("Bad reviews", count("review"))]
    if with_complaints:
        figures += [figure("Complaints", count("complaint")), figure("Refunded", lambda xs: sum(x["refund"] for x in xs), money=True)]

    actions = _actions(week, before, history >= 7 * (USUAL_WEEKS + 1))
    mood = "Yesterday"
    if history >= 8:
        usual = sum(1 <= back(x) <= 7 for x in items) / 7
        mood = "A worse day than usual" if len(yesterday) > max(usual * 1.2, usual + 1) else "A better day than usual" if len(yesterday) < min(usual * 0.8, usual - 1) else "A normal day"
    todo = f"{len(actions)} thing{'' if len(actions) == 1 else 's'} to fix" if actions else "nothing repeating to fix"
    faults = Counter(f for x in week for f in x["faults"])
    common = faults.most_common(1)
    summary = f"Most common problem this week: {FAULT[common[0][0]].lower()}." if common else ""

    outlets = {}
    for x in week:
        outlets.setdefault(x["outlet"], []).append(x)
    table = [{"name": name, "days": [sum(x["day"] == d for x in rows) for d in last7], "count": len(rows), "reviews": sum(x["kind"] == "review" for x in rows), "complaints": sum(x["kind"] == "complaint" for x in rows),
              "change": len(rows) - sum(x["outlet"] == name and 7 <= back(x) < 14 for x in items) if history >= 14 else None}
             for name, rows in sorted(outlets.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:MAX_OUTLETS]]

    unsafe = [x for x in week if "safety" in x["faults"]]
    return {
        "brand": brand.name, "day": day, "has_complaints": with_complaints,
        "low": count("review")(yesterday), "complaints": count("complaint")(yesterday), "refunds": round(sum(x["refund"] for x in yesterday)),
        "headline": f"{mood}, with {todo}." if mood != "Yesterday" else f"Yesterday: {todo}.", "summary": summary,
        "figures": figures, "actions": actions, "better": _better(week, before) if history >= 7 * (USUAL_WEEKS + 1) else "",
        "outlets": table, "dishes": _dishes(week), "wrote": _written(yesterday, {a["quote"] for a in actions}), "unsafe": len(unsafe), "unsafe_at": max(unsafe, key=lambda x: x["at"])["outlet"] if unsafe else "",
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
    text = [f"{d['brand']}: {when}", "", d["headline"], _headline(d)]
    if d["actions"]:
        text += ["", "Needs action today"] + [f"{i}. {a['outlet']}: {a['title']} ({a['fact']})" for i, a in enumerate(d["actions"], 1)]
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
