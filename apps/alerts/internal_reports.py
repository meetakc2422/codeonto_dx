"""Reports SocialSpork's own team gets on WhatsApp (not clients), switched on and timed from the Reports control page.

Today there is one: "Sales so far today". The collector's "Zomato today sales" and "Swiggy today sales" tasks read each
platform's dashboard at 19:50 and save every outlet's figures for the day so far in sales_snapshots; at the report's time
(default 20:00) `manage.py send_internal_reports` (cron, every 5 minutes) adds them up over every outlet we manage and WhatsApps
the total to each active recipient, once a day. A total is only ever sent whole: when a login failed and its outlets are missing,
or the reading is not this evening's, the report waits (the collector reads again at 19:58 and 20:15), and 30 minutes after the
time it goes out without that platform's figure and says why. Each platform's figure is its own (Zomato Total sales, Swiggy Net sales), so they are shown apart.
"""

import logging
from datetime import date, datetime, time, timedelta

from django.db.models import Count, Max, Sum
from django.utils import timezone as djtz

from .models import InternalReport, InternalReportRecipient, InternalReportSend, SalesSnapshot
from .notify import IST, _cfg, _whatsapp

log = logging.getLogger(__name__)
SLUG = "daily_sales"
DEFAULTS = {SLUG: {"name": "Sales so far today", "send_time": time(20, 0)}}
WAIT_MINUTES = 30      # how long after the time to wait for a platform's figures
FRESH_FROM = time(19, 0)  # figures read before this are not the evening ones
SAME_READING = timedelta(minutes=60)  # rows older than this against the platform's latest are left over from an earlier reading
USUAL_DAYS = 7            # the outlets read on any of these days are the ones today's reading should have
MISSING_OK = 0.02         # share of them that may be missing (a store the app stopped listing); more means a login failed
TEMPLATE = "WHATSAPP_TEMPLATE_INTERNAL_SALES"
TEMPLATE_DEFAULT = "internal_sales_report"


def reports() -> list[InternalReport]:
    """Every report that exists, creating the ones the code knows about (switched off) the first time."""
    for slug, d in DEFAULTS.items():
        InternalReport.objects.get_or_create(slug=slug, defaults={"name": d["name"], "send_time": d["send_time"]})
    return list(InternalReport.objects.order_by("id"))


def _clock(at) -> str:
    return f"{at.astimezone(IST):%I:%M %p}".lstrip("0")


def _money(n) -> str:
    n = float(n or 0)
    return f"₹{n / 1e5:.2f} L" if n >= 1e5 else f"₹{n:,.0f}"


def _reading(day: date, platform: str):
    """The day's latest reading of one platform: an outlet whose row is from an earlier reading (its login failed since) is left out."""
    rows = SalesSnapshot.objects.filter(day=day, platform=platform, outlet__is_active=True)
    latest = rows.aggregate(t=Max("taken_at"))["t"]
    return rows.filter(taken_at__gte=latest - SAME_READING) if latest else rows


def _missing(day: date, platform: str, rows) -> tuple[int, int]:
    """(outlets that should be in the reading but aren't, outlets that should be), going by what was read in the last week."""
    mapped = {"zomato": "outlet__zomato__is_active", "swiggy": "outlet__swiggy__is_active"}[platform]
    usual = set(SalesSnapshot.objects.filter(platform=platform, day__gte=day - timedelta(days=USUAL_DAYS), day__lt=day, outlet__is_active=True,
                                             **{mapped: True}).values_list("outlet_id", flat=True))
    got = set(rows.values_list("outlet_id", flat=True))
    return len(usual - got), len(usual | got)


def platform_figures(day: date, platform: str) -> dict | None:
    """Totals of the day's latest reading on one platform over every outlet we manage; None when nothing was read."""
    rows = _reading(day, platform)
    t = rows.aggregate(sales=Sum("sales"), orders=Sum("orders"), outlets=Count("id"), cancelled=Sum("cancelled"), loss=Sum("cancelled_loss"))
    if not t["outlets"]:
        return None
    taken = max(rows.values_list("taken_at", flat=True))
    trading = rows.filter(orders__gt=0).count()
    out = {"sales": float(t["sales"] or 0), "orders": int(t["orders"] or 0), "outlets": t["outlets"], "trading": trading, "taken_at": taken}
    out["missing"], out["expected"] = _missing(day, platform, rows)
    out["aov"] = out["sales"] / out["orders"] if out["orders"] else 0
    if platform == "zomato":
        out["rejecting"] = rows.filter(rejection_pct__gt=0).count()
    else:
        out["cancelled"], out["loss"] = int(t["cancelled"] or 0), float(t["loss"] or 0)
    return out


