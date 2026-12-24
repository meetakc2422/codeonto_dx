"""Dining slots on WhatsApp several times a day (12 pm, 3 pm, 6 pm, 8 pm), from the Reports control page: for each number's brands, how many
of today's District slots are left and booked at lunch and dinner, and a PDF with every outlet. Not to be confused with slot_alerts.py, which
only speaks up when an outlet is under its limit.

Slots are read every 15 minutes. An outlet whose last reading is older than FRESH is never quoted as current: the report waits WAIT for it, then
goes out naming it. When nothing at all is fresh, nothing is sent and the page's history says so.

"Booked" is what the Slots page calls it: the most slots ever seen for that date, meal and offer, minus those left. A cancellation or a change
made by hand moves it too, so it is called an estimate wherever there is room."""

import io
from collections import defaultdict
from datetime import datetime, time, timedelta
from xml.sax.saxutils import escape

from django.utils import timezone as djtz
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle

from apps.metrics.models import DiningOfferSnapshot as Offer, DiningSlotAlert
from apps.metrics.report_pdf import F, FB, FS
from apps.outlets.models import BrandOutlet

from . import internal_reports as ir
from .models import InternalReport, InternalReportRecipient, InternalReportSend
from .notify import IST, _cfg, _whatsapp
from .review_pdf import BAD, INK, PANEL, RULE, SOFT, _p
from .sales_pdf import MARGIN, W, _footer

SLUG = ir.SLOTS_SLUG
TIMES = "12:00,15:00,18:00,20:00"
FRESH = timedelta(minutes=45)
WAIT = timedelta(minutes=20)    # how long after the time to wait for outlets that were not read lately
WINDOW = timedelta(minutes=50)  # a run this long after a time still does it
MEALS = ("Lunch", "Dinner", "All Day")
TEMPLATE, TEMPLATE_DEFAULT = "WHATSAPP_TEMPLATE_DINING_REPORT", "dining_slots_update"
NOTE = ("Booked is an estimate: the most slots seen for today minus the slots left, so a cancelled booking or a change made by hand moves it too. "
        "Offers that need no booking have no slots and are not counted.")


def times_of(report: InternalReport) -> list[time]:
    return [time.fromisoformat(t) for t in (report.send_times or TIMES).split(",")]


def read_times(values) -> str | None:
    """["8:00 pm"...] is not accepted, only HH:MM: '12:00,15:00', in order and without repeats; None when one of them is not a time."""
    try:
        out = sorted({time.fromisoformat(str(v).strip().zfill(5)).strftime("%H:%M") for v in values if str(v).strip()})
    except (TypeError, ValueError):
        return None
    mins = [int(t[:2]) * 60 + int(t[3:]) for t in out]
    return ",".join(out) if 1 <= len(out) <= 8 and all(b - a >= 60 for a, b in zip(mins, mins[1:])) else None


def outlets_now(now, brands=None) -> list[dict]:
    """Each dining outlet of these brands (None = all): when it was read, and per meal today's slots left (None: no longer offered) and booked."""
    qs = BrandOutlet.objects.filter(is_active=True, zomato__is_dining=True, zomato__is_active=True, brand__is_active=True, brand__client__is_active=True,
                                    brand__client__is_demo=False).select_related("brand").order_by("brand__name", "city", "area", "outlet_name")
    if brands is not None:
        qs = qs.filter(brand_id__in=brands)
    outlets, today = list(qs), now.astimezone(IST).date()
    limits = {x.outlet_id: {"Lunch": x.lunch_below, "Dinner": x.dinner_below} for x in DiningSlotAlert.objects.filter(outlet__in=outlets)}
    seen, latest = defaultdict(list), {}
    rows = Offer.objects.filter(res_id__in=[o.zomato_id for o in outlets], for_date=today, taken_at__lte=now).order_by("taken_at")
    for rid, at, meal, offer, left in rows.values_list("res_id", "taken_at", "meal_time", "offer", "slots_left"):
        if left is not None:
            seen[(rid, meal, offer)].append((at, left))
    # the last reading counts even when it had nothing for today: then today's offers are over, not the reading old
    for rid, at in Offer.objects.filter(res_id__in=[o.zomato_id for o in outlets], taken_at__gt=now - FRESH, taken_at__lte=now).order_by("taken_at").values_list("res_id", "taken_at"):
        latest[rid] = at
    by_outlet = defaultdict(list)
    for (rid, meal, offer), readings in seen.items():
        by_outlet[rid].append((meal, offer, readings))
    out = []
    for o in outlets:
        at, meals = latest.get(o.zomato_id), {}
        for meal, offer, readings in by_outlet[o.zomato_id] if at else ():
            when, left = readings[-1]
            m = meals.setdefault(meal, {"left": None, "booked": 0, "offers": []})
            m["booked"] += max(v for _, v in readings) - left
            if when == at:
                m["left"] = (m["left"] or 0) + left
                m["offers"].append(offer)
        out.append({"brand": o.brand.name, "name": ", ".join(x for x in (o.area or o.outlet_name, o.city) if x), "read_at": at, "meals": meals, "limits": limits.get(o.id, {})})
    return out


