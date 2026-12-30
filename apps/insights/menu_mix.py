"""Menu mix: what each menu item sells, per delivery app, for a brand's chosen outlets and dates. The Performance tab, its Excel and the
client report's Excel all use `build`, so they can never disagree.

Zomato: its item sales report (item_sales_daily), with category and item price. Swiggy: the items of its delivered orders (order_lines);
an exact item price is only known for orders of a single item, so no ₹ is shown for Swiggy. An item is matched by name across outlets,
never across the two apps. Complaints, refunds and "needs action" belong to the item scorecard and are left out: clients see this one.

    GET /brands/<id>/menu-mix?start=&end=&outlet_id=&platform=  -> JSON        /menu-mix/xlsx -> .xlsx
"""

import io
from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Count, F, Sum
from django.http import HttpResponse
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.metrics.api import _filters, _range
from apps.metrics.models import MetricDaily
from apps.metrics.report import _ranges
from apps.orders.models import OrderLine
from apps.outlets.access import get_brand, in_scope

from .api import _norm
from .models import ItemSalesDaily

APPS = (("zomato", "Zomato"), ("swiggy", "Swiggy"))
NOTES = {"zomato": "Item sales are the units sold × the item price in Zomato's item report, so they can differ from the Sales figure.",
         "swiggy": "Delivered orders only. Swiggy does not give an exact price for every item, so units and orders are shown, not sales."}


def is_open(user, client) -> bool:
    """Open to whoever can open Sales, unless staff switched Menu mix off for the client."""
    from apps.billing.access import page_hidden, unlocked
    from apps.outlets.access import is_staff

    return is_staff(user) or (unlocked(client, "marketplace_sales") and not page_hidden(client, "menu_mix"))


def _rows(app: str, ids: list, start: date, end: date) -> list[tuple]:
    """(outlet id, item, category, units, orders, sales or None) for the period."""
    if app == "zomato":
        q = (ItemSalesDaily.objects.filter(outlet_id__in=ids, platform_id="zomato", day__range=(start, end))
             .values("outlet_id", "item_name", "category").annotate(u=Sum("quantity"), n=Sum("orders"), v=Sum(F("quantity") * F("unit_price"))))
        return [(r["outlet_id"], r["item_name"], r["category"] or "", float(r["u"] or 0), r["n"] or 0, None if r["v"] is None else float(r["v"])) for r in q]
    q = (OrderLine.objects.filter(outlet_id__in=ids, platform_id="swiggy", order_date__range=(start, end), status__iexact="delivered")
         .values("outlet_id", "item_name").annotate(u=Sum("quantity"), n=Count("order_id", distinct=True)))
    return [(r["outlet_id"], r["item_name"], "", float(r["u"] or 0), r["n"], None) for r in q]


def _add_up(rows: list[tuple]) -> dict:
    """The rows as one list of items, best sellers first, each with its share of all units (and of all item sales)."""
    items = {}
    for oid, name, category, units, orders, sales in rows:
        if units <= 0:
            continue
        x = items.setdefault(_norm(name), {"names": defaultdict(float), "cats": defaultdict(float), "outlets": set(), "units": 0.0, "orders": 0, "sales": None})
        x["names"][name.strip()] += units
        if category:
            x["cats"][category] += units
        x["outlets"].add(oid)
        x["units"] += units
        x["orders"] += orders
        if sales is not None:
            x["sales"] = (x["sales"] or 0) + sales
    units = sum(x["units"] for x in items.values())
    priced = [x["sales"] for x in items.values() if x["sales"] is not None]
    sales = sum(priced) if priced else None
    most = lambda d: max(d, key=d.get) if d else ""  # the spelling and the category that sold most
    out = [{"name": most(x["names"]), "category": most(x["cats"]), "outlets": len(x["outlets"]), "units": round(x["units"]), "units_pct": round(100 * x["units"] / units, 2),
            "orders": x["orders"], "sales": None if x["sales"] is None else round(x["sales"]),
            "sales_pct": round(100 * x["sales"] / sales, 2) if sales and x["sales"] is not None else None} for x in items.values()]
    out.sort(key=lambda r: (-r["units"], -(r["sales"] or 0), r["name"]))
    return {"items": out, "units": round(units), "sales": None if sales is None else round(sales)}


