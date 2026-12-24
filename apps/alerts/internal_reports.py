"""Reports SocialSpork's own team gets on WhatsApp (not clients), switched on and timed from the Reports control page.

Today there is one: "Sales so far today". The collector's "Zomato today sales" and "Swiggy today sales" tasks read each
platform's dashboard at 19:50 and save every outlet's figures for the day so far in sales_snapshots; at the report's time
(default 20:00) `manage.py send_internal_reports` (cron, every 5 minutes) adds them up over every outlet we manage and WhatsApps
the total to each active recipient, once a day. If one platform's figures aren't in by 30 minutes after the time, it is sent
without them and says so. Zomato's sales are before discounts and Swiggy's are net sales, so they are shown apart, never added.
"""

import logging
from datetime import date, datetime, time, timedelta

from django.db.models import Count, Sum
from django.utils import timezone as djtz

from .models import InternalReport, InternalReportRecipient, InternalReportSend, SalesSnapshot
from .notify import IST, _cfg, _whatsapp

log = logging.getLogger(__name__)
SLUG = "daily_sales"
DEFAULTS = {SLUG: {"name": "Sales so far today", "send_time": time(20, 0)}}
WAIT_MINUTES = 30      # how long after the time to wait for a platform's figures
FRESH_FROM = time(19, 0)  # figures read before this are not the evening ones
TEMPLATE = "WHATSAPP_TEMPLATE_INTERNAL_SALES"
TEMPLATE_DEFAULT = "internal_sales_today"


def reports() -> list[InternalReport]:
    """Every report that exists, creating the ones the code knows about (switched off) the first time."""
    for slug, d in DEFAULTS.items():
        InternalReport.objects.get_or_create(slug=slug, defaults={"name": d["name"], "send_time": d["send_time"]})
    return list(InternalReport.objects.order_by("id"))


def _money(n) -> str:
    n = float(n or 0)
    return f"₹{n / 1e5:.2f} L" if n >= 1e5 else f"₹{n:,.0f}"


def platform_figures(day: date, platform: str) -> dict | None:
    """Totals of the day's snapshots on one platform over every outlet we manage; None when nothing was read."""
    rows = SalesSnapshot.objects.filter(day=day, platform=platform, outlet__is_active=True)
    t = rows.aggregate(sales=Sum("sales"), orders=Sum("orders"), outlets=Count("id"), cancelled=Sum("cancelled"), loss=Sum("cancelled_loss"))
    if not t["outlets"]:
        return None
    taken = max(rows.values_list("taken_at", flat=True))
    trading = rows.filter(orders__gt=0).count()
    out = {"sales": float(t["sales"] or 0), "orders": int(t["orders"] or 0), "outlets": t["outlets"], "trading": trading, "taken_at": taken}
    out["aov"] = out["sales"] / out["orders"] if out["orders"] else 0
    if platform == "zomato":
        out["rejecting"] = rows.filter(rejection_pct__gt=0).count()
    else:
        out["cancelled"], out["loss"] = int(t["cancelled"] or 0), float(t["loss"] or 0)
    return out


def fresh(f: dict | None) -> bool:
    return bool(f) and f["taken_at"].astimezone(IST).time() >= FRESH_FROM


def _line(platform: str, f: dict | None) -> str:
    if not f:
        return "figures not available"
    s = f"{_money(f['sales'])} · {f['orders']:,} orders · AOV ₹{f['aov']:,.0f} · {f['trading']} of {f['outlets']} outlets trading"
    if platform == "zomato":
        return s + (f" · {f['rejecting']} outlet(s) with rejected orders" if f["rejecting"] else "")
    return s + (f" · {f['cancelled']} cancelled (₹{f['loss']:,.0f} lost)" if f["cancelled"] else "")


def compose(day: date) -> dict:
    """{params, preview, zomato, swiggy} for the template: [when, Zomato line, Swiggy line, note]."""
    z, s = platform_figures(day, "zomato"), platform_figures(day, "swiggy")
    taken = max((f["taken_at"] for f in (z, s) if f), default=None)
    when = f"{day.day} {day:%b}" + (f", {taken.astimezone(IST):%I:%M %p}".replace(" 0", " ").lower() if taken else "")
    notes = ["Zomato sales are before discounts, Swiggy are net sales."]
    for name, f in (("Zomato", z), ("Swiggy", s)):
        if f and not fresh(f):
            notes.append(f"{name} figures are from {f['taken_at'].astimezone(IST):%I:%M %p}, not the evening.".replace(" 0", " "))
    params = [when, _line("zomato", z), _line("swiggy", s), " ".join(notes)]
    preview = f"Sales so far today ({when})\n\nZomato: {params[1]}\nSwiggy: {params[2]}\n\n{params[3]}"
    return {"params": params, "preview": preview, "zomato": z, "swiggy": s}


def _send(report: InternalReport, phone: str, day: date, params: list[str], status: str) -> str | None:
    error = _whatsapp(phone, _cfg(TEMPLATE, TEMPLATE_DEFAULT), params)
    InternalReportSend.objects.create(report=report, day=day, phone=phone, status="failed" if error else status,
                                      summary=params[0], error=error or "")
    return error


def send_test(report: InternalReport, phone: str, now=None) -> str | None:
    """Send the latest figures to one number now (does not count as the day's send)."""
    now = (now or djtz.now()).astimezone(IST)
    return _send(report, phone, now.date(), compose(now.date())["params"], "test")


def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    said = []
    for report in reports():
        if not report.is_active:
            continue
        due = datetime.combine(now.date(), report.send_time, tzinfo=IST)
        if now < due or now >= due + timedelta(hours=3):
            continue
        people = [r.phone for r in report.recipients.filter(is_active=True)]
        done = set(report.sends.filter(day=now.date(), status="sent").values_list("phone", flat=True))
        todo = [p for p in people if p not in done]
        if not todo:
            continue
        c = compose(now.date())
        waiting = [n for n in ("zomato", "swiggy") if not fresh(c[n])]
        if waiting and now < due + timedelta(minutes=WAIT_MINUTES):
            said.append(f"{report.name}: waiting for {' and '.join(waiting)} figures")
            continue
        for phone in todo:
            if report.sends.filter(day=now.date(), phone=phone, status="failed").count() >= 3:
                continue
            if dry_run:
                said.append(f"{report.name}: would send to {phone}")
                continue
            error = _send(report, phone, now.date(), c["params"], "sent")
            said.append(f"{report.name}: {'FAILED ' + error if error else 'sent to ' + phone}")
    return said