def _total(rows, meal) -> dict | None:
    got = [r["meals"][meal] for r in rows if meal in r["meals"]]
    if not got:
        return None
    still = [m["left"] for m in got if m["left"] is not None]
    return {"left": sum(still) if still else None, "booked": sum(m["booked"] for m in got), "outlets": len(still)}


def _said(t: dict | None) -> str:
    if not t:
        return "no slots today"
    if t["left"] is None:
        return f"closed for now, {t['booked']} booked"
    return f"{t['left']} slots left, {t['booked']} booked, {t['outlets']} outlet{'' if t['outlets'] == 1 else 's'} open"


def _outlet_line(r, many) -> str:
    parts = [f"{meal.lower()} {'closed' if m['left'] is None else str(m['left']) + ' left'}, {m['booked']} booked" for meal in MEALS if (m := r["meals"].get(meal))]
    return f"{r['brand'] + ' ' if many else ''}{r['name']}: {'; '.join(parts) or 'no slots today'}"


def compose(now, brands=None, link: str | None = None) -> dict:
    """The message: [whose and when, lunch, dinner, outlets, PDF link]. "stale" are the outlets without a recent reading."""
    rows = outlets_now(now, brands)
    good, stale = [r for r in rows if r["read_at"]], [r for r in rows if not r["read_at"]]
    read = min((r["read_at"] for r in good), default=now).astimezone(IST)
    when = f"{read.day} {read:%b}, " + f"{read:%I:%M %p}".lstrip("0").lower()
    names = {r["brand"] for r in rows}
    many, whose = len(names) > 1, ir._names(brands) or "All brands"
    lines = [_outlet_line(r, many) for r in good]
    details = " · ".join(lines)
    if len(details) > 600:  # too many to read in a message: the ones closest to full, the PDF has them all
        low = sorted((m["left"], r["name"] if not many else f"{r['brand']} {r['name']}", meal.lower()) for r in good for meal, m in r["meals"].items() if m["left"] is not None)[:5]
        details = "Fewest slots left: " + ", ".join(f"{name} {meal} {left}" for left, name, meal in low) if low else "No slots are open now"
    if any("All Day" in r["meals"] for r in good):
        details = f"All day: {_said(_total(good, 'All Day'))}. {details}"
    if stale:
        details += f". Not read lately, so not counted: {', '.join(r['name'] for r in stale[:4])}{f' and {len(stale) - 4} more' if len(stale) > 4 else ''}"
    params = [f"{whose}, {when}", _said(_total(good, "Lunch")), _said(_total(good, "Dinner")), details or "-", link or "(link to the PDF)"]
    return {"rows": rows, "good": len(good), "stale": len(stale), "title": whose, "when": when, "params": params,
            "preview": f"Dining slots update: {params[0]}.\n\nLunch: {params[1]}\n\nDinner: {params[2]}\n\n{params[3]}\n\nOutlet-wise PDF (link works for 7 days): {params[4]}\n\nSent by SocialSpork."}


