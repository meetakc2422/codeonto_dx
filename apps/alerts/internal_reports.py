"""The evening sales report sent on WhatsApp, switched on and timed from the Reports control page. Each number is mapped to its brands
(or to every brand) and gets only those: the totals in the message, and a PDF with the overall figures and one row per outlet.

This is "Sales so far today" (the dining slots one is in slot_report.py). The collector's "Zomato today sales" and "Swiggy today sales" tasks read each
platform's dashboard at 19:50 and save every outlet's figures for the day so far in sales_snapshots; at the report's time
(default 20:00) `manage.py send_internal_reports` (cron, every 5 minutes) adds them up over the recipient's brands and WhatsApps
the total to each active recipient, once a day. A total is held back when more than a fifth of its outlets are missing (a login
failed); with fewer missing it goes out and names them. When it is held back, or the reading is not this evening's, the report waits (the collector reads again at 19:58 and 20:15), and 30 minutes after the
time it goes out without that platform's figure and says why. Each platform's figure is its own (Zomato Total sales, Swiggy Net sales), so they are shown apart.
"""

import logging
from collections import Counter
from datetime import date, datetime, time, timedelta

from django.db.models import Count, Max, Sum
from django.utils import timezone as djtz

from apps.outlets.models import Brand, BrandOutlet, Client

from .models import InternalReport, InternalReportRecipient, InternalReportSend, SalesSnapshot
from .notify import IST, _cfg, _whatsapp

log = logging.getLogger(__name__)
SLUG = "daily_sales"
SLOTS_SLUG = "dining_slots"  # slot_report.py composes and sends that one
DEFAULTS = {SLUG: {"name": "Sales so far today", "send_time": time(20, 0)},
            SLOTS_SLUG: {"name": "Dining slots", "send_time": time(12, 0), "send_times": "12:00,15:00,18:00,20:00"}}
WAIT_MINUTES = 30      # how long after the time to wait for a platform's figures
FRESH_FROM = time(19, 0)  # figures read before this are not the evening ones
SAME_READING = timedelta(minutes=60)  # rows older than this against the platform's latest are left over from an earlier reading
USUAL_DAYS = 7            # the outlets read on any of these days are the ones today's reading should have
MISSING_OK = 0.20         # share of them that may be missing, and is named in the message; more means a login failed, and the total is held back
TEMPLATE = "WHATSAPP_TEMPLATE_INTERNAL_SALES"
# approved by Meta on 24 Dec 2026; its text suits clients too (the older internal_sales_report says "Excel" and "internal")
TEMPLATE_DEFAULT = "sales_today_by_brand"


def reports() -> list[InternalReport]:
    """Every report that exists, creating the ones the code knows about (switched off) the first time."""
    for slug, d in DEFAULTS.items():
        InternalReport.objects.get_or_create(slug=slug, defaults=d)
    return list(InternalReport.objects.order_by("id"))


def _clock(at) -> str:
    return f"{at.astimezone(IST):%I:%M %p}".lstrip("0")


def _money(n) -> str:
    n = float(n or 0)
    return f"₹{n / 1e5:.2f} L" if n >= 1e5 else f"₹{n:,.0f}"


def scope_of(person: InternalReportRecipient) -> tuple[int, ...] | None:
    """The brand ids this person gets; None = every brand. An empty tuple (no brand picked) gets nothing.
    A team is looked up at every send, so a client moved to the other team moves to its people too."""
    if person.all_brands:
        return None
    ids = set(person.brands.filter(is_active=True).values_list("id", flat=True))
    return tuple(sorted(ids | team_brands(person.team))) if person.team else tuple(sorted(ids))


def team_brands(team: str) -> set[int]:
    return set(Brand.objects.filter(is_active=True, client__is_active=True, client__is_demo=False, client__team=team).values_list("id", flat=True)) if team else set()


def _in(rows, brands):
    return rows if brands is None else rows.filter(outlet__brand_id__in=brands)


