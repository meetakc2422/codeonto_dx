"""Yesterday's dine-in reviews of 3 stars or below, sent each morning by WhatsApp or email to the people who ticked it in Alerts
settings, for the brands or outlets chosen for them there.

Run by send_daily_reports every half hour; the first run from 8:00 India time sends it. Someone whose outlets had no such review
yesterday gets nothing. One message per person per day, logged in alert_deliveries; a failed send is retried, up to MAX_TRIES."""

import io
import logging
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from html import escape

from django.core.mail import EmailMultiAlternatives
from django.utils import timezone as djtz
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font

from apps.billing.access import unlocked
from apps.outlets.models import BrandOutlet
from apps.reviews.api import is_dine_in
from apps.reviews.models import Review
from apps.stockouts.models import AlertRecipient

from .models import AlertDelivery
from .notify import IST, MAX_TRIES, _cfg, _flat, _whatsapp, in_quiet_hours, recipient_outlets

log = logging.getLogger(__name__)
KIND = "dining_reviews"
SEND_FROM, SEND_UNTIL = time(8), time(20)
MAX_STARS = 3
GREETING = "Greetings from SocialSpork"
WHATSAPP_CHARS = 420  # the approved template's own text takes the rest of WhatsApp's 1,024


def low_reviews(outlet_ids, day: date) -> list[Review]:
    """That day's dine-in reviews of MAX_STARS or below, by outlet, lowest first."""
    start = datetime.combine(day, time(0), tzinfo=IST)
    qs = Review.objects.filter(outlet_id__in=outlet_ids, platform_id="zomato", rating__lte=MAX_STARS, reviewed_at__gte=start,
                               reviewed_at__lt=start + timedelta(days=1)).select_related("outlet__brand").prefetch_related("replies")
    return sorted((r for r in qs if is_dine_in(r)), key=lambda r: (_name(r), r.rating, r.reviewed_at))


def _name(r: Review) -> str:
    return f"{r.outlet.brand.name}, {r.outlet.area or r.outlet.outlet_name}"


def _said(r: Review) -> str:
    return " ".join((r.body or "").split()) or "No comment, rating only"


def _many_brands(rows) -> bool:
    return len({r.outlet.brand_id for r in rows}) > 1


def _where(r: Review, many: bool) -> str:
    """The outlet, with its brand only when the report covers several."""
    return _name(r) if many else r.outlet.area or r.outlet.outlet_name


def _state(r: Review) -> str:
    return "Replied" if r.reply_status == "replied" else "No reply yet"


def _title(rows) -> str:
    return f"{len(rows)} dining review{'' if len(rows) == 1 else 's'} of {MAX_STARS} stars or below"


def whatsapp_text(rows: list[Review]) -> str:
    """As many reviews as fit, the lowest rated first, then how many more. Bullets on one line: WhatsApp refuses line breaks
    inside a template's values. The brand is named only when there are several (the message already names a single one)."""
    many = _many_brands(rows)
    lines, used = [], 0
    ordered = sorted(rows, key=lambda r: (r.rating, _name(r)))
    for i, r in enumerate(ordered):
        line = f"• {_where(r, many)}: {float(r.rating):g}★ by {_flat(r.author_name or 'a customer', 30)}, \"{_flat(_said(r), 110)}\""
        if lines and used + len(line) + 12 > WHATSAPP_CHARS:
            lines.append(f"• +{len(ordered) - i} more")
            break
        lines.append(line)
        used += len(line) + 1
    return " ".join(lines)


