"""Yesterday's reviews, emailed at 10:00 to each client that switched it on (Client.review_report) at its contact email.

One email per brand per day, from 10:00 India time (`manage.py send_daily_reports` runs every half hour and calls run()).
It shows the rating summary (how many reviews, average, 1-2 vs 4-5 stars, by outlet and app), what customers talked about
(topics, with how many of those reviews were 1-2 stars) and the reviews that need action (1-2 stars, with their text and
whether they have a reply). A brand with no reviews yesterday gets no email. Not sent when the client cannot open Reviews.
Every send is logged in alert_deliveries, so nothing is sent twice; a failed send is retried, up to MAX_TRIES."""

import logging
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from html import escape

from django.core.mail import EmailMultiAlternatives
from django.utils import timezone as djtz

from apps.billing.access import unlocked
from apps.outlets.models import Brand
from apps.reviews.models import Review
from apps.reviews.topics import TOPIC_LABELS, topics_of

from . import opens
from .models import AlertDelivery
from .notify import IST, MAX_TRIES, _cfg

log = logging.getLogger(__name__)
KIND = "review_report"
SEND_FROM, SEND_UNTIL = time(10), time(20)
TOP_TOPICS = 6
MAX_ACTION = 10  # low-rated reviews listed in full (written ones first); the rest are counted
MAX_OUTLETS = 8  # outlets listed: the ones with most 1-2 star reviews, then most reviews
APP = {"zomato": "Zomato", "swiggy": "Swiggy", "google": "Google"}


def _outlet(o) -> str:
    return o.area or o.outlet_name


