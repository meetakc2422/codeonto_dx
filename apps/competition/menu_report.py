"""The Menu & Discounts report as something to send: an Excel file kept behind a long random link (no login, 7 days) plus a short
message, so staff can pass it to anyone by WhatsApp or mail.

POST /api/staff/menu-report/share  ->  {"path": "/r/<code>", "expires_days": 7, "text": "<the summary>"}
"""

import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.consult.models import ZomatoMenuScore
from apps.metrics.models import MetricDaily
from apps.metrics.report import keep_shared_pdf
from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff

from .menu_changes_api import _overview, gaps
from .models import MenuChange, MenuWatch, OutletMenu

LOST = {"photo": "Photo removed", "desc": "Description removed", "addon": "Add-ons removed", "gone": "Dish not showing", "price": "Price changed"}
APP = {"zomato": "Zomato", "swiggy": "Swiggy"}


def _sheet(wb, title, head, rows, widths):
    ws = wb.create_sheet(title)
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def _scores(outlet_ids) -> dict:
    """{(outlet id, app): (score, what top restaurants nearby score or None, the day it is from)}: Zomato's own score where the collector has
    it, else the figure in the daily business report; Swiggy's from its business report (the latest day each outlet has)."""
    out = {}
    for m in ZomatoMenuScore.objects.filter(outlet_id__in=outlet_ids).order_by("-day"):
        out.setdefault((m.outlet_id, "zomato"), (m.score, m.area_top, m.day))
    for outlet_id, platform, day, value in (MetricDaily.objects.filter(outlet_id__in=outlet_ids, kpi__code="menu_score", platform_id__in=("zomato", "swiggy"))
                                            .order_by("-metric_date").values_list("outlet_id", "platform_id", "metric_date", "value")):
        out.setdefault((outlet_id, platform), (round(float(value)) if value is not None else None, None, day))
    return out


def build() -> tuple[bytes, str]:
    """(the Excel file, the summary text) for every watched outlet as the last menu check left it."""
    d = _overview()
    outlets = {o["id"]: o for o in d["outlets"]}
    names = {o.id: o for o in BrandOutlet.objects.filter(id__in=outlets).select_related("brand__client")}
    wb = Workbook()
    wb.remove(wb.active)
    red = lambda o: o["no_photo"] or o["no_desc"] or o["changes"]
    ordered = sorted(outlets.values(), key=lambda o: (not red(o), o["brand"], o["name"]))
    scores = _scores(list(outlets))
    rows = []
    for o in ordered:
        row = [names[o["id"]].brand.client.name, o["brand"], o["name"]]
        for app in ("zomato", "swiggy"):
            sc = scores.get((o["id"], app))
            a = o["apps"].get(app)
            row += [sc[0] if sc else None, sc[1] if sc else None, a["no_photo"] if a else None, a["no_desc"] if a else None, a["changes"] if a else None]
        rows.append(row + ["Needs attention" if red(o) else "All good", o["checked_at"].replace(tzinfo=None) if o["checked_at"] else None])
    _sheet(wb, "Outlets", ["Client", "Brand", "Outlet",
                           "Zomato menu score", "Zomato: top nearby", "Zomato: no photo", "Zomato: no description", "Zomato: changes",
                           "Swiggy menu score", "Swiggy: top nearby", "Swiggy: no photo", "Swiggy: no description", "Swiggy: changes",
                           "Status", "Last checked"], rows, (24, 24, 34, 11, 11, 11, 13, 11, 11, 11, 11, 13, 11, 16, 18))
    dishes = []
    for m in OutletMenu.objects.filter(outlet_id__in=outlets).order_by("platform"):
        o = outlets[m.outlet_id]
        dishes += [[o["brand"], o["name"], APP.get(m.platform, m.platform), x["name"], "Missing" if x["photo"] else "Yes", "Missing" if x["desc"] else "Yes"] for x in gaps(m.items)]
    dishes.sort(key=lambda r: (r[0], r[1], r[2], r[4] != "Missing", r[3]))
    _sheet(wb, "Dishes to fix", ["Brand", "Outlet", "App", "Dish", "Photo", "Description"], dishes, (24, 34, 10, 40, 10, 12))
    changes = [[outlets[c.outlet_id]["brand"], outlets[c.outlet_id]["name"], APP.get(c.platform, c.platform), c.dish, LOST.get(c.kind, c.kind),
                c.old if c.kind in ("price", "desc") else "", c.new if c.kind == "price" else "", c.seen_at.replace(tzinfo=None)]
               for c in MenuChange.objects.filter(fixed_at__isnull=True, outlet_id__in=outlets).defer("photo").order_by("-seen_at")]
    _sheet(wb, "Open changes", ["Brand", "Outlet", "App", "Dish", "What happened", "Before", "Now", "Seen"], changes, (24, 34, 10, 40, 20, 40, 14, 18))
    buf = io.BytesIO()
    wb.save(buf)

    bad = [o for o in ordered if red(o)]
    when = timezone.localtime(d["last_check"]).strftime("%d %b, %I:%M %p").lstrip("0") if d["last_check"] else "not yet"
    lines = [f"Menu check, {when}", f"{len(bad)} of {len(outlets)} outlets need attention"]
    by_brand, zomato = {}, {}
    for o in bad:
        by_brand[o["brand"]] = by_brand.get(o["brand"], 0) + 1
    for o in outlets.values():  # Zomato menu score, averaged over the brand's watched outlets that have one
        if (o["id"], "zomato") in scores:
            zomato.setdefault(o["brand"], []).append(scores[(o["id"], "zomato")][0])
    top = sorted(by_brand.items(), key=lambda kv: -kv[1])
    lines += [f"• {brand}: {n}" + (f" · Zomato score {round(sum(zomato[brand]) / len(zomato[brand]))}" if zomato.get(brand) else "") for brand, n in top[:5]]
    if len(top) > 5:
        lines.append(f"+ {len(top) - 5} more brands")
    return buf.getvalue(), "\n".join(lines)


@api_view(["POST"])
@permission_classes([IsStaff])
def share(request):
    if not MenuWatch.objects.exists():
        return Response({"detail": "No restaurant is being watched yet. Choose restaurants first."}, status=400)
    data, text = build()
    shared = keep_shared_pdf(data, f"Menu check {timezone.localdate():%d %b %Y}.xlsx", ext="xlsx")
    return Response({**shared, "text": text})