def _missing(app: str, ids: list, names: dict, start: date, end: date) -> dict:
    """Days whose items are not in our data: `days` for every outlet, `outlets` where the app reported orders that day but no items came.
    An outlet that simply sold nothing is not a gap."""
    model, day = (ItemSalesDaily, "day") if app == "zomato" else (OrderLine, "order_date")
    have = set(model.objects.filter(outlet_id__in=ids, platform_id=app, **{f"{day}__range": (start, end)}).values_list("outlet_id", day).distinct())
    sold = {d for _, d in have}
    whole = [d for d in (start + timedelta(days=i) for i in range((end - start).days + 1)) if d not in sold]
    part = defaultdict(list)
    for oid, d in (MetricDaily.objects.filter(outlet_id__in=ids, platform_id=app, kpi__code="delivered_orders", metric_date__range=(start, end), value__gt=0)
                   .order_by("metric_date").values_list("outlet_id", "metric_date")):
        if d in sold and (oid, d) not in have:
            part[oid].append(d)
    return {"days": len(whole), "ranges": _ranges(whole) if whole else [],
            "outlets": sorted(({"name": names[o], "days": len(ds), "ranges": _ranges(ds)} for o, ds in part.items()), key=lambda g: (-g["days"], g["name"]))}


def build(request, brand, by_outlet: bool = False) -> dict:
    start, end = _range(request)
    f = _filters(request)
    last = min(end, date.today() - timedelta(days=1))  # today's items come tomorrow
    out = {"brand": brand.name, "start": start, "end": last, "today_left_out": end > last, "apps": []}
    if last < start:
        return out
    outlets = {o.id: o for o in in_scope(brand.outlets.filter(is_active=True).select_related("zomato"), request.user, "id")}
    if f["outlet_id"]:
        outlets = {k: v for k, v in outlets.items() if k in set(f["outlet_id"])}
    names = {k: (f"{o.outlet_name} · {o.area}" if o.area and o.area.lower() not in o.outlet_name.lower() else o.outlet_name) for k, o in outlets.items()}
    for app, title in APPS:
        if f["platform"] and f["platform"] != app:
            continue
        ids = [k for k, o in outlets.items() if (o.zomato_id and not o.zomato.is_dining if app == "zomato" else o.swiggy_id)]
        if not ids:
            continue
        rows = _rows(app, ids, start, last)
        a = {"code": app, "name": title, **_add_up(rows), "outlet_count": len(ids), "note": NOTES[app], "missing": _missing(app, ids, names, start, last)}
        if by_outlet:
            mine = defaultdict(list)
            for r in rows:
                mine[r[0]].append(r)
            a["by_outlet"] = [{"name": names[o], **_add_up(mine[o])} for o in sorted(mine, key=lambda o: names[o])]
        out["apps"].append(a)
    return out


def missing_text(a: dict) -> str:
    """The gaps in one plain sentence, or "" when there are none."""
    m, parts = a["missing"], []
    if m["days"]:
        parts.append(f"No {a['name']} item data for {', '.join(m['ranges'])}.")
    if m["outlets"]:
        parts.append("Some days are missing for " + "; ".join(f"{g['name']} ({', '.join(g['ranges'])})" for g in m["outlets"]) + ".")
    return " ".join(parts) + " These days are not in the figures." if parts else ""