def build_pdf(c: dict) -> bytes:
    figs = [58, 58, 58, 58, 62]
    many = len({r["brand"] for r in c["rows"]}) > 1
    data = [["", "Lunch", "", "Dinner", "", ""], ["Outlet", "Left", "Booked", "Left", "Booked", "Read at"]]
    style = [("FONT", (0, 0), (-1, -1), F, 9), ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("ALIGN", (1, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("SPAN", (1, 0), (2, 0)), ("SPAN", (3, 0), (4, 0)),
             ("ALIGN", (1, 0), (-1, 0), "CENTER"), ("FONT", (0, 0), (-1, 0), FB, 9), ("BACKGROUND", (1, 0), (4, 0), INK), ("TEXTCOLOR", (1, 0), (4, 0), colors.white),
             ("FONT", (0, 1), (-1, 1), FS, 8), ("TEXTCOLOR", (0, 1), (-1, 1), SOFT), ("BACKGROUND", (0, 1), (-1, 1), PANEL),
             ("LINEBELOW", (0, 2), (-1, -1), 0.5, RULE), ("LINEBEFORE", (3, 0), (3, -1), 0.5, RULE)]
    for i, r in enumerate(c["rows"], 2):
        offers = [f"{meal}: {', '.join(m['offers'])}" for meal in MEALS if (m := r["meals"].get(meal)) and m["offers"]]
        if (whole := r["meals"].get("All Day")) and whole["left"] is not None:
            offers.append(f"All day {whole['left']} left, {whole['booked']} booked")
        name = f'<font name="{FB}">{escape((r["brand"] + " · " if many else "") + r["name"])}</font>' + (f'<br/><font size="7.5" color="#6B7280">{escape(" · ".join(offers))}</font>' if offers else "")
        cells = []
        for j, meal in enumerate(("Lunch", "Dinner")):
            m = r["meals"].get(meal)
            cells += ["–", "–"] if not m else ["Closed" if m["left"] is None else str(m["left"]), str(m["booked"])]
            if m and m["left"] is not None and (m["left"] == 0 or m["left"] < (r["limits"].get(meal) or 0)):
                style += [("TEXTCOLOR", (1 + 2 * j, i), (1 + 2 * j, i), BAD), ("FONT", (1 + 2 * j, i), (1 + 2 * j, i), FB, 9)]
        data.append([_p(name, 9, lead=11.5), *cells, f"{r['read_at'].astimezone(IST):%I:%M %p}".lstrip("0") if r["read_at"] else "Not read"])
    total = []
    good = [r for r in c["rows"] if r["read_at"]]
    for meal in ("Lunch", "Dinner"):
        t = _total(good, meal)
        total += ["–", "–"] if not t else ["Closed" if t["left"] is None else str(t["left"]), str(t["booked"])]
    data.append(["Total", *total, ""])
    style += [("FONT", (0, -1), (-1, -1), FB, 9), ("BACKGROUND", (0, -1), (-1, -1), PANEL)]
    story = [_p(f'<font name="{FB}">SocialSpork</font> <font color="#6B7280">· Dining slots for today · {escape(c["when"])}</font>', 9.5), Spacer(1, 8),
             _p(escape(c["title"]), 19, FB, lead=23), Spacer(1, 10), Table(data, colWidths=[W - sum(figs), *figs], repeatRows=2, style=TableStyle(style)),
             Spacer(1, 8), _p(NOTE, 8, color=SOFT)]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN - 6, rightMargin=MARGIN - 6, topMargin=22, bottomMargin=30,
                      title=f"{c['title']}: dining slots").build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out.getvalue()


def _with_link(now, brands) -> dict:
    from apps.metrics.report import keep_shared_pdf

    c = compose(now, brands)
    local = now.astimezone(IST)
    path = keep_shared_pdf(build_pdf(c), f"{c['title']} - Dining slots - {local.day} {local:%b %Y %H%M}.pdf")["path"]
    c["params"][4] = _cfg("SITE_URL", "https://app.socialspork.com").rstrip("/") + path
    c["preview"] = c["preview"].replace("(link to the PDF)", c["params"][4])
    return c


def message_for(person: InternalReportRecipient, now=None) -> dict | None:
    """What this person would get now; None when no brand is picked or none of the brands has a dining outlet read lately."""
    now, brands = now or djtz.now(), ir.scope_of(person)
    if brands == () or not compose(now, brands)["good"]:
        return None
    return _with_link(now, brands)


def _send(report, phone, now, slot, params, status) -> str | None:
    error = _whatsapp(phone, _cfg(TEMPLATE, TEMPLATE_DEFAULT), params)
    InternalReportSend.objects.create(report=report, day=now.astimezone(IST).date(), slot=slot, phone=phone, status="failed" if error else status, summary=params[0], error=error or "")
    return error


def send_test(report: InternalReport, phone: str, now=None) -> str | None:
    now = now or djtz.now()
    c = message_for(report.recipients.get(phone=phone), now)
    return _send(report, phone, now, "", c["params"], "test") if c else "None of this number's brands has a dining outlet read in the last 45 minutes."


def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    ir.reports()
    report, said = InternalReport.objects.get(slug=SLUG), []
    if not report.is_active:
        return said
    due = next((at for t in reversed(times_of(report)) if (at := datetime.combine(now.date(), t, tzinfo=IST)) <= now < at + WINDOW), None)
    if not due:
        return said
    slot = f"{due:%H:%M}"
    sends = report.sends.filter(day=now.date(), slot=slot)
    done = set(sends.filter(status="sent").values_list("phone", flat=True))
    groups = defaultdict(list)  # people with the same brands share one PDF
    for r in report.recipients.filter(is_active=True).order_by("id"):
        if r.phone not in done and sends.filter(phone=r.phone, status="failed").count() < 3:
            groups[ir.scope_of(r)].append(r.phone)
    for brands, phones in groups.items():
        whose = f"{report.name} {slot} ({ir._names(brands) or 'all brands'})"
        c = None if brands == () else compose(now, brands)
        if not c or not c["rows"]:
            said.append(f"{whose}: no dining outlets for {', '.join(phones)}, nothing sent")
            continue
        if c["stale"] and now < due + WAIT:
            said.append(f"{whose}: waiting for {c['stale']} outlet(s) without a recent reading")
            continue
        if not c["good"]:
            said.append(f"{whose}: slots have not been read lately, nothing sent")
            for phone in phones:
                if not dry_run and not sends.filter(phone=phone).exists():
                    InternalReportSend.objects.create(report=report, day=now.date(), slot=slot, phone=phone, status="failed", summary=whose, error="Slots have not been read in the last 45 minutes")
            continue
        if dry_run:
            said += [f"{whose}: would send to {phone}" for phone in phones]
            continue
        params = _with_link(now, brands)["params"]
        for phone in phones:
            error = _send(report, phone, now, slot, params, "sent")
            said.append(f"{whose}: {'FAILED ' + error if error else 'sent to ' + phone}")
    return said
