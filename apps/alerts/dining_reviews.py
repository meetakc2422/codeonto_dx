"""Yesterday's dine-in reviews of 3 stars or below, sent each morning by WhatsApp or email to the people who ticked it in Alerts
settings, for the brands or outlets chosen for them there.

Run by send_daily_reports every half hour; the first run from 10:00 India time sends it. Someone whose outlets had no such review
yesterday gets nothing. One message per person per day, logged in alert_deliveries; a failed send is retried, up to MAX_TRIES."""

import logging
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from html import escape

from django.utils import timezone as djtz

from apps.billing.access import unlocked
from apps.reviews.api import is_dine_in
from apps.reviews.models import Review
from apps.stockouts.models import AlertRecipient

from .models import AlertDelivery
from .notify import IST, MAX_TRIES, _cfg, _flat, _whatsapp, in_quiet_hours, recipient_outlets
from .slot_email import send as send_email

log = logging.getLogger(__name__)
KIND = "dining_reviews"
SEND_FROM, SEND_UNTIL = time(10), time(20)
MAX_STARS = 3
WHATSAPP_CHARS = 420  # the approved template's own text takes the rest of WhatsApp's 1,024


def low_reviews(outlet_ids, day: date) -> list[Review]:
    """That day's dine-in reviews of MAX_STARS or below, by outlet, lowest first."""
    start = datetime.combine(day, time(0), tzinfo=IST)
    qs = Review.objects.filter(outlet_id__in=outlet_ids, platform_id="zomato", rating__lte=MAX_STARS, reviewed_at__gte=start,
                               reviewed_at__lt=start + timedelta(days=1)).select_related("outlet__brand")
    return sorted((r for r in qs if is_dine_in(r)), key=lambda r: (_name(r), r.rating, r.reviewed_at))


def _name(r: Review) -> str:
    return f"{r.outlet.brand.name}, {r.outlet.area or r.outlet.outlet_name}"


def _said(r: Review) -> str:
    return " ".join((r.body or "").split()) or "No comment, rating only"


def _title(rows) -> str:
    return f"{len(rows)} dining review{'' if len(rows) == 1 else 's'} of {MAX_STARS} stars or below"


def whatsapp_text(rows: list[Review]) -> str:
    """As many reviews as fit, the lowest rated first, then how many more. Bullets on one line: WhatsApp refuses line breaks
    inside a template's values. The brand is named only when there are several (the message already names a single one)."""
    many = len({r.outlet.brand_id for r in rows}) > 1
    lines, used = [], 0
    ordered = sorted(rows, key=lambda r: (r.rating, _name(r)))
    for i, r in enumerate(ordered):
        where = _name(r) if many else r.outlet.area or r.outlet.outlet_name
        line = f"• {where}: {float(r.rating):g}★ by {_flat(r.author_name or 'a customer', 30)}, \"{_flat(_said(r), 110)}\""
        if lines and used + len(line) + 12 > WHATSAPP_CHARS:
            lines.append(f"• +{len(ordered) - i} more")
            break
        lines.append(line)
        used += len(line) + 1
    return " ".join(lines)


def render(rows: list[Review], who: str, day: date) -> tuple[str, str, str]:
    """(subject, text, html) of the email: every review, under its outlet."""
    site = _cfg("SITE_URL", "https://app.socialspork.com").rstrip("/")
    when = f"{day:%a} {day.day} {day:%b}"
    subject = f"{_title(rows)} · {who} · {when}"
    groups = defaultdict(list)
    for r in rows:
        groups[_name(r)].append(r)
    text, html = [f"{_title(rows)}, {when}", ""], []
    for name, found in groups.items():
        text.append(name)
        html.append(f'<tr><td style="padding:18px 22px 0;font-size:15px;font-weight:700">{escape(name)} <span style="font-weight:400;color:#6b7280">({len(found)})</span></td></tr>')
        for r in found:
            stars, by = f"{float(r.rating):g}★", r.author_name or "A customer"
            state = "Replied" if r.reply_status == "replied" else "No reply yet"
            text.append(f"  {stars} {by}: {_said(r)} ({state})")
            html.append('<tr><td style="padding:10px 22px 0"><div style="border-left:3px solid #b91c1c;padding:2px 0 2px 12px">'
                        f'<div style="font-size:13px;color:#6b7280"><b style="color:#b91c1c">{stars}</b> {escape(by)} · {state}</div>'
                        f'<div style="font-size:14px;line-height:1.5;margin-top:3px">{escape(_said(r))}</div></div></td></tr>')
        text.append("")
    text.append(f"{site}/#/reviews")
    page = ('<div style="background-color:#f3f4f6;padding:20px 12px;font-family:-apple-system,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;color:#111827">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;margin:0 auto;background-color:#ffffff;border-radius:14px">'
            f'<tr><td style="padding:22px 22px 0"><div style="font-size:13px;color:#6b7280"><img src="{escape(site)}/assets/logo-mark.png" width="22" alt="" style="vertical-align:-6px;margin-right:6px">'
            f'<b style="color:#111827">SocialSpork</b> · {escape(when)}</div><div style="font-size:22px;font-weight:700;margin-top:14px;line-height:1.3">{escape(_title(rows))}</div>'
            f'<div style="font-size:14px;color:#6b7280;margin-top:4px">{escape(who)}</div></td></tr>{"".join(html)}'
            f'<tr><td style="padding:22px"><a href="{escape(site)}/#/reviews" style="display:block;background-color:#111827;color:#ffffff;text-align:center;text-decoration:none;font-size:15px;font-weight:600;padding:13px;border-radius:10px">Open reviews</a></td></tr>'
            "</table></div>")
    return subject, "\n".join(text), page


def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    if not SEND_FROM <= now.time() < SEND_UNTIL:
        return []
    day = now.date() - timedelta(days=1)
    ref, said = f"dining_reviews:{day}", []
    people = AlertRecipient.objects.filter(is_active=True, dining_review_report=True, client__is_active=True, client__is_demo=False).select_related("client")
    for r in people:
        done = AlertDelivery.objects.filter(recipient=r, kind=KIND, ref=ref)
        if in_quiet_hours(r, now) or done.filter(status="sent").exists() or done.filter(status="failed").count() >= MAX_TRIES or not unlocked(r.client, "reviews"):
            continue
        rows = low_reviews(recipient_outlets(r), day)
        if not rows:
            continue
        brands = {x.outlet.brand.name for x in rows}
        who = brands.pop() if len(brands) == 1 else r.client.name
        if dry_run:
            said.append(f"{who}: would send {_title(rows)} to {r.address}")
            continue
        try:
            subject, text, html = render(rows, who, day)
            if r.channel == "whatsapp":
                error = _whatsapp(r.address, _cfg("WHATSAPP_TEMPLATE_GENERIC", "restaurant_offline_alert"),
                                  [_title(rows), _flat(who, 60), f"{day.day} {day:%b}", "Zomato / District dining", whatsapp_text(rows)])
            else:
                error = send_email(r.address, subject, text, html)
        except Exception as e:  # noqa: BLE001  one person's failure must not stop the rest
            log.exception("dining review report failed for recipient %s", r.id)
            subject, error = "Daily dining reviews", str(e) or e.__class__.__name__
        AlertDelivery.objects.create(recipient=r, client=r.client, kind=KIND, ref=ref, channel=r.channel, address=r.address,
                                     status="failed" if error else "sent", summary=subject, error=error or "")
        said.append(f"{who}: {'FAILED ' + error if error else subject} · {r.address}")
    return said