def _reading(day: date, platform: str, brands=None):
    """The day's latest reading of one platform: an outlet whose row is from an earlier reading (its login failed since) is left out.
    Which reading is the latest is judged over every brand, so a brand whose login failed is not shown its old figures as current."""
    rows = SalesSnapshot.objects.filter(day=day, platform=platform, outlet__is_active=True)
    latest = rows.aggregate(t=Max("taken_at"))["t"]
    return _in(rows.filter(taken_at__gte=latest - SAME_READING) if latest else rows, brands)


def _listed(platform: str, brands) -> bool:
    """Whether any of these brands' outlets is on the platform at all (a Swiggy-only brand has no Zomato figure to wait for)."""
    return brands is None or BrandOutlet.objects.filter(brand_id__in=brands, is_active=True, **{f"{platform}__is_active": True}).exists()


def _missing(day: date, platform: str, rows, brands=None) -> tuple[set[int], int]:
    """(ids of the outlets that should be in the reading but aren't, how many should be), going by what was read in the last week."""
    mapped = {"zomato": "outlet__zomato__is_active", "swiggy": "outlet__swiggy__is_active"}[platform]
    usual = set(_in(SalesSnapshot.objects.filter(platform=platform, day__gte=day - timedelta(days=USUAL_DAYS), day__lt=day, outlet__is_active=True,
                                                 **{mapped: True}), brands).values_list("outlet_id", flat=True))
    got = set(rows.values_list("outlet_id", flat=True))
    return usual - got, len(usual | got)


def _outlet_names(ids: set[int], most: int = 6) -> str:
    """"Chelvies Coffee Koramangala, Tulsi Koramangala (3)": brand and area, outlets of one brand in one area counted together."""
    names = Counter(f"{b} {area or name}" for b, area, name in BrandOutlet.objects.filter(id__in=ids).values_list("brand__name", "area", "outlet_name"))
    shown = sorted(names)[:most]
    left = sum(n for name, n in names.items() if name not in shown)
    return ", ".join(f"{name} ({names[name]})" if names[name] > 1 else name for name in shown) + (f" and {left} more" if left else "")


def platform_figures(day: date, platform: str, brands=None) -> dict | None:
    """Totals of the day's latest reading on one platform over these brands' outlets; None when nothing was read."""
    rows = _reading(day, platform, brands)
    t = rows.aggregate(sales=Sum("sales"), orders=Sum("orders"), outlets=Count("id"), cancelled=Sum("cancelled"), loss=Sum("cancelled_loss"))
    if not t["outlets"]:
        return None
    taken = max(rows.values_list("taken_at", flat=True))
    trading = rows.filter(orders__gt=0).count()
    out = {"sales": float(t["sales"] or 0), "orders": int(t["orders"] or 0), "outlets": t["outlets"], "trading": trading, "taken_at": taken}
    gone, out["expected"] = _missing(day, platform, rows, brands)
    out["missing"], out["missing_names"] = len(gone), _outlet_names(gone)
    out["aov"] = out["sales"] / out["orders"] if out["orders"] else 0
    if platform == "zomato":
        out["rejecting"] = rows.filter(rejection_pct__gt=0).count()
    else:
        out["cancelled"], out["loss"] = int(t["cancelled"] or 0), float(t["loss"] or 0)
    return out


def fresh(f: dict | None) -> bool:
    return bool(f) and f["taken_at"].astimezone(IST).time() >= FRESH_FROM


def whole(f: dict | None) -> bool:
    """Enough of the outlets that should be in the reading are."""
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


