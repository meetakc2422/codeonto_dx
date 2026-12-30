"""What a menu check found, as one WhatsApp message per team number (Menu & Discounts, Team alerts) with a PDF of every dish.

The collector's "menu check" tasks read the picked outlets' menus at 8 am and 8 pm and save what was lost in menu_changes; it still
sends the email. `manage.py send_internal_reports` (cron, every 5 minutes) calls run(): once a check has been over for a while, each
number gets the losses of its own team or brands, one message per app, worst outlets first. Price moves are only shown on the site."""

import io
import logging
from collections import Counter
from datetime import timedelta
from xml.sax.saxutils import escape

from django.db.models import Max
from django.utils import timezone as djtz
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle

from apps.competition.models import MenuChange, MenuNote, OutletMenu, TeamNumber
from apps.metrics.report_pdf import F, FB, FS

from . import internal_reports as ir
from .models import MenuAlertSend
from .notify import IST, _cfg, _whatsapp
from .review_pdf import BAD, INK, PANEL, RULE, SOFT, _p
from .sales_pdf import MARGIN, W, _footer

log = logging.getLogger(__name__)
TEMPLATE, TEMPLATE_DEFAULT = "WHATSAPP_TEMPLATE_MENU_CHECK", "menu_check_update"
KINDS = {"gone": ("dish not showing", "dishes not showing"), "photo": ("photo removed", "photos removed"),
         "desc": ("description removed", "descriptions removed"), "addon": ("dish without its add-ons", "dishes without their add-ons")}
HEADS = {"gone": "Not showing", "photo": "Photo removed", "desc": "Description removed", "addon": "Add-ons removed"}
SETTLED = timedelta(minutes=14)  # the collector reads doubtful outlets again after 10 minutes, so a check is over when no menu was read for longer
STALE = timedelta(hours=2)       # a check that ended before this is old news: nothing is sent about it
CHECK_SPAN = timedelta(hours=3)  # how far before its last reading a check can have begun
BIG_DISHES, BIG_SHARE = 10, 0.25  # this many dishes gone, and this much of the menu: one menu problem rather than many small ones
MAX_TRIES = 3


def scope_of(n: TeamNumber) -> tuple[int, ...] | None:
    """The brand ids this number hears about: the ones picked plus its team's as they are now. None = every brand."""
    if n.all_brands:
        return None
    return tuple(sorted(set(n.brands.values_list("id", flat=True)) | ir.team_brands(n.team)))


def _changes(platform: str, since, now):
    """The open losses found since then, without the dishes staff asked not to hear about yet."""
    rows = MenuChange.objects.filter(platform=platform, kind__in=KINDS, fixed_at__isnull=True, seen_at__gte=since, seen_at__lte=now, outlet__is_active=True,
                                     outlet__brand__is_active=True, outlet__brand__client__is_active=True, outlet__brand__client__is_demo=False)
    quiet = set(MenuNote.objects.filter(platform=platform, quiet_until__gt=now.astimezone(IST).date()).values_list("outlet_id", "dish"))
    return [c for c in rows.defer("photo").select_related("outlet__brand").order_by("dish", "id") if (c.outlet_id, c.dish) not in quiet]


def _count(kind: str, n: int) -> str:
    return f"{n} {KINDS[kind][n != 1]}"


def _said(counts: Counter) -> str:
    return ", ".join(_count(k, counts[k]) for k in KINDS if counts[k])


def summary(platform: str, changes: list, brands, at) -> dict | None:
    """The outlets of these brands that lost something, worst first; None when none did. at: when the check ended."""
    by_outlet = {}
    for c in changes:
        if brands is None or c.outlet.brand_id in brands:
            by_outlet.setdefault(c.outlet_id, []).append(c)
    if not by_outlet:
        return None
    left = {}  # dishes still on each menu; one that has just gone is kept in the saved menu as pending
    for outlet_id, items in OutletMenu.objects.filter(platform=platform, outlet_id__in=by_outlet).values_list("outlet_id", "items"):
        left[outlet_id] = sum(1 for i in (items or {}).values() if "gone" not in (i.get("pending") or {}))
    outlets = []
    for outlet_id, items in by_outlet.items():
        o, counts = items[0].outlet, Counter(c.kind for c in items)
        gone = counts["gone"]
        outlets.append({"brand": o.brand.name, "res_id": (o.swiggy_id if platform == "swiggy" else o.zomato_id) or "", "name": ", ".join(x for x in (o.area or o.outlet_name, o.city) if x), "counts": counts,
                        "big": gone >= BIG_DISHES and gone >= BIG_SHARE * (gone + left.get(outlet_id, 0)),
                        "dishes": {k: [c.dish for c in items if c.kind == k] for k in KINDS if counts[k]}})
    outlets.sort(key=lambda o: (not o["big"], -sum(o["counts"].values()), o["brand"], o["name"]))
    at = at.astimezone(IST)
    return {"platform": platform, "title": ir._names(brands) or "All brands", "when": f"{at.day} {at:%b}, " + f"{at:%I:%M %p}".lstrip("0").lower(),
            "outlets": outlets, "counts": sum((o["counts"] for o in outlets), Counter())}