def render(rows: list[Review], who: str, day: date) -> tuple[str, str, str]:
    """(subject, text, html) of the email: a table of every review, and the same in words. The table is kept bare on purpose: on
    23 Dec 2026 a designed version (logo, colours, button) was accepted by Amazon SES but never reached Gmail."""
    link = _cfg("SITE_URL", "https://app.socialspork.com").rstrip("/") + "/#/reviews"
    when = f"{day:%a} {day.day} {day:%b}"
    groups = defaultdict(list)
    for r in rows:
        groups[_name(r)].append(r)
    text = [f"{GREETING},", "", f"{_title(rows)}, {when}", ""]
    for name, found in groups.items():
        text += [name, *(f"  {float(r.rating):g}★ {r.author_name or 'A customer'}: {_said(r)} ({_state(r)})" for r in found), ""]
    text.append(link)

    many = _many_brands(rows)
    head = "".join(f'<th align="left">{h}</th>' for h in ("Outlet", "Stars", "Customer", "Review", "Reply"))
    body = "".join("<tr>" + "".join(f'<td valign="top">{escape(v)}</td>' for v in
                                    (_where(r, many), f"{float(r.rating):g}", r.author_name or "A customer", _said(r), _state(r))) + "</tr>\n" for r in rows)
    html = (f"<html><body>\n<p>{GREETING},</p>\n<p><b>{escape(who)}</b><br>{escape(_title(rows))}, {escape(when)}</p>\n"
            f'<table border="1" cellpadding="6" cellspacing="0">\n<tr>{head}</tr>\n{body}</table>\n'
            f'<p>The same list is attached as an Excel sheet.</p>\n<p><a href="{escape(link)}">Open reviews</a></p>\n</body></html>')
    return f"{_title(rows)} · {who} · {when}", "\n".join(text), html


def excel(rows: list[Review]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Dining reviews"
    ws.append(["Date", "Brand", "Outlet", "Stars", "Customer", "Review", "Reply status", "Restaurant's reply"])
    for r in rows:
        replies = r.replies.all()
        values = [r.reviewed_at.astimezone(IST).replace(tzinfo=None), r.outlet.brand.name, _where(r, False), float(r.rating), r.author_name or "",
                  r.body or "", _state(r), replies[0].body if replies else ""]
        ws.append([ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in values])
        for c in ws[ws.max_row]:
            if c.data_type == "f":  # a review that starts with "=" is words, never a formula
                c.data_type = "s"
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(ws.max_row, 1).number_format = "dd mmm yyyy hh:mm"
    for c in ws[1]:
        c.font = Font(bold=True)
    for col, width in zip("ABCDEFGH", (18, 24, 24, 7, 22, 70, 14, 60)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _email(to: str, rows: list[Review], who: str, day: date) -> str | None:
    """None when sent, else the error."""
    try:
        subject, text, html = render(rows, who, day)
        msg = EmailMultiAlternatives(subject, text, None, [to])
        msg.attach_alternative(html, "text/html")
        msg.attach(f"{who} dining reviews {day:%d %b %Y}.xlsx".replace("/", "-"), excel(rows), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        msg.send()
    except Exception as e:  # noqa: BLE001  one address failing must not stop the rest
        log.exception("dining review email failed")
        return str(e) or e.__class__.__name__
    return None


def _who(rows, client) -> str:
    return client.name if _many_brands(rows) else rows[0].outlet.brand.name


def send_sample(client, to: str, day: date) -> str:
    """The email for all of a client's outlets, to one address now. Not logged, so it never counts as someone's daily report."""
    rows = low_reviews(BrandOutlet.objects.filter(brand__client=client, is_active=True).values_list("id", flat=True), day)
    if not rows:
        return f"{client.name}: no dining reviews of {MAX_STARS} stars or below on {day}"
    error = _email(to, rows, _who(rows, client), day)
    return f"{client.name}: {'FAILED ' + error if error else 'sample sent, ' + _title(rows)} · {to}"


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
        who = _who(rows, r.client)
        if dry_run:
            said.append(f"{who}: would send {_title(rows)} to {r.address}")
            continue
        try:
            subject = render(rows, who, day)[0]
            if r.channel == "whatsapp":
                error = _whatsapp(r.address, _cfg("WHATSAPP_TEMPLATE_GENERIC", "restaurant_offline_alert"),
                                  [_title(rows), _flat(who, 60), f"{day.day} {day:%b}", "Zomato / District dining", whatsapp_text(rows)])
            else:
                error = _email(r.address, rows, who, day)
        except Exception as e:  # noqa: BLE001  one person's failure must not stop the rest
            log.exception("dining review report failed for recipient %s", r.id)
            subject, error = "Daily dining reviews", str(e) or e.__class__.__name__
        AlertDelivery.objects.create(recipient=r, client=r.client, kind=KIND, ref=ref, channel=r.channel, address=r.address,
                                     status="failed" if error else "sent", summary=subject, error=error or "")
        said.append(f"{who}: {'FAILED ' + error if error else subject} · {r.address}")
    return said