def fresh(f: dict | None) -> bool:
    return bool(f) and f["taken_at"].astimezone(IST).time() >= FRESH_FROM


def whole(f: dict | None) -> bool:
    """Every outlet that should be in the reading is (bar a stray few)."""
    return bool(f) and f["missing"] <= f["expected"] * MISSING_OK


def usable(f: dict | None, final: bool) -> bool:
    """Whether a total may be shown. final: the day's real send, which also needs the evening's reading."""
    return whole(f) and (fresh(f) or not final)


def _line(platform: str, f: dict | None, final: bool = False) -> str:
    if not f:
        return "figures not available"
    if not whole(f):
        return f"figures not available, only {f['outlets']} of {f['expected']} outlets could be read"
    if not usable(f, final):
        return f"figures not available, last read at {_clock(f['taken_at'])}"
    s = f"{_money(f['sales'])} · {f['orders']:,} orders · AOV ₹{f['aov']:,.0f} · {f['trading']} of {f['outlets']} outlets trading"
    if platform == "zomato":
        return s + (f" · {f['rejecting']} outlet(s) with rejected orders" if f["rejecting"] else "")
    return s + (f" · {f['cancelled']} cancelled (₹{f['loss']:,.0f} lost)" if f["cancelled"] else "")


def _rows(day: date, final: bool = False) -> list[dict]:
    """One dict per active outlet that has a reading today: its client, brand, place and each platform's snapshot. A platform whose
    total is held back in the message is left out here too."""
    out = {}
    for sn in [sn for p in ("zomato", "swiggy") if usable(platform_figures(day, p), final) for sn in _reading(day, p).select_related("outlet__brand__client")]:
        o = sn.outlet
        row = out.setdefault(o.id, {"client": o.brand.client.name, "brand": o.brand.name, "outlet": o.area or o.outlet_name, "city": o.city, "zomato": None, "swiggy": None})
        row[sn.platform] = sn
    return sorted(out.values(), key=lambda r: (r["client"].lower(), r["brand"].lower(), r["city"].lower(), r["outlet"].lower()))


def _sum(snaps, field):
    """None, not 0, when none of them was read."""
    return sum(float(getattr(s, field) or 0) for s in snaps if s) if any(snaps) else None


def excel_bytes(day: date, final: bool = False) -> bytes:
    """The day's readings as an Excel file: a Brands sheet and an Outlets sheet, one row each, Zomato and Swiggy side by side."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    rows = _rows(day, final)
    wb = Workbook()
    head = ["Zomato sales", "Zomato orders", "Zomato AOV", "Swiggy net sales", "Swiggy orders", "Swiggy AOV"]
    fills = [PatternFill("solid", fgColor=c) for c in ("0B1229", "C2273A", "E07312")]

    def fill_sheet(ws, lead, items, extra=()):
        ws.append(lead + head + list(extra))
        for i, cell in enumerate(ws[1]):
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = fills[0] if i < len(lead) else fills[1] if i < len(lead) + 3 else fills[2] if i < len(lead) + 6 else fills[0]
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for first, z, s, tail in items:
            zs, ss, zo, so = _sum(z, "sales"), _sum(s, "sales"), _sum(z, "orders"), _sum(s, "orders")
            ws.append(first + [zs, zo, round(zs / zo) if zo else None, ss, so, round(ss / so) if so else None] + tail)
        for col in ws.iter_cols(min_col=len(lead) + 1, max_col=len(lead) + 6, min_row=2):
            for c in col:
                c.number_format = "#,##0"
        ws.freeze_panes = ws.cell(2, len(lead) + 1)
        for i, col in enumerate(ws.columns, 1):
            ws.column_dimensions[col[0].column_letter].width = 26 if i <= len(lead) else 15

    brands, order = {}, []
    for r in rows:
        key = (r["client"], r["brand"])
        if key not in brands:
            brands[key] = {"z": [], "s": [], "n": 0}
            order.append(key)
        brands[key]["z"].append(r["zomato"])
        brands[key]["s"].append(r["swiggy"])
        brands[key]["n"] += 1
    ws = wb.active
    ws.title = "Brands"
    items = [([c, b, brands[(c, b)]["n"]], brands[(c, b)]["z"], brands[(c, b)]["s"], []) for c, b in order]
    items.append((["All brands", "", sum(v["n"] for v in brands.values())], [r["zomato"] for r in rows], [r["swiggy"] for r in rows], []))
    fill_sheet(ws, ["Client", "Brand", "Outlets read"], items)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)

    ws = wb.create_sheet("Outlets")
    items = [([r["client"], r["brand"], r["outlet"], r["city"]], [r["zomato"]], [r["swiggy"]],
              [float(r["zomato"].rejection_pct) if r["zomato"] and r["zomato"].rejection_pct is not None else None,
               r["swiggy"].cancelled if r["swiggy"] else None]) for r in rows]
    fill_sheet(ws, ["Client", "Brand", "Outlet", "City"], items, extra=["Zomato rejection %", "Swiggy cancelled orders"])

    ws = wb.create_sheet("Notes")
    taken = [s.taken_at for r in rows for s in (r["zomato"], r["swiggy"]) if s]
    ws.append(["Sales so far today, " + f"{day.day} {day:%b %Y}"])
    ws.append(["Read at", max(taken).astimezone(IST).strftime("%I:%M %p").lstrip("0") if taken else "nothing read"])
    ws.append(["Zomato sales are the Total sales Zomato shows; Swiggy sales are its Net sales. Each is the app's own figure for the day so far."])
    for p in ("zomato", "swiggy"):
        f = platform_figures(day, p)
        if not usable(f, final):
            ws.append([f"{p.title()}: {_line(p, f, final)}"])
    ws.append(["Only outlets mapped to a brand on SocialSpork are listed. Zomato and Swiggy AOV = sales / delivered orders."])
    ws.column_dimensions["A"].width = 100
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_link(day: date, final: bool = False) -> str:
    """Keep today's Excel under a 7-day link and return its full address."""
    from apps.metrics.report import keep_shared_pdf

    path = keep_shared_pdf(excel_bytes(day, final), f"Sales so far today - {day.day} {day:%b %Y}.xlsx", ext="xlsx")["path"]
    return _cfg("SITE_URL", "https://app.socialspork.com").rstrip("/") + path