def add_sheets(wb, mix: dict) -> None:
    """A sheet per app with every item, and one with the same split outlet by outlet."""
    from openpyxl.styles import Alignment, Border, Font
    from openpyxl.utils import get_column_letter

    from apps.metrics.report_xlsx import BAND, CUR, FONT, GREY, NAVY, RED, _fill, _head, thin

    small = lambda color=GREY: Font(name=FONT, size=9, color=color)

    def table(ws, top, cols, rows, total=None):
        for i, (h, w, _) in enumerate(cols, 1):
            _head(ws.cell(row=top, column=i), h, "left" if cols[i - 1][2] is None else "right")
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.row_dimensions[top].height = 30
        for n, vals in enumerate([*rows, *([total] if total else [])]):
            last = total is not None and n == len(rows)
            for i, v in enumerate(vals, 1):
                c = ws.cell(row=top + 1 + n, column=i, value=v)
                if isinstance(v, str):
                    c.data_type = "s"  # an item name starting with "=" is text, not a formula
                c.font, c.border = Font(name=FONT, size=10, bold=last), Border(bottom=thin)
                if cols[i - 1][2]:
                    c.number_format, c.alignment = cols[i - 1][2], Alignment(horizontal="right")
                if last or n % 2:
                    c.fill = _fill("E7ECF4" if last else BAND)
        ws.freeze_panes = ws.cell(row=top + 1, column=1)
        ws.auto_filter.ref = f"A{top}:{get_column_letter(len(cols))}{top + max(len(rows), 1)}"
        ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    def sheet(title, heading, lines):
        ws = wb.create_sheet(title)
        ws.sheet_view.showGridLines = False
        ws["A1"].value, ws["A1"].font = heading, Font(name=FONT, bold=True, size=14, color=NAVY)
        nice = lambda d: f"{d.day} {d:%b %Y}"
        for i, (text, color) in enumerate([(f"{mix['brand']}  |  {nice(mix['start'])} to {nice(mix['end'])}", GREY), *lines], 2):
            ws.cell(row=i, column=1, value=text).font = small(color)
        return ws, len(lines) + 4

    pct, num = '0.0"%"', "#,##0"
    for a in mix["apps"]:
        gap, zomato = missing_text(a), a["code"] == "zomato"
        ws, top = sheet(f"Menu mix {a['name']}", f"Menu mix: {a['name']}", [(a["note"], GREY)] + ([(gap, RED)] if gap else []))
        cols = [("Item", 42, None)] + ([("Category", 26, None)] if zomato else []) + [("Outlets selling it", 11, num), ("Units sold", 12, num), ("Share of units", 11, pct), ("Orders with this item", 13, num)]
        cols += [("Item sales", 14, CUR), ("Share of item sales", 12, pct)] if zomato else []
        line = lambda x: [x["name"]] + ([x["category"]] if zomato else []) + [x["outlets"], x["units"], x["units_pct"], x["orders"]] + ([x["sales"], x["sales_pct"]] if zomato else [])
        total = ["Total"] + ([""] if zomato else []) + [None, a["units"], 100, None] + ([a["sales"], 100 if a["sales"] else None] if zomato else [])
        table(ws, top, cols, [line(x) for x in a["items"]], total if a["items"] else None)
    split = [(o["name"], a["name"], x["name"], x["category"], x["units"], x["units_pct"], x["orders"], x["sales"], x["sales_pct"])
             for a in mix["apps"] for o in a.get("by_outlet", []) for x in o["items"]]
    if split and len({r[0] for r in split}) > 1:
        gaps = [(t, RED) for t in map(missing_text, mix["apps"]) if t]
        ws, top = sheet("Menu mix by outlet", "Menu mix by outlet", [("Shares are of that outlet's own units and item sales on that app. Filter by outlet or app with the arrows in the header.", GREY), *gaps])
        table(ws, top, [("Outlet", 34, None), ("App", 9, None), ("Item", 42, None), ("Category", 26, None), ("Units sold", 12, num), ("Share of outlet's units", 12, pct),
                        ("Orders with this item", 13, num), ("Item sales (Zomato)", 14, CUR), ("Share of outlet's item sales", 14, pct)], split)


def _open_brand(request, brand_id):
    from rest_framework.exceptions import PermissionDenied

    from apps.billing.access import require_module, require_page

    brand = get_brand(request.user, brand_id)
    require_page(request.user, brand.client, "menu_mix")
    require_module(request.user, brand, "marketplace_sales")
    if not is_open(request.user, brand.client):
        raise PermissionDenied
    return brand


@api_view(["GET"])
def menu_mix(request, brand_id):
    brand = _open_brand(request, brand_id)
    try:
        mix = build(request, brand)
    except ValueError:
        return Response({"detail": "Dates must look like 2026-11-20"}, status=400)
    for a in mix["apps"]:
        a["missing_text"] = missing_text(a)
    return Response(mix)


@api_view(["GET"])
def menu_mix_xlsx(request, brand_id):
    from openpyxl import Workbook

    brand = _open_brand(request, brand_id)
    try:
        mix = build(request, brand, by_outlet=True)
    except ValueError:
        return Response({"detail": "Dates must look like 2026-11-20"}, status=400)
    if not any(a["items"] for a in mix["apps"]):
        return Response({"detail": "There is no item data for these dates."}, status=400)
    wb = Workbook()
    wb.remove(wb.active)
    add_sheets(wb, mix)
    wb.properties.title, wb.properties.creator = f"{brand.name} menu mix", "SocialSpork"
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="menu_mix_{mix["start"]}_to_{mix["end"]}.xlsx"'
    return resp
