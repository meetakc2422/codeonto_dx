"""Reconciliation, "Brands together": the payouts of one client's brands side by side, one row each and a total.

Each row is that brand's own Reconciliation figures (api._combine of the same payouts), so the two always agree. Sales is the
statement's net sales (api._sales_base) and Deductions is what is left out of it to reach the payout: fees, taxes, ads, Hyperpure
and other adjustments. A login sees only its own client's brands, and a manager only the assigned outlets."""

import io
from datetime import date, timedelta
from decimal import Decimal

from django.http import Http404, HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.billing.access import require_module
from apps.outlets.access import brands_for, get_client, in_scope, outlet_ids

from .api import _combine, _issues, _money, _sales_base, _statement_groups, _without_hyperpure, build_book
from .models import PayoutCycle

SUMS = ("payouts", "outlets", "orders", "sales", "deductions", "payout", "paid", "to_be_paid", "to_check", "no_sales")
NAMES = {"zomato": "Zomato", "swiggy": "Swiggy"}


def _figures(cycles) -> dict:
    """The figures of these payouts together. Sales and deductions leave out payouts whose statement shows no sales line (no_sales
    counts them): their share is not known, so it is said rather than guessed."""
    per = _combine(cycles, exact=True)
    sales = deductions = Decimal(0)
    known = missing = 0
    for c in cycles:
        base = _sales_base(c, "net")
        if base is None and c.order_count:
            missing += 1
            continue
        known += 1
        sales += base or 0
        deductions += (base or 0) - (c.net_payout or 0)
    return {"payouts": len(cycles), "outlets": len({c.outlet_id for c in cycles}), "orders": sum(p["orders"] for p in per),
            "sales": sales if known else None, "deductions": deductions if known else None,
            "payout": sum((p["net_payout"] for p in per), Decimal(0)), "paid": sum((p["paid"] for p in per), Decimal(0)),
            "to_be_paid": sum((p["to_be_paid"] for p in per), Decimal(0)), "to_check": sum(1 for c in cycles if _issues(c)), "no_sales": missing}


def _with_share(f: dict) -> dict:
    share = float(f["deductions"] / f["sales"] * 100) if f["sales"] else None
    return {**{k: _money(v) if isinstance(v, Decimal) else v for k, v in f.items()}, "deductions_pct": None if share is None else round(share, 2)}


def _add(rows: list[dict]) -> dict:
    return {k: (sum(v) if (v := [r[k] for r in rows if r[k] is not None]) else None) for k in SUMS}


def _picked(request, client_id) -> tuple:
    """(client, its ticked brands, start, end, {brand id: payouts}) for these filters, only what this login may see."""
    client = get_client(request.user, client_id)
    brands = list(brands_for(request.user).filter(client=client).order_by("name"))
    if not brands:
        raise Http404("This client has no brands")
    require_module(request.user, brands[0], "reconciliation")
    qp = request.query_params
    try:
        end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
        start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    except ValueError:
        raise ValidationError({"detail": "Dates must look like 2026-12-01"})
    picked = set(outlet_ids(qp.get("brands")) or [b.id for b in brands])
    brands = [b for b in brands if b.id in picked]
    if not brands:
        raise Http404("None of these brands belong to this client")
    qs = in_scope(PayoutCycle.objects.filter(outlet__brand__in=brands, end_date__range=(start, end)), request.user)
    if qp.get("platform"):
        qs = qs.filter(platform_id=qp["platform"])
    of: dict[int, list] = {b.id: [] for b in brands}
    for c in qs.select_related("outlet"):
        of[c.outlet.brand_id].append(c)
    return client, brands, start, end, of


def build(request, client_id) -> dict:
    client, brands, start, end, of = _picked(request, client_id)
    apps = sorted({c.platform_id for cs in of.values() for c in cs}, reverse=True)  # Zomato first
    raw = [{"id": b.id, "name": b.name, "all": _figures(of[b.id]),
            "apps": {a: _figures([c for c in of[b.id] if c.platform_id == a]) for a in apps}} for b in brands]
    return {"client": client.name, "start": start, "end": end, "apps": apps,
            "rows": [{"id": r["id"], "name": r["name"], **_with_share(r["all"]), "apps": {a: _with_share(f) for a, f in r["apps"].items()}} for r in raw],
            "total": {**_with_share(_add([r["all"] for r in raw])), "apps": {a: _with_share(_add([r["apps"][a] for r in raw])) for a in apps}}}