def compose(day: date, link: str | None = None, final: bool = False) -> dict:
    """{params, preview, zomato, swiggy} for the template: [when, Zomato line, Swiggy line, note, Excel link]."""
    z, s = platform_figures(day, "zomato"), platform_figures(day, "swiggy")
    taken = max((f["taken_at"] for f in (z, s) if usable(f, final)), default=None)
    when = f"{day.day} {day:%b}" + (f", {taken.astimezone(IST):%I:%M %p}".replace(" 0", " ").lower() if taken else "")
    notes = ["Zomato Total sales and Swiggy Net sales are each app's own figure for the day so far."]
    for name, f in (("Zomato", z), ("Swiggy", s)):
        if not usable(f, final):
            continue
        if f["missing"]:
            notes.append(f"{name}: {f['missing']} of {f['expected']} outlets could not be read and are not counted.")
        if not fresh(f):
            notes.append(f"{name} figures are from {f['taken_at'].astimezone(IST):%I:%M %p}, not the evening.".replace(" 0", " "))
    params = [when, _line("zomato", z, final), _line("swiggy", s, final), " ".join(notes), link or "(link to the brand-wise and outlet-wise Excel)"]
    preview = f"Sales so far today ({when})\n\nZomato: {params[1]}\nSwiggy: {params[2]}\n\n{params[3]}\n\nBrand-wise and outlet-wise Excel: {params[4]}"
    return {"params": params, "preview": preview, "zomato": z, "swiggy": s}


def _send(report: InternalReport, phone: str, day: date, params: list[str], status: str) -> str | None:
    error = _whatsapp(phone, _cfg(TEMPLATE, TEMPLATE_DEFAULT), params)
    InternalReportSend.objects.create(report=report, day=day, phone=phone, status="failed" if error else status,
                                      summary=params[0], error=error or "")
    return error


def send_test(report: InternalReport, phone: str, now=None) -> str | None:
    """Send the latest figures to one number now (does not count as the day's send)."""
    now = (now or djtz.now()).astimezone(IST)
    return _send(report, phone, now.date(), compose(now.date(), make_link(now.date()))["params"], "test")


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
        c = compose(now.date(), final=True)
        waiting = [n for n in ("zomato", "swiggy") if not usable(c[n], True)]
        if waiting and now < due + timedelta(minutes=WAIT_MINUTES):
            said.append(f"{report.name}: waiting for {' and '.join(waiting)} figures")
            continue
        if not dry_run:
            c = compose(now.date(), make_link(now.date(), True), True)  # one file for everyone
        for phone in todo:
            if report.sends.filter(day=now.date(), phone=phone, status="failed").count() >= 3:
                continue
            if dry_run:
                said.append(f"{report.name}: would send to {phone}")
                continue
            error = _send(report, phone, now.date(), c["params"], "sent")
            said.append(f"{report.name}: {'FAILED ' + error if error else 'sent to ' + phone}")
    return said