def params(d: dict, link: str) -> list[str]:
    """The template's variables: whose and when, how much, what, the three worst outlets, the PDF."""
    outlets, total = d["outlets"], sum(d["counts"].values())
    same = Counter((o["brand"], o["name"]) for o in outlets)  # two outlets of a brand in one area are told apart by their id
    label = lambda o: f"{o['brand']}, {o['name']}" + (f" (ID {o['res_id']})" if same[(o["brand"], o["name"])] > 1 and o["res_id"] else "")
    lines = [f"{label(o)}: {_said(o['counts'])}{' (a large part of the menu is missing)' if o['big'] else ''}" for o in outlets[:3]]
    if len(outlets) > 3:
        n = len(outlets) - 3
        lines[2] += f", and {n} more outlet{'' if n == 1 else 's'} in the PDF"
    lines += ["No other outlet is affected", "Dishes marked Don't alert are not counted"][:3 - len(lines)]
    return [f"{d['title']}, {d['when']}", f"{d['platform'].title()}, {total} problem{'' if total == 1 else 's'} at {len(outlets)} outlet{'' if len(outlets) == 1 else 's'}",
            _said(d["counts"]), *lines, link]


def build_pdf(d: dict) -> bytes:
    figs = [66, 62, 72, 62]
    data = [["Outlet", *(_p(HEADS[k], 7.5, FS, color=SOFT, alignment=2) for k in KINDS)]]
    for o in d["outlets"]:
        name = f'<font name="{FB}">{escape(o["brand"])}</font> · {escape(o["name"])} <font size="7.5" color="#6B7280">{o["res_id"]}</font>' + (f'<br/><font size="7.5" color="#{BAD.hexval()[2:]}">A large part of the menu is missing</font>' if o["big"] else "")
        data.append([_p(name, 9, lead=11.5), *(str(o["counts"][k]) if o["counts"][k] else "–" for k in KINDS)])
    data.append(["Total", *(str(d["counts"][k]) if d["counts"][k] else "–" for k in KINDS)])
    table = Table(data, colWidths=[W - sum(figs), *figs], repeatRows=1, style=TableStyle([
        ("FONT", (0, 0), (-1, -1), F, 9), ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("FONT", (0, 0), (0, 0), FS, 7.5), ("TEXTCOLOR", (0, 0), (0, 0), SOFT),
        ("BACKGROUND", (0, 0), (-1, 0), PANEL), ("LINEBELOW", (0, 0), (-1, -2), 0.5, RULE), ("FONT", (0, -1), (-1, -1), FB, 9), ("BACKGROUND", (0, -1), (-1, -1), PANEL)]))
    total, n = sum(d["counts"].values()), len(d["outlets"])
    app = d["platform"].title()
    story = [_p(f'<font name="{FB}">SocialSpork</font> <font color="#6B7280">· {app} menu check · {escape(d["when"])}</font>', 9.5), Spacer(1, 8),
             _p(escape(d["title"]), 19, FB, lead=23), Spacer(1, 4), _p(f"{total} problem{'' if total == 1 else 's'} at {n} outlet{'' if n == 1 else 's'}, worst first", 10, color=SOFT),
             Spacer(1, 10), table, Spacer(1, 8),
             _p(f"What {app} customers could see before and can't now. A dish is listed as not showing after it has been missing for about a day.", 8, color=SOFT)]
    for o in d["outlets"]:
        story += [Spacer(1, 16), _p(f'<font name="{FB}">{escape(o["brand"])}</font> · {escape(o["name"])} <font size="8.5" color="#6B7280">{o["res_id"]}</font>', 12, spaceAfter=3, keepWithNext=1)]
        for kind, dishes in o["dishes"].items():
            half = (len(dishes) + 1) // 2  # two columns, read down
            cells = [[_p(escape(x), 8.5, lead=10.5) for x in (dishes[i], dishes[half + i] if half + i < len(dishes) else "")] for i in range(half)]
            story += [_p(f"{HEADS[kind]} ({len(dishes)})", 9, FS, color=BAD, spaceBefore=5, spaceAfter=2, keepWithNext=1),
                      Table(cells, colWidths=[W / 2, W / 2], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                                                                               ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                                                               ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE)]))]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN - 6, rightMargin=MARGIN - 6, topMargin=22, bottomMargin=30,
                      title=f"{d['title']}: {app} menu check").build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out.getvalue()