@api_view(["GET"])
def brand_payouts(request, client_id):
    return Response(build(request, client_id))


@api_view(["GET"])
def brand_payouts_xlsx(request, client_id):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    d = build(request, client_id)
    wb = Workbook()
    wb.remove(wb.active)
    bold, fill, money = Font(bold=True), PatternFill("solid", fgColor="E8EEF6"), '#,##0.00;[Red]-#,##0.00'
    cols = [("Outlets with payouts", "outlets", "#,##0"), ("Payouts", "payouts", "#,##0"), ("Orders", "orders", "#,##0"), ("Net sales", "sales", money),
            ("Deductions", "deductions", money), ("Deductions % of net sales", "deductions_pct", "0.00%"), ("Net payout", "payout", money),
            ("Paid", "paid", money), ("To be paid", "to_be_paid", money), ("Payouts to check", "to_check", "#,##0")]
    sheets = [("All apps" if len(d["apps"]) != 1 else NAMES[d["apps"][0]], lambda r: r)]
    if len(d["apps"]) > 1:
        sheets += [(NAMES.get(a, a), lambda r, a=a: r["apps"][a]) for a in d["apps"]]
    for title, get in sheets:
        ws = wb.create_sheet(title)
        ws.append([f"{d['client']}: payouts by brand", f"Payout cycles ending {d['start']:%d %b %Y} to {d['end']:%d %b %Y}"])
        ws["A1"].font = Font(bold=True, size=12)
        ws.append([])
        ws.append(["Brand", *(c[0] for c in cols)])
        for cell in ws[3]:
            cell.font, cell.fill, cell.alignment = bold, fill, Alignment(wrap_text=True, vertical="center")
        for r in [*d["rows"], {**d["total"], "name": "Total"}]:
            f = get(r)
            ws.append([r["name"], *((f[k] / 100 if f[k] is not None else None) if k == "deductions_pct" else f[k] for _, k, _ in cols)] if f["payouts"] else [r["name"], "No payouts"])
            for cell, (_, _, fmt) in zip(ws[ws.max_row][1:], cols):
                cell.number_format = fmt
        for cell in ws[ws.max_row]:
            cell.font, cell.fill = bold, fill
        left_out = get(d["total"])["no_sales"]
        if left_out:
            ws.append([])
            ws.append([f"{left_out} payout(s) have no sales line on their statement: they are in Net payout but not in Net sales or Deductions."])
        ws.column_dimensions["A"].width = 32
        for i in range(len(cols)):
            ws.column_dimensions["BCDEFGHIJK"[i]].width = 15
        ws.freeze_panes = "B4"
    buf = io.BytesIO()
    wb.save(buf)
    return _file(buf.getvalue(), d["client"], "payouts-by-brand", "xlsx")


def _file(data: bytes, client: str, what: str, kind: str) -> HttpResponse:
    name = "-".join("".join(ch if ch.isascii() and ch.isalnum() else " " for ch in client.lower()).split()) or "client"
    resp = HttpResponse(data, content_type="application/pdf" if kind == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{name}-{what}-{timezone.localdate():%Y-%m-%d}.{kind}"'
    return resp


def _statements(request, client_id) -> tuple:
    """Every ticked brand's statements in one list, brand after brand, as on screen. ?skip=1,2,3 leaves out the unticked payouts (the
    ticked ones can be thousands, too many for an address), ?hyperpure=0 leaves Hyperpure out."""
    client, brands, start, end, of = _picked(request, client_id)
    skip = set(outlet_ids(request.query_params.get("skip")) or [])
    groups = []
    for b in brands:
        mine = _without_hyperpure(request, _statement_groups(c for c in of[b.id] if c.id not in skip))
        groups += [{**g, "brand": b.name} for g in mine]
    if not groups:
        raise ValidationError({"detail": "There are no payouts for these filters."})
    return client, start, end, groups


@api_view(["GET"])
def brand_book(request, client_id):
    client, _, _, groups = _statements(request, client_id)
    return _file(build_book(groups, request.query_params.get("basis")), client.name, "payout-book", "xlsx")


@api_view(["GET"])
def brand_book_pdf(request, client_id):
    from .share import _period, build_statement_pdf

    client, start, end, groups = _statements(request, client_id)
    return _file(build_statement_pdf(f"{client.name} - Payout statements", client.name, _period(start, end), groups, request.query_params.get("basis")), client.name, "payout-statements", "pdf")