def _rows(day: date, final: bool = False, brands=None) -> list[dict]:
    """One dict per active outlet that has a reading today: its client, brand, place and each platform's snapshot. A platform whose
    total is held back in the message is left out here too."""
    out = {}
    for p in ("zomato", "swiggy"):
        if not usable(platform_figures(day, p, brands), final):
            continue
        for sn in _reading(day, p, brands).select_related("outlet__brand__client"):
            o = sn.outlet
            row = out.setdefault(o.id, {"client": o.brand.client.name, "brand_id": o.brand_id, "brand": o.brand.name,
                                        "outlet": o.area or o.outlet_name, "city": o.city, "zomato": None, "swiggy": None})
            row[sn.platform] = sn
    return sorted(out.values(), key=lambda r: (r["client"].lower(), r["brand"].lower(), r["city"].lower(), r["outlet"].lower()))


def _sum(snaps, field):
    """None, not 0, when none of them was read."""
    return sum(float(getattr(s, field) or 0) for s in snaps if s) if any(snaps) else None


def _cells(zomato: list, swiggy: list) -> dict:
    """{platform: {sales, orders, aov}} over these snapshots, None where nothing was read."""
    out = {}
    for name, snaps in (("zomato", zomato), ("swiggy", swiggy)):
        sales, orders = _sum(snaps, "sales"), _sum(snaps, "orders")
        out[name] = {"sales": sales, "orders": None if orders is None else int(orders), "aov": sales / orders if orders else None}
    return out


def _names(brands) -> str:
    """"Tandoor", "Tandoor and Biryani House", "Team A", "5 brands"; "" for every brand."""
    if brands is None:
        return ""
    names = list(Brand.objects.filter(id__in=brands).order_by("name").values_list("name", flat=True))
    if len(names) <= 2:
        return " and ".join(names)
    team = next((label for code, label in Client.TEAMS if team_brands(code) == set(brands)), None)
    return team if team else f"{len(names)} brands"


def pdf_data(day: date, brands=None, final: bool = False) -> dict:
    """What the PDF shows: each platform's overall figures, one entry per brand, and that brand's outlets (highest sales first)."""
    rows, by_brand = _rows(day, final, brands), {}
    for r in rows:
        by_brand.setdefault(r["brand_id"], []).append(r)
    sections = []
    for items in by_brand.values():
        outlets = [{"name": ", ".join(x for x in (r["outlet"], r["city"]) if x), **_cells([r["zomato"]], [r["swiggy"]]),
                    "rejected": float(r["zomato"].rejection_pct) if r["zomato"] and r["zomato"].rejection_pct is not None else None,
                    "cancelled": r["swiggy"].cancelled if r["swiggy"] else None} for r in items]
        outlets.sort(key=lambda o: -((o["zomato"]["sales"] or 0) + (o["swiggy"]["sales"] or 0)))
        sections.append({"brand": items[0]["brand"], "client": items[0]["client"], "outlets": outlets,
                         **_cells([r["zomato"] for r in items], [r["swiggy"] for r in items])})
    c = compose(day, final=final, brands=brands)
    overall = []
    for p in ("zomato", "swiggy"):
        f = c[p] if usable(c[p], final) else None
        overall.append({"platform": p, "line": c["lines"][p], "figures": f})
    return {"title": _names(brands) or "All brands", "when": c["when"], "overall": overall, "brands": sections, "note": c["params"][3]}


def make_link(day: date, final: bool = False, brands=None) -> str:
    """Keep these brands' PDF under a 7-day link and return its full address."""
    from apps.metrics.report import keep_shared_pdf

    from .sales_pdf import build_sales_pdf

    d = pdf_data(day, brands, final)
    path = keep_shared_pdf(build_sales_pdf(d), f"{d['title']} - Sales so far today - {day.day} {day:%b %Y}.pdf")["path"]
    return _cfg("SITE_URL", "https://compass.codeonto.com").rstrip("/") + path