def _link(d: dict) -> str:
    from apps.metrics.report import keep_shared_pdf

    path = keep_shared_pdf(build_pdf(d), f"{d['title']} - {d['platform'].title()} menu check - {d['when'].split(',')[0]}.pdf")["path"]
    return _cfg("SITE_URL", "https://app.socialspork.com").rstrip("/") + path


def _send(phone: str, p: list[str], app: str) -> str | None:
    error = _whatsapp(phone, _cfg(TEMPLATE, TEMPLATE_DEFAULT), p)
    if error and "132001" in error:  # Meta has not approved our template yet: the general alert one carries the same summary
        details = f"{p[2]}. Most affected: {p[3]} | {p[4]} | {p[5]}"
        details = details if len(details) <= 600 else details[:599] + "…"
        error = _whatsapp(phone, _cfg("WHATSAPP_TEMPLATE_GENERIC", "restaurant_offline_alert"),
                          [f"Menu check: {p[1]}", p[0].rsplit(", ", 2)[0], ", ".join(p[0].rsplit(", ", 2)[1:]), app, f"{details}. Full list (PDF): {p[6]}"])
    return error


def send_test(phone: str, now=None) -> str | None:
    """The last day's losses to one saved number now, one message per app. The next check's message still comes."""
    now, sent = now or djtz.now(), 0
    n = TeamNumber.objects.get(phone=phone)
    for platform in ("zomato", "swiggy"):
        d = summary(platform, _changes(platform, now - timedelta(hours=24), now), scope_of(n), now)
        if d:
            error = _send(phone, params(d, _link(d)), platform.title())
            if error:
                return error
            sent += 1
    return None if sent else "Nothing was lost on the menus of this number's brands in the last 24 hours, so there is nothing to send."


def run(now=None, dry_run: bool = False) -> list[str]:
    now, said = now or djtz.now(), []
    for platform in ("zomato", "swiggy"):
        ended = OutletMenu.objects.filter(platform=platform).aggregate(t=Max("checked_at"))["t"]
        if not ended or not SETTLED <= now - ended <= STALE:
            continue
        changes = _changes(platform, ended - CHECK_SPAN, now)
        if not changes:
            continue
        upto, app, groups = max(c.id for c in changes), platform.title(), {}
        for n in TeamNumber.objects.prefetch_related("brands"):
            sends = MenuAlertSend.objects.filter(phone=n.phone, platform=platform)
            told = sends.filter(status="sent").aggregate(x=Max("upto"))["x"] or 0
            if told < upto and sends.filter(status="failed", upto=upto).count() < MAX_TRIES:
                groups.setdefault((scope_of(n), told), []).append(n.phone)  # the same brands and news share one PDF
        for (brands, told), phones in groups.items():
            d = summary(platform, [c for c in changes if c.id > told], brands, ended)
            if not d:
                continue
            whose = f"{app} menu check ({d['title']})"
            if dry_run:
                said += [f"{whose}: would send to {phone}" for phone in phones]
                continue
            p = params(d, _link(d))
            for phone in phones:
                error = _send(phone, p, app)
                MenuAlertSend.objects.create(phone=phone, platform=platform, upto=upto, status="failed" if error else "sent", summary=f"{p[0]}: {p[1]}", error=error or "")
                said.append(f"{whose}: {'FAILED ' + error if error else 'sent to ' + phone}")
    return said
