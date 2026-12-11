"""The payout statement of COCO outlets beside that of FOCO outlets, line by line, across a client's brands.

Each side is the Reconciliation page's combined statement (apps/payouts/api._combine) of that side's payouts, so the
amounts match it. Zomato and Swiggy lay statements out differently, so each platform is compared on its own.
Per outlet divides by the outlets that have payouts on that platform; % is of that side's net order value.
"""

import io
from decimal import Decimal

from django.http import HttpResponse
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.billing.access import require_page, unlocked
from apps.payouts.api import _combine, _net_order_base
from apps.payouts.models import PayoutCycle

from . import access
from .models import BrandOutlet
from .ownership_api import read_query

SIDES = (BrandOutlet.COCO, BrandOutlet.FOCO)


def _breakup(request, client_id):
    """(client, start, end, [per platform: {platform, sides: {coco, foco}, rows}]). ?brand= narrows to one brand."""
    client = access.get_client(request.user, client_id)
    require_page(request.user, client, "ownership")
    if not access.is_staff(request.user) and not unlocked(client, "reconciliation"):
        raise PermissionDenied("Your plan doesn't include this. Contact Codeonto to upgrade.")
    start, end, platforms = read_query(request)
    outlets = access.in_scope(BrandOutlet.objects.filter(brand__client=client, brand__is_active=True, is_active=True),
                              request.user, "id")
    brand = request.query_params.get("brand", "")
    if brand.isdigit():
        outlets = outlets.filter(brand_id=int(brand))
    combined = {}
    for side in SIDES:
        cycles = PayoutCycle.objects.filter(outlet__in=outlets.filter(ownership=side), platform_id__in=platforms,
                                            end_date__range=(start, end))
        combined[side] = {p["platform"]: p for p in _combine(cycles.iterator(), exact=True)}
    return client, start, end, [_compare(p, {s: combined[s].get(p) for s in SIDES})
                                for p in sorted(set(combined["coco"]) | set(combined["foco"]))]


def _compare(platform: str, sides: dict) -> dict:
    # every section and line either side has, in statement order
    layout: dict = {}
    for p in filter(None, sides.values()):
        for sec in p["sections"]:
            entry = layout.setdefault(sec["id"], {"label": sec["label"], "items": {}})
            entry["items"].update(dict.fromkeys(i["label"] for i in sec["items"]))
    bases = {s: _net_order_base(p["sections"]) if p else None for s, p in sides.items()}
    values = {s: {sec["id"]: (sec["value"], {i["label"]: i["value"] for i in sec["items"]}) for sec in p["sections"]} if p else {}
              for s, p in sides.items()}

    def cell(side, amount):
        p = sides[side]
        if not p:  # no payouts at all is unknown, not zero
            return None
        base = bases[side]
        return {"amount": float(amount), "per_outlet": round(float(amount) / p["outlets"], 2),
                "pct": round(abs(float(amount)) / base * 100, 2) if base else None}

    def row(label, level, amounts):
        return {"label": label, "level": level, **{s: cell(s, amounts(s)) for s in SIDES}}

    zero = (Decimal(0), {})
    rows = []
    for key, sec in layout.items():
        rows.append(row(sec["label"], 0, lambda s: values[s].get(key, zero)[0]))
        rows += [row(item, 1, lambda s: values[s].get(key, zero)[1].get(item, 0)) for item in sec["items"]]
    for label, field in (("Net payout", "net_payout"), ("of which paid", "paid"), ("of which to be paid", "to_be_paid")):
        rows.append(row(label, 0 if field == "net_payout" else 1, lambda s: sides[s][field] if sides[s] else 0))
    return {"platform": platform, "rows": rows,
            "sides": {s: {k: p[k] for k in ("outlets", "payouts", "orders")} if p else None for s, p in sides.items()}}


@api_view(["GET"])
def ownership_payouts(request, client_id):
    _, start, end, platforms = _breakup(request, client_id)
    return Response({"start": start, "end": end, "platforms": platforms})


@api_view(["GET"])
def ownership_payouts_xlsx(request, client_id):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    client, start, end, platforms = _breakup(request, client_id)
    wb = Workbook()
    ws = wb.active
    bold, fill = Font(bold=True), PatternFill("solid", fgColor="E8EEF6")
    for n, p in enumerate(platforms):
        ws = ws if n == 0 else wb.create_sheet()
        ws.title = p["platform"].capitalize()
        ws.append([f"{client.name} · {ws.title} payouts, COCO against FOCO · {start} to {end}"])
        ws.append([" · ".join(f"{s.upper()}: {d['outlets']} outlets, {d['payouts']} payouts, {d['orders']} orders" if d
                              else f"{s.upper()}: no payouts" for s, d in p["sides"].items())])
        ws.append(["Line", "COCO amount", "COCO per outlet", "COCO % of net order value",
                   "FOCO amount", "FOCO per outlet", "FOCO % of net order value"])
        for cell in ws[ws.max_row]:
            cell.font, cell.fill = bold, fill
        for r in p["rows"]:
            line = ["    " * r["level"] + r["label"]]
            for side in SIDES:
                c = r[side]
                line += [c["amount"], c["per_outlet"], None if c["pct"] is None else c["pct"] / 100] if c else [None] * 3
            ws.append(line)
            if r["level"] == 0:
                ws.cell(ws.max_row, 1).font = bold
            for col in range(2, 8):
                ws.cell(ws.max_row, col).number_format = "0.00%" if col in (4, 7) else "#,##0.00;[Red]-#,##0.00"
        for col, width in zip("ABCDEFG", (58, 16, 16, 26, 16, 16, 26)):
            ws.column_dimensions[col].width = width
    if not platforms:
        ws.append(["No payouts for these dates"])
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="coco-foco-payouts-{start}-to-{end}.xlsx"'
    return resp