def compose(day: date, link: str | None = None, final: bool = False, brands=None) -> dict:
    """The message for these brands. params for the template: [whose and when, Zomato line, Swiggy line, note, PDF link]."""
    figs = {p: platform_figures(day, p, brands) for p in ("zomato", "swiggy")}
    listed = {p: bool(f) or _listed(p, brands) for p, f in figs.items()}
    lines = {p: _line(p, f, final) if listed[p] else "no outlets on this app" for p, f in figs.items()}
    taken = max((f["taken_at"] for f in figs.values() if usable(f, final)), default=None)
    when = f"{day.day} {day:%b}" + (f", {taken.astimezone(IST):%I:%M %p}".replace(" 0", " ").lower() if taken else "")
    notes = ["Zomato Total sales and Swiggy Net sales are each app's own figure for the day so far."]
    for p, f in figs.items():
        if not usable(f, final):
            continue
        if f["missing"]:
            notes.append(f"{p.title()}: {f['missing']} of {f['expected']} outlets could not be read and are not counted: {f['missing_names']}.")
        if not fresh(f):
            notes.append(f"{p.title()} figures are from {f['taken_at'].astimezone(IST):%I:%M %p}, not the evening.".replace(" 0", " "))
    whose = _names(brands)
    params = [f"{whose}, {when}" if whose else when, lines["zomato"], lines["swiggy"], " ".join(notes), link or "(link to the PDF)"]
    preview = f"Sales so far today, {params[0]}.\n\nZomato: {params[1]}\n\nSwiggy: {params[2]}\n\n{params[3]}\n\nBrand-wise and outlet-wise PDF: {params[4]}"
    return {"params": params, "preview": preview, "when": when, "lines": lines, **figs,
            "waiting": [p for p in figs if listed[p] and not usable(figs[p], final)]}


def _send(report: InternalReport, phone: str, day: date, params: list[str], status: str) -> str | None:
    error = _whatsapp(phone, _cfg(TEMPLATE, TEMPLATE_DEFAULT), params)
    InternalReportSend.objects.create(report=report, day=day, phone=phone, status="failed" if error else status,
                                      summary=params[0], error=error or "")
    return error


def message_for(person: InternalReportRecipient, now=None) -> dict | None:
    """The message this person would get from the latest figures, with a working PDF link; None when no brand is picked for them."""
    day, brands = (now or djtz.now()).astimezone(IST).date(), scope_of(person)
    return None if brands == () else compose(day, make_link(day, brands=brands), brands=brands)


def send_test(report: InternalReport, phone: str, now=None) -> str | None:
    """Send the latest figures to one of the report's numbers now (does not count as the day's send)."""
    now = (now or djtz.now()).astimezone(IST)
    c = message_for(report.recipients.get(phone=phone), now)
    return _send(report, phone, now.date(), c["params"], "test") if c else "Pick this number's brands first."


def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    said = []
    for report in reports():
        if report.slug != SLUG or not report.is_active:
            continue
        due = datetime.combine(now.date(), report.send_time, tzinfo=IST)
        if now < due or now >= due + timedelta(hours=3):
            continue
        done = set(report.sends.filter(day=now.date(), status="sent").values_list("phone", flat=True))
        by_brands = {}  # people with the same brands share one PDF
        for r in report.recipients.filter(is_active=True).order_by("id"):
            if r.phone in done or report.sends.filter(day=now.date(), phone=r.phone, status="failed").count() >= 3:
                continue
            by_brands.setdefault(scope_of(r), []).append(r.phone)
        for brands, phones in by_brands.items():
            if brands == ():
                said.append(f"{report.name}: no brands picked for {', '.join(phones)}, nothing sent")
                continue
            whose = f"{report.name} ({_names(brands) or 'all brands'})"
            c = compose(now.date(), final=True, brands=brands)
            if c["waiting"] and now < due + timedelta(minutes=WAIT_MINUTES):
                said.append(f"{whose}: waiting for {' and '.join(c['waiting'])} figures")
                continue
            if dry_run:
                said += [f"{whose}: would send to {phone}" for phone in phones]
                continue
            c = compose(now.date(), make_link(now.date(), True, brands), True, brands)
            for phone in phones:
                error = _send(report, phone, now.date(), c["params"], "sent")
                said.append(f"{whose}: {'FAILED ' + error if error else 'sent to ' + phone}")
    return said