def build(brand, day: date) -> dict | None:
    """The figures for `day` (India time), or None when the brand had no reviews that day."""
    start = datetime.combine(day, time(0), tzinfo=IST)
    rows = list(Review.objects.filter(outlet__brand=brand, outlet__is_active=True, reviewed_at__gte=start, reviewed_at__lt=start + timedelta(days=1))
                .select_related("outlet").order_by("rating", "-reviewed_at"))
    if not rows:
        return None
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
    return {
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


def _bar(n: int, top: int, color: str) -> str:
    width = max(4, round(220 * n / top)) if top else 4
    return f'<div style="background:{color};height:10px;width:{width}px;border-radius:5px"></div>'


def render(d: dict) -> tuple[str, str, str]:
    """(subject, plain text, HTML). The HTML uses tables and inline styles only, so it looks the same in every mail app."""
    when = f"{d['day'].day} {d['day']:%b %Y}"
    avg = f"{d['avg']:.1f}★" if d["avg"] is not None else "no ratings"
    subject = f"{d['brand']}: yesterday's reviews, {when} ({d['count']} reviews, {avg})"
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
    reviews_link = d.get("link") or f"{site}/#/reviews"  # the tracked address when sending
    text += ["", f"All reviews: {reviews_link}"]

    e = escape
    card = 'style="background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;padding:16px 18px;margin:0 0 14px"'
    tile = lambda big, small, color: (f'<td style="padding:6px 8px;text-align:center"><div style="font-size:26px;font-weight:700;color:{color}">{big}</div>'
                                      f'<div style="font-size:12px;color:#64748b">{small}</div></td>')
    h = [f'<div style="font-family:Arial,Helvetica,sans-serif;background:#f4f6fa;padding:18px;color:#0f172a">',
         f'<div style="max-width:620px;margin:0 auto">',
         f'<div style="font-size:20px;font-weight:700;margin:0 0 2px">{e(d["brand"])}</div>',
         f'<div style="font-size:13px;color:#64748b;margin:0 0 14px">Yesterday\'s reviews · {when}</div>',
         f'<div {card}><table width="100%" cellspacing="0" cellpadding="0"><tr>',
         tile(d["count"], "reviews", "#0f172a"), tile(avg, "average rating", "#d9480f"),
         tile(f'{d["high"]}', f"4-5★ · {pct(d['high'])}", "#16a34a"), tile(f'{d["low"]}', f"1-2★ · {pct(d['low'])}", "#dc2626"),
         '</tr></table></div>']
    top = max([t["count"] for t in d["topics"]] or [0])
    no_text = f" · {d['no_text']} rated with no text" if d["no_text"] else ""
    h.append(f'<div {card}><div style="font-weight:700;margin:0 0 4px">What customers talked about</div>'
             f'<div style="font-size:12px;color:#64748b;margin:0 0 10px">mentions in written reviews{no_text}</div><table cellspacing="0" cellpadding="0">')
    for t in d["topics"]:
        note = f' <span style="color:#dc2626">· {t["low"]} at 1-2★</span>' if t["low"] else ""
        h.append(f'<tr><td style="font-size:13px;padding:4px 12px 4px 0;white-space:nowrap">{e(t["name"])}</td>'
                 f'<td style="padding:4px 8px">{_bar(t["count"], top, "#d9480f")}</td><td style="font-size:13px;padding:4px 0">{t["count"]}{note}</td></tr>')
    if not d["topics"]:
        h.append('<tr><td style="font-size:13px;color:#64748b">No written reviews yesterday.</td></tr>')
    h.append('</table></div>')
    stars = lambda v: f"{v:.1f}★" if v is not None else "–"
    low_note = lambda x: f' <span style="color:#dc2626">· {x["low"]} at 1-2★</span>' if x.get("low") else ""
    rows_html = lambda items: "".join(
        f'<tr><td style="font-size:13px;padding:4px 12px 4px 0">{e(x["name"])}</td><td style="font-size:13px;padding:4px 12px">{x["count"]}</td>'
        f'<td style="font-size:13px;padding:4px 0;white-space:nowrap">{stars(x["avg"])}{low_note(x)}</td></tr>' for x in items)
    head = '<tr><td style="font-size:12px;color:#64748b;padding:0 12px 4px 0">{}</td><td style="font-size:12px;color:#64748b;padding:0 12px 4px">reviews</td><td style="font-size:12px;color:#64748b;padding:0 0 4px">average</td></tr>'
    more_outlets = (f'<div style="font-size:12px;color:#64748b;margin-top:4px">+{d["outlets_more"]} more outlets</div>' if d["outlets_more"] else "")
    h.append(f'<div {card}><table width="100%" cellspacing="0" cellpadding="0"><tr><td valign="top" width="60%">'
             f'<table cellspacing="0" cellpadding="0">{head.format("By outlet")}{rows_html(d["outlets"])}</table>{more_outlets}</td>'
             f'<td valign="top"><table cellspacing="0" cellpadding="0">{head.format("By app")}{rows_html(d["apps"])}</table></td></tr></table></div>')
    h.append(f'<div {card}><div style="font-weight:700;margin:0 0 10px">Needs action · 1-2 star reviews</div>')
    for a in d["action"]:
        status = ('<span style="color:#16a34a">replied</span>' if a["replied"] else '<span style="color:#dc2626;font-weight:700">not replied yet</span>')
        h.append(f'<div style="border-left:3px solid #dc2626;padding:4px 10px;margin:0 0 10px"><div style="font-size:12px;color:#64748b">'
                 f'{a["stars"]}★ · {e(a["author"])} · {e(a["outlet"])} · {e(a["app"])} · {status}</div>'
                 f'<div style="font-size:13px;margin-top:2px;white-space:pre-line">{e(a["text"]) or "<i>Rating only, no text</i>"}</div></div>')
    if d["action_more"]:
        h.append(f'<div style="font-size:12px;color:#64748b">…and {d["action_more"]} more on the Reviews page.</div>')
    if not d["action"]:
        h.append('<div style="font-size:13px;color:#16a34a">No 1-2 star reviews yesterday.</div>')
    h.append('</div>')
    h.append(f'<div style="text-align:center;margin:6px 0 0"><a href="{reviews_link}" style="display:inline-block;background:#2563eb;color:#ffffff;'
             f'text-decoration:none;padding:10px 18px;border-radius:8px;font-size:14px">Open all reviews</a></div></div></div>')
    return subject, "\n".join(text), "".join(h)


def send(brand, day: date, to: list[str]) -> tuple[str | None, str]:
    """Email `day`'s review report. (None when sent or there was nothing to send, else the error; a one-line summary)."""
    d = build(brand, day)
    if d is None:
        return None, "no reviews"
    d["link"] = _cfg("SITE_URL", "https://compass.codeonto.com").rstrip("/") + opens.new_go_link(brand.id, ", ".join(to))
    subject, text, html = render(d)
    msg = EmailMultiAlternatives(subject, text, None, to)
    msg.attach_alternative(html, "text/html")
    msg.send()
    return None, f"{d['count']} reviews, {d['low']} at 1-2★"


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
        to = [x.strip() for x in (brand.client.contact_email or "").replace(";", ",").split(",") if x.strip()]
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
