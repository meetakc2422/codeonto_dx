import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.outlets.access import get_brand, in_scope, outlet_ids
from apps.outlets.models import BrandOutlet
from apps.billing.access import require_module

from rest_framework.exceptions import PermissionDenied

from apps.outlets.access import is_staff

from .lines import guess_kind, lines, needs_review
from django.db.models import Sum

from .models import PayoutCycle, PayoutLineType, PayoutMonth, PayoutOrder

ISSUE_LABELS = {
    "payout_mismatch": "Payout doesn't match its orders",
    "order_count_mismatch": "Order count doesn't match the report",
    "unsettled_orders": "Paid, but orders are still unsettled",
    "order_payout_math": "An order's payout doesn't add up",
    "order_fee_math": "An order's service fee doesn't add up",
    "fee_rate_changed": "Base service fee % differs between orders",
    "paid_without_utr": "Paid, but has no UTR",
    "unknown_statement_section": "Zomato's statement has a section we don't recognise, so the check may be off",
    "overdue": "Payout date has passed, not paid yet",
    "deductions_carried": "Deductions bigger than earnings, carried to next payout",
}


def _money(v):
    return float(v) if v is not None else None


def _is_paid(status: str) -> bool:
    return status.strip().upper() == "PAID"


def _is_due(status: str) -> bool:
    return status.strip().upper() == "TO BE PAID"


def _issues(c: PayoutCycle) -> list[str]:
    """The stored checks, plus overdue, which depends on today's date. A payout of ₹0 whose orders, less its deductions,
    come to less than nothing isn't a mismatch: the platform carries the shortfall into the next payout."""
    issues = list(c.issues)
    if "payout_mismatch" in issues and not c.net_payout and c.expected_payout is not None and c.expected_payout < 0:
        issues = [i for i in issues if i != "payout_mismatch"] + ["deductions_carried"]
    overdue = _is_due(c.status) and c.payout_date and c.payout_date < date.today()
    return [*issues, "overdue"] if overdue else issues


def _filtered(request, brand_id):
    require_module(request.user, get_brand(request.user, brand_id), "reconciliation")
    qp = request.query_params
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    qs = in_scope(PayoutCycle.objects.filter(outlet__brand_id=brand_id, end_date__range=(start, end)), request.user)
    if outlet_ids(qp.get("outlet_id")):
        qs = qs.filter(outlet_id__in=outlet_ids(qp.get("outlet_id")))
    if qp.get("platform"):
        qs = qs.filter(platform_id=qp["platform"])
    return qs, qp


def _cycle_json(c: PayoutCycle) -> dict:
    return {"id": c.id, "outlet_id": c.outlet_id, "outlet": c.outlet.area or c.outlet.outlet_name, "city": c.outlet.city,
            "res_id": c.outlet.swiggy_id if c.platform_id == "swiggy" else c.outlet.zomato_id, "platform": c.platform_id, "start_date": c.start_date, "end_date": c.end_date,
            "payout_date": c.payout_date, "status": c.status, "utr": c.utr, "net_payout": _money(c.net_payout),
            "order_count": c.order_count, "orders_total": _money(c.orders_total), "adjustments": _money(c.adjustments),
            "expected_payout": _money(c.expected_payout), "discrepancy": _money(c.discrepancy),
            "reconciled": c.reconciled_at is not None, "issues": _issues(c), "new_columns": c.new_columns,
            "commissionable_total": _money(c.commissionable_total) if c.commissionable_total is not None else None}


def _zomato_month(request, brand_id) -> dict | None:
    """Zomato's own figure for the chosen outlets, when the chosen dates are one calendar month (the current month: from
    the 1st to yesterday or today). Outlets without a saved figure are named, so a partial total never passes as whole."""
    qp = request.query_params
    if qp.get("platform") == "swiggy":
        return None
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    month_end = (start.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    today = date.today()
    whole = start.day == 1 and (end == month_end or (today <= month_end and today - timedelta(days=1) <= end <= month_end))
    outlets = in_scope(BrandOutlet.objects.filter(brand_id=brand_id, is_active=True, zomato__isnull=False), request.user, "id")
    if outlet_ids(qp.get("outlet_id")):
        outlets = outlets.filter(id__in=outlet_ids(qp.get("outlet_id")))
    outlets = {o.id: o for o in outlets}
    if not outlets:
        return None
    saved = PayoutMonth.objects.filter(outlet_id__in=outlets)
    if not whole:  # say how to get the figure, but only to a brand that has some
        return {"full_month": False} if saved.exists() else None
    rows = [m for m in saved.filter(month=start) if m.res_id == str(outlets[m.outlet_id].zomato_id)]
    if not rows and not saved.exists():
        return None
    sections: dict = {}
    for m in rows:
        for s in m.breakdown:
            got = sections.setdefault(s["id"], {"label": s["label"], "value": 0.0, "items": {}})
            got["value"] += s["value"] or 0
            for i in s["items"]:
                got["items"][i["label"]] = got["items"].get(i["label"], 0.0) + (i["value"] or 0)
    have = {m.outlet_id for m in rows}
    return {"full_month": True, "month": start, "outlets": len(outlets), "have": len(have),
            "missing": sorted(o.area or o.outlet_name for k, o in outlets.items() if k not in have),
            "net_payout": _money(sum((m.net_payout for m in rows), Decimal(0))) if rows else None,
            "orders": sum(m.order_count for m in rows), "delivered": sum(m.delivered_orders for m in rows),
            "rejected": sum(m.rejected_orders for m in rows), "final": bool(rows) and all(m.final for m in rows),
            # the oldest reading: the total is no fresher than that
            "as_of": min((m.fetched_at for m in rows), default=None), "through": min((m.end_date for m in rows), default=None),
            "sections": [{"label": s["label"], "value": round(s["value"], 2), "items": [{"label": k, "value": round(v, 2)} for k, v in s["items"].items()]}
                         for s in sections.values()]}


@api_view(["GET"])
def payout_summary(request, brand_id):
    qs, _ = _filtered(request, brand_id)
    cycles = list(qs.only("status", "net_payout", "discrepancy", "expected_payout", "issues", "payout_date", "commissionable_total", "service_fee_total", "reconciled_at"))
    paid = [c for c in cycles if _is_paid(c.status)]
    issues_of = {c.id: _issues(c) for c in cycles}  # worked out once per cycle, used below
    with_issues = [c for c in cycles if issues_of[c.id]]
    commissionable = sum((c.commissionable_total or 0) for c in cycles)
    fees = sum((c.service_fee_total or 0) for c in cycles)
    counts: dict[str, int] = {}
    for c in cycles:
        for code in issues_of[c.id]:
            counts[code] = counts.get(code, 0) + 1
    return Response({
        "cycles": len(cycles),
        "paid_total": _money(sum((c.net_payout or 0) for c in paid)),
        "zero_payouts": sum(1 for c in paid if not c.net_payout),
        "to_be_paid_total": _money(sum((c.net_payout or 0) for c in cycles if _is_due(c.status))),
        "to_be_paid_cycles": sum(1 for c in cycles if _is_due(c.status)),
        "carried_forward_cycles": sum(1 for c in cycles if c.status.strip().upper() == "CARRIED FORWARD"),
        "carried_forward_total": _money(sum((c.net_payout or 0) for c in cycles if c.status.strip().upper() == "CARRIED FORWARD")),
        "reconciled": sum(1 for c in cycles if c.reconciled_at),
        "with_issues": len(with_issues),
        "discrepancy_total": _money(sum(abs(c.discrepancy or 0) for c in cycles if "deductions_carried" not in issues_of[c.id])),
        "carried_total": _money(sum(-(c.expected_payout or 0) for c in cycles if "deductions_carried" in issues_of[c.id])),
        "commissionable_total": _money(commissionable) if commissionable else None,
        "commissionable_gst_total": _money(PayoutOrder.objects.filter(cycle__in=qs, commissionable_gst__gt=0).aggregate(t=Sum("commissionable_gst"))["t"]) if commissionable else None,
        "service_fee_total": _money(fees) if commissionable else None,
        "take_rate": round(float(fees) / float(commissionable) * 100, 2) if commissionable else None,
        "issues": [{"code": k, "label": ISSUE_LABELS.get(k, k), "count": v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])],
        "new_lines": _new_lines(qs),
        "zomato_month": _zomato_month(request, brand_id),
    })


def _listed(request, brand_id, light: bool = False) -> list[tuple]:
    """[(cycle, its json)] for the payouts the list shows with these filters (dates, outlets, platform, status, issue,
    search), newest problems first. The list, the combined statement and the CSV all use this, so they always agree.
    light=True skips each payout's statement (the big `breakdown` JSON) for callers that only show the list."""
    qs, qp = _filtered(request, brand_id)
    qs = qs.select_related("outlet")
    if light:
        qs = qs.defer("breakdown")
    status = qp.get("status")
    if status == "paid":
        qs = qs.filter(status__iexact="PAID")
    elif status == "to_be_paid":
        qs = qs.filter(status__iexact="TO BE PAID")
    rows = [(c, _cycle_json(c)) for c in qs]
    if status == "issues":
        rows = [(c, r) for c, r in rows if r["issues"]]
    if qp.get("issue"):  # one problem type, e.g. from a "What needs checking" line
        rows = [(c, r) for c, r in rows if qp["issue"] in r["issues"]]
    if qp.get("q"):
        q = qp["q"].strip().lower()
        rows = [(c, r) for c, r in rows if q in (r["utr"] or "").lower() or q in r["outlet"].lower()]
    rows.sort(key=lambda cr: (not cr[1]["issues"], -cr[1]["end_date"].toordinal(), cr[1]["outlet"]))
    return rows


def _dec(v) -> Decimal:
    try:
        return Decimal(str(v if v not in (None, "") else 0))
    except InvalidOperation:
        return Decimal(0)


def _combine(cycles, exact: bool = False, shares: bool = False) -> list[dict]:
    """One combined statement per platform: every section and line added up exactly (Decimal), in the order the
    platform shows them. Zomato and Swiggy statements are laid out differently, so they're never mixed.
    shares=True adds what the percentages are taken of, net and gross sales (`net_base`, `gross_base`), to the platform and to each
    section: a section's is the sales of the payouts whose statement has it, as Zomato has changed its lines over time. It also
    puts a Gross sales row first where the statements have no such line."""
    out = {}
    for c in cycles:
        p = out.setdefault(c.platform_id, {"platform": c.platform_id, "payouts": 0, "outlets": set(), "orders": 0,
                                           "net_payout": Decimal(0), "paid": Decimal(0), "to_be_paid": Decimal(0), "commissionable": Decimal(0), "sections": {}})
        p["payouts"] += 1
        p["commissionable"] += _dec(c.commissionable_total)
        p["outlets"].add(c.outlet_id)
        p["orders"] += c.order_count or 0
        net = _dec(c.net_payout)
        p["net_payout"] += net
        if _is_paid(c.status):
            p["paid"] += net
        elif _is_due(c.status):
            p["to_be_paid"] += net
        for sec in c.breakdown or []:
            key = sec.get("id") or sec.get("label")
            ps = p["sections"].setdefault(key, {"id": key, "label": sec.get("label") or key, "value": Decimal(0), "items": {}})
            ps["value"] += _dec(sec.get("value"))
            for it in sec.get("items") or []:
                pi = ps["items"].setdefault(it.get("label") or "", Decimal(0))
                ps["items"][it.get("label") or ""] = pi + _dec(it.get("value"))
        if shares:
            net_sales, gross_sales = _sales_base(c) or Decimal(0), _sales_base(c, "gross") or Decimal(0)
            has = {sec.get("id") or sec.get("label") for sec in c.breakdown or []}
            if gross_sales and not _has_gross_line(c):
                row = p["sections"].setdefault(GROSS_ROW, {"id": GROSS_ROW, "label": GROSS_LABEL, "value": Decimal(0), "items": {}})
                row["value"] += gross_sales
                has.add(GROSS_ROW)
            for d in (p, *(p["sections"][k] for k in has)):
                d["net_base"], d["gross_base"] = d.get("net_base", 0) + net_sales, d.get("gross_base", 0) + gross_sales
    q = (lambda d: d.quantize(Decimal("0.01"))) if exact else (lambda d: float(d.quantize(Decimal("0.01"))))
    bases = lambda d: {k: q(d[k]) if d.get(k) else None for k in ("net_base", "gross_base")} if shares else {}
    first = lambda p: sorted(p["sections"].values(), key=lambda s: s["id"] != GROSS_ROW)
    return [{**bases(p), "platform": p["platform"], "payouts": p["payouts"], "outlets": len(p["outlets"]), "orders": p["orders"],
             "net_payout": q(p["net_payout"]), "paid": q(p["paid"]), "to_be_paid": q(p["to_be_paid"]),
             "commissionable": q(p["commissionable"]) if p["commissionable"] else None,
             "sections": [{**bases(s), "id": s["id"], "label": s["label"], "value": q(s["value"]),
                           "items": [{"label": k, "value": q(v)} for k, v in s["items"].items() if v]}
                          for s in first(p)]}
            for p in sorted(out.values(), key=lambda p: p["platform"])]


@api_view(["GET"])
def payout_combined(request, brand_id):
    """The listed payouts added up: per platform statement, plus totals across platforms."""
    per = _combine((c for c, _ in _listed(request, brand_id)), shares=True)
    total = {k: round(sum(p[k] for p in per), 2) for k in ("net_payout", "paid", "to_be_paid")}
    return Response({"platforms": per, "total": {**total, "payouts": sum(p["payouts"] for p in per), "orders": sum(p["orders"] for p in per)}})


def _net_order_base(sections) -> float | None:
    """The line the percentages are taken from: the net order value (Zomato's own payout analytics does the same)."""
    sec = next((s for s in sections if (s["label"] or "").lower().startswith("net order value")), None) \
        or next((s for s in sections if s["id"] in ("total_order_value", "total_customer_paid", "gross_order_value")), None)
    return abs(float(sec["value"])) or None if sec else None


@api_view(["GET"])
def payout_combined_xlsx(request, brand_id):
    """The combined statement as Excel: one sheet per platform (every section and line, exact sums), then a sheet
    listing the payouts it adds up, with a total row that equals the statement's net payout. ?basis=gross takes the percentages of
    gross sales instead of net sales."""
    import io

    from django.http import HttpResponse
    from django.utils import timezone
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    listed = _listed(request, brand_id)
    per = _combine((c for c, _ in listed), exact=True, shares=True)
    basis = "gross" if request.query_params.get("basis") == "gross" else "net"
    wb = Workbook()
    wb.remove(wb.active)
    bold, fill, money = Font(bold=True), PatternFill("solid", fgColor="E8EEF6"), '#,##0.00;[Red]-#,##0.00'
    qp = request.query_params
    period = f"{qp.get('start') or ''} to {qp.get('end') or ''}".strip(" to")
    for p in per:
        name = "Swiggy" if p["platform"] == "swiggy" else "Zomato"
        ws = wb.create_sheet(f"{name} combined")
        ws.append([f"{name} combined statement", period])
        ws["A1"].font = Font(bold=True, size=12)
        ws.append([f"{p['payouts']} payouts · {p['outlets']} outlets · {p['orders']} orders"])
        ws.append([])
        share = lambda v, of: float(abs(v) / of[f"{basis}_base"]) if of[f"{basis}_base"] else None
        ws.append(["", "Amount", f"% of {basis} sales"])
        for cell in ws[ws.max_row]:
            cell.font = bold
        for sec in p["sections"]:
            ws.append([sec["label"], sec["value"], share(sec["value"], sec)])
            for cell in ws[ws.max_row]:
                cell.font = bold
            for it in sec["items"]:
                ws.append([f"    {it['label']}", it["value"], share(it["value"], sec)])
        ws.append(["Net payout", p["net_payout"], share(p["net_payout"], p)])
        for cell in ws[ws.max_row]:
            cell.font, cell.fill = bold, fill
        ws.append(["  of which paid", p["paid"]])
        ws.append(["  of which to be paid", p["to_be_paid"]])
        for row in ws.iter_rows(min_row=5, min_col=2, max_col=2):
            for cell in row:
                cell.number_format = money
        for row in ws.iter_rows(min_row=5, min_col=3, max_col=3):
            for cell in row:
                cell.number_format = "0.00%"
        ws.column_dimensions["A"].width = 58
        ws.column_dimensions["B"].width = 18
        ws.column_dimensions["C"].width = 22
    ws = wb.create_sheet("Payouts")
    ws.append(["Outlet", "City", "Platform", "Res ID", "Cycle start", "Cycle end", "Payout date", "Status", "UTR", "Orders", "Net payout"])
    for cell in ws[1]:
        cell.font, cell.fill = bold, fill
    total = Decimal(0)
    for c, r in listed:
        net = _dec(c.net_payout)
        total += net
        ws.append([r["outlet"], r["city"], "Swiggy" if c.platform_id == "swiggy" else "Zomato", r["res_id"] or "", c.start_date, c.end_date,
                   c.payout_date, c.status, c.utr, c.order_count or 0, net])
    ws.append(["TOTAL", "", "", "", "", "", "", "", "", sum(c.order_count or 0 for c, _ in listed), total])
    for cell in ws[ws.max_row]:
        cell.font = bold
    for row in ws.iter_rows(min_row=2, min_col=11, max_col=11):
        for cell in row:
            cell.number_format = money
    for col, width in zip("ABCDEFGHIJK", (28, 14, 9, 12, 12, 12, 12, 13, 22, 8, 15)):
        ws.column_dimensions[col].width = width
    buf = io.BytesIO()
    wb.save(buf)
    brand = get_brand(request.user, brand_id)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{brand.name.lower().replace(" ", "-")}-combined-statement-{timezone.localdate():%Y-%m-%d}.xlsx"'
    return resp


@api_view(["GET"])
def payout_export(request, brand_id):
    """CSV of the listed payouts: one row per payout with every statement line as a column, then a total row per
    platform and a grand total. Columns are 'Platform: Section' and 'Platform: Section > Line' so Zomato and Swiggy
    lines never land in the same column."""
    import csv
    import io

    from django.http import HttpResponse
    from django.utils import timezone

    listed = _listed(request, brand_id)
    cols, seen = [], set()
    for c, _ in listed:
        name = "Swiggy" if c.platform_id == "swiggy" else "Zomato"
        for sec in c.breakdown or []:
            for col in [f"{name}: {sec.get('label')}"] + [f"{name}: {sec.get('label')} > {it.get('label')}" for it in sec.get("items") or []]:
                if col not in seen:
                    seen.add(col)
                    cols.append(col)
    head = ["Outlet", "City", "Platform", "Res ID", "Cycle start", "Cycle end", "Payout date", "Status", "UTR", "Orders",
            "Net payout", "Expected payout", "Difference", "Issues"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head + cols)
    totals = {}
    for c, r in listed:
        name = "Swiggy" if c.platform_id == "swiggy" else "Zomato"
        vals = {}
        for sec in c.breakdown or []:
            vals[f"{name}: {sec.get('label')}"] = _dec(sec.get("value"))
            for it in sec.get("items") or []:
                k = f"{name}: {sec.get('label')} > {it.get('label')}"
                vals[k] = vals.get(k, Decimal(0)) + _dec(it.get("value"))
        t = totals.setdefault(name, {"orders": 0, "net": Decimal(0), "cols": {}})
        t["orders"] += c.order_count or 0
        t["net"] += _dec(c.net_payout)
        for k, v in vals.items():
            t["cols"][k] = t["cols"].get(k, Decimal(0)) + v
        w.writerow([r["outlet"], r["city"], name, r["res_id"] or "", c.start_date, c.end_date, c.payout_date or "", c.status, c.utr,
                    c.order_count, _dec(c.net_payout), "" if c.expected_payout is None else _dec(c.expected_payout),
                    "" if c.discrepancy is None else _dec(c.discrepancy), "; ".join(ISSUE_LABELS.get(i, i) for i in r["issues"])]
                   + [vals.get(col, "") for col in cols])
    w.writerow([])
    for name, t in totals.items():
        w.writerow([f"TOTAL {name}", "", name, "", "", "", "", "", "", t["orders"], t["net"], "", "", ""] + [t["cols"].get(col, "") for col in cols])
    if len(totals) > 1:
        w.writerow(["TOTAL all platforms", "", "", "", "", "", "", "", "", sum(t["orders"] for t in totals.values()),
                    sum((t["net"] for t in totals.values()), Decimal(0)), "", "", ""])
    brand = get_brand(request.user, brand_id)
    resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")  # BOM so Excel reads ₹ and Hindi names
    resp["Content-Disposition"] = f'attachment; filename="{brand.name.lower().replace(" ", "-")}-payouts-{timezone.localdate():%Y-%m-%d}.csv"'
    return resp


CUSTOMER_PAID_SECTIONS = ("total_order_value", "total_customer_paid")  # Zomato, Swiggy: what customers paid for the orders


HYPERPURE_NOTE = "Hyperpure purchases of {} were taken from these payouts by Zomato and are left out here, so the amounts are higher than what reached the bank."


def _customer_paid(c) -> Decimal:
    return next((_dec(sec.get("value")) for sec in c.breakdown or [] if sec.get("id") in CUSTOMER_PAID_SECTIONS), Decimal(0))


def _statement_groups(cycles, only_ids: set | None = None) -> list[dict]:
    """Payouts grouped per outlet and platform, cycles oldest first, with every statement section and line as a row
    and each cycle's value in it. Values stay Decimal here; callers turn them into numbers or cells."""
    groups = {}
    for c in cycles:
        if only_ids and c.id not in only_ids:
            continue
        g = groups.setdefault((c.outlet_id, c.platform_id), {"outlet": c.outlet, "platform": c.platform_id, "cycles": [], "rows": {}})
        g["cycles"].append(c)
        for sec in c.breakdown or []:
            key = sec.get("id") or sec.get("label")
            row = g["rows"].setdefault(key, {"id": key, "label": sec.get("label") or key, "values": {}, "items": {}})
            row["values"][c.id] = _dec(sec.get("value"))
            for it in sec.get("items") or []:
                item = row["items"].setdefault(it.get("label") or "", {})
                item[c.id] = item.get(c.id, Decimal(0)) + _dec(it.get("value"))
    out = []
    for g in groups.values():
        g["cycles"].sort(key=lambda c: (c.start_date, c.end_date))
        gross = {c.id: v for c in g["cycles"] if not _has_gross_line(c) and (v := _sales_base(c, "gross"))}
        if gross:
            g["rows"] = {GROSS_ROW: {"id": GROSS_ROW, "label": GROSS_LABEL, "values": gross, "items": {}}, **g["rows"]}
        out.append(g)
    out.sort(key=lambda g: ((g["outlet"].city or ""), g["outlet"].area or g["outlet"].outlet_name, g["platform"]))
    return out


def _without_hyperpure(request, groups: list[dict]) -> list[dict]:
    """?hyperpure=0: the payouts as they would be had Zomato not taken the outlet's Hyperpure purchases out of them. The Hyperpure
    line goes, and its amount is added back to the net payout and the statement's own estimate of it. Only in memory: nothing is saved."""
    for g in groups:
        g["hyperpure"], g["net_label"] = sum((v for k, r in g["rows"].items() if "hyperpure" in k.lower() for v in r["values"].values()), Decimal(0)), "Net payout"
        if request.query_params.get("hyperpure") != "0" or not g["hyperpure"]:
            continue
        g["net_label"], taken = "Net payout without Hyperpure", {}
        for k in [k for k in g["rows"] if "hyperpure" in k.lower()]:
            for cid, v in g["rows"].pop(k)["values"].items():
                taken[cid] = taken.get(cid, Decimal(0)) + v
        for c in g["cycles"]:
            c.net_payout = _dec(c.net_payout) - taken.get(c.id, Decimal(0))
        for k, r in g["rows"].items():
            if k.lower().startswith("est"):  # "Estimated net payout (A + B + ...)", which counts Hyperpure in
                r["label"], r["values"] = "Estimated net payout without Hyperpure", {cid: v - taken.get(cid, Decimal(0)) for cid, v in r["values"].items()}
    return groups


def _margin(net: Decimal, paid: Decimal):
    return float((net / paid * 100).quantize(Decimal("0.01"))) if paid else None


@api_view(["GET"])
def payout_statements(request, brand_id):
    """Statement view: per outlet and platform, its payout cycles as columns and the statement lines as rows."""
    q = lambda d: float(d.quantize(Decimal("0.01")))
    out = []
    for g in _without_hyperpure(request, _statement_groups(c for c, _ in _listed(request, brand_id))):
        o = g["outlet"]
        out.append({
            "outlet_id": o.id, "outlet": o.area or o.outlet_name, "brand_outlet": o.outlet_name, "city": o.city, "platform": g["platform"],
            "res_id": o.swiggy_id if g["platform"] == "swiggy" else o.zomato_id, "hyperpure": q(g["hyperpure"]), "net_label": g["net_label"],
            "cycles": [{"id": c.id, "start_date": c.start_date, "end_date": c.end_date, "payout_date": c.payout_date, "status": c.status,
                        "utr": c.utr, "orders": c.order_count or 0, "net_payout": q(_dec(c.net_payout)),
                        "customer_paid": q(_customer_paid(c)), "net_base": q(_sales_base(c) or Decimal(0)), "gross_base": q(_sales_base(c, "gross") or Decimal(0)),
                        "issues": [ISSUE_LABELS.get(i, i) for i in _issues(c)]} for c in g["cycles"]],
            "rows": [{"id": r["id"], "label": r["label"], "values": {str(k): q(v) for k, v in r["values"].items()},
                      "items": [{"label": lbl, "values": {str(k): q(v) for k, v in vals.items()}} for lbl, vals in r["items"].items()
                                if any(vals.values())]} for r in g["rows"].values()],
        })
    return Response({"groups": out})


@api_view(["GET"])
def payout_book(request, brand_id):
    """Excel book of the statement view: a summary sheet, then one sheet per outlet and platform with its cycles as
    columns and a Combined column. ?cycles=1,2,3 keeps only the ticked cycles, ?hyperpure=0 leaves Hyperpure out,
    ?basis=gross takes the percentages of gross sales instead of net sales."""
    from django.http import HttpResponse
    from django.utils import timezone

    only = {int(x) for x in str(request.query_params.get("cycles") or "").split(",") if x.strip().isdigit()} or None
    groups = _without_hyperpure(request, _statement_groups((c for c, _ in _listed(request, brand_id)), only))
    brand = get_brand(request.user, brand_id)
    resp = HttpResponse(build_book(groups, request.query_params.get("basis")), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{brand.name.lower().replace(" ", "-")}-payout-book-{timezone.localdate():%Y-%m-%d}.xlsx"'
    return resp


def build_book(groups: list[dict], basis: str | None) -> bytes:
    """The Excel book of these statements. Groups of several brands carry their "brand": the summary then starts with a Brand column
    and has a total after each brand, and every sheet is named after its brand too."""
    import io

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    basis = "gross" if basis == "gross" else "net"
    lead = 1 if any(g.get("brand") for g in groups) else 0  # the extra Brand column
    of_sales = f"% of {basis} sales"
    left_out = any(g["net_label"] != "Net payout" for g in groups)
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    bold, head_fill = Font(bold=True), PatternFill("solid", fgColor="E8EEF6")
    money = '#,##0.00;[Red]-#,##0.00'
    summary.append(["Brand"][:lead] + ["Outlet", "City", "Platform", "Res ID", "Cycles", "Orders", f"{basis.title()} sales", "Net payout without Hyperpure" if left_out else "Net payout", of_sales])
    for cell in summary[1]:
        cell.font, cell.fill = bold, head_fill
    used, grand = set(), {"orders": 0, "paid": Decimal(0), "net": Decimal(0)}
    of_brand = {"cycles": 0, "orders": 0, "paid": Decimal(0), "net": Decimal(0)}
    for n_group, g in enumerate(groups):
        o, cs = g["outlet"], g["cycles"]
        name = "Swiggy" if g["platform"] == "swiggy" else "Zomato"
        res_id = o.swiggy_id if g["platform"] == "swiggy" else o.zomato_id
        base_of = {c.id: _sales_base(c, basis) for c in cs}
        orders, paid, net = sum(c.order_count or 0 for c in cs), sum((b or Decimal(0) for b in base_of.values()), Decimal(0)), sum((_dec(c.net_payout) for c in cs), Decimal(0))

        def amounts(label, vals, of):
            """An amount and its share of sales per cycle, then combined. of: the cycles whose statement has this section."""
            out = [label]
            for c in cs:
                v = vals.get(c.id, Decimal(0))
                out += [v, _share_of(v, base_of[c.id]) if c.id in of else None]
            total, bases = sum(vals.values(), Decimal(0)), [base_of[x] for x in of]
            return out + [total, _share_of(total, sum(bases, Decimal(0))) if bases and all(bases) else None]

        pairs = lambda vals, last="": [x for v in vals for x in (v, "")] + [last, ""]  # one value over an amount and its % column
        grand["orders"] += orders
        grand["paid"] += paid
        grand["net"] += net
        summary.append([g.get("brand")][:lead] + [o.area or o.outlet_name, o.city, name, res_id, len(cs), orders, paid, net, _share_of(net, paid)])
        if lead:
            for k, v in (("cycles", len(cs)), ("orders", orders), ("paid", paid), ("net", net)):
                of_brand[k] += v
            if n_group + 1 == len(groups) or groups[n_group + 1]["brand"] != g["brand"]:
                summary.append([f"{g['brand']} total", "", "", "", "", *of_brand.values(), _share_of(of_brand["net"], of_brand["paid"])])
                for cell in summary[summary.max_row]:
                    cell.font, cell.fill = bold, head_fill
                of_brand = {"cycles": 0, "orders": 0, "paid": Decimal(0), "net": Decimal(0)}
        base = f"{g['brand'][:11]} {(o.area or o.outlet_name)[:16]} {name[:1]}" if lead else f"{(o.area or o.outlet_name)[:22]} {name[:1]}"
        base = base.replace("/", "-").replace("\\", "-").replace("*", "").replace("?", "").replace("[", "(").replace("]", ")").replace(":", "-")
        title, n = base[:31], 2
        while title.lower() in used:  # Excel takes "Noida Z" and "NOIDA Z" for the same name
            title, n = f"{base[:28]} {n}"[:31], n + 1
        used.add(title.lower())
        ws = wb.create_sheet(title)
        ws.append([f"{o.outlet_name} · {o.area or ''} · {o.city or ''}", f"{name} {res_id or ''}"] + [g.get("brand")][:lead])
        ws["A1"].font = Font(bold=True, size=12)
        ws.append(["Particulars"] + pairs([f"{c.start_date:%d %b} – {c.end_date:%d %b %Y}" for c in cs], "Combined"))
        ws.append(["Status"] + pairs([c.status for c in cs]))
        ws.append(["Payout date"] + pairs([c.payout_date for c in cs]))
        ws.append(["UTR"] + pairs([c.utr for c in cs]))
        ws.append([""] + ["Amount", of_sales] * (len(cs) + 1))
        for r in range(2, 7):
            for cell in ws[r]:
                cell.font = bold if r == 2 else Font(color="555555")
                if r == 2:
                    cell.fill = head_fill
        ws.append(["Total orders"] + pairs([c.order_count or 0 for c in cs], orders))
        for row in g["rows"].values():
            ws.append(amounts(row["label"], row["values"], row["values"]))
            for cell in ws[ws.max_row]:
                cell.font = bold
            for lbl, per in row["items"].items():
                if any(per.values()):
                    ws.append(amounts(f"    {lbl}", per, row["values"]))
        ws.append(amounts(g["net_label"], {c.id: _dec(c.net_payout) for c in cs}, base_of))
        for cell in ws[ws.max_row]:
            cell.font, cell.fill = bold, head_fill
        for row in ws.iter_rows(min_row=7, min_col=2):
            for cell in row:
                if isinstance(cell.value, Decimal):
                    cell.number_format = money
                elif isinstance(cell.value, float):
                    cell.number_format = '0.00"%"'
        ws.column_dimensions["A"].width = 46
        for i in range(2, 2 * len(cs) + 4):
            ws.column_dimensions[get_column_letter(i)].width = 16 if i % 2 else 22
        ws.freeze_panes = "B3"
        for row in ws.iter_rows(min_row=2, max_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, horizontal="center")
    summary.append([])
    summary.append(["TOTAL"] + [""] * (3 + lead) + [sum(len(g["cycles"]) for g in groups), grand["orders"], grand["paid"], grand["net"], _share_of(grand["net"], grand["paid"])])
    for cell in summary[summary.max_row]:
        cell.font = bold
    for row in summary.iter_rows(min_row=2, min_col=7 + lead, max_col=8 + lead):
        for cell in row:
            cell.number_format = money
    if left_out:
        summary.append([])
        summary.append([HYPERPURE_NOTE.format(f"₹{-sum(g['hyperpure'] for g in groups):,.0f}")])
    for col, width in zip("ABCDEFGHIJ", (*(26,) * lead, 30, 16, 10, 12, 8, 10, 16, 30 if left_out else 16, 10)):
        summary.column_dimensions[col].width = width
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@api_view(["GET"])
def payout_cycles(request, brand_id):
    qp = request.query_params
    rows = [r for _, r in _listed(request, brand_id, light=True)]
    offset, limit = int(qp.get("offset", 0)), min(int(qp.get("limit", 100)), 500)
    return Response({"total": len(rows), "results": rows[offset:offset + limit]})


@api_view(["GET"])
def payout_cycle_detail(request, brand_id, cycle_id):
    """What clicking a UTR opens: the platform's statement and every order in the payout."""
    require_module(request.user, get_brand(request.user, brand_id), "reconciliation")
    c = get_object_or_404(in_scope(PayoutCycle.objects.filter(outlet__brand_id=brand_id), request.user).select_related("outlet"), pk=cycle_id)
    return Response({
        **_cycle_json(c), "commissionable_breakup": _commissionable_breakup(c), "breakdown": c.breakdown,
        "net_base": _money(_sales_base(c)), "gross_base": _money(_sales_base(c, "gross")),  # what the statement's percentages are taken of "delivered_orders": c.delivered_orders, "rejected_orders": c.rejected_orders,
        "issue_labels": ISSUE_LABELS,
        "orders": [{"order_id": o.order_id, "order_date": o.order_date, "status": o.status, "payment_mode": o.payment_mode,
                    "gross_value": _money(o.subtotal + o.packaging_charge + o.gst_collected), "net_order_value": _money(o.net_order_value), "base_fee_pct": _money(o.base_fee_pct), "service_fee_pct": _money(o.service_fee_pct), "fees_total": _money(o.fees_total),
                    "government_charges": _money(o.government_charges), "other_deductions": _money(o.other_deductions), "net_deductions": _money(o.net_deductions),
                    "net_additions": _money(o.net_additions), "payout": _money(o.payout), "settlement_status": o.settlement_status,
                    "settlement_date": o.settlement_date, "unsettled_amount": _money(o.unsettled_amount), "issues": o.issues}
                   for o in c.orders.all()],
    })


def _commissionable_breakup(c: PayoutCycle) -> dict | None:
    """What the commissionable value is made of, as Zomato's order sheet builds it: subtotal after restaurant discounts, packaging,
    and the customer GST that is charged a fee on (0 for most outlets). 'other' is whatever is left, so the lines always add up."""
    if not c.commissionable_total:
        return None
    a = c.orders.filter(commissionable_value__gt=0).aggregate(sub=Sum("subtotal"), disc=Sum("restaurant_discount"), pack=Sum("packaging_charge"),
                                                              gst=Sum("commissionable_gst"), total=Sum("commissionable_value"))
    zero = Decimal(0)
    items, pack, gst, total = (a["sub"] or zero) - (a["disc"] or zero), a["pack"] or zero, a["gst"] or zero, a["total"] or zero
    other = total - items - pack - gst
    fee = c.service_fee_total or zero
    return {"items": _money(items), "packaging": _money(pack), "gst": _money(gst), "other": _money(other) if abs(other) >= Decimal("0.5") else 0.0,
            "total": _money(total), "fee_on_gst": _money((fee * gst / total).quantize(Decimal("0.01"))) if gst and total else 0.0}


def _new_lines(qs) -> list[dict]:
    """Statement lines in these payouts that nobody has reviewed yet (a new fee, ad product, adjustment...).
    A line seen for the first time is recorded, so it stays listed until someone says what it is."""
    known = {(l.platform, l.section, l.label): l for l in PayoutLineType.objects.all()}
    agg = {}
    for c in qs.exclude(breakdown=[]).only("platform_id", "breakdown", "end_date"):
        for sec, sec_label, label, shown, value in lines(c):
            key = (c.platform_id, sec, label)
            if key not in known:
                known[key] = PayoutLineType.objects.get_or_create(platform=c.platform_id, section=sec, label=label,
                                                                  defaults={"kind": guess_kind(sec, label), "first_seen": c.end_date})[0]
            if not known[key].reviewed and not needs_review(sec, label):  # an expected line: no one needs to look at it
                known[key].reviewed = True
                known[key].save(update_fields=["reviewed"])
            if known[key].reviewed:
                continue
            a = agg.setdefault(key, {"id": known[key].id, "platform": c.platform_id, "section": sec_label, "label": shown,
                                     "guess": known[key].kind, "payouts": 0, "total": 0.0, "last_seen": c.end_date})
            a["payouts"] += 1
            a["total"] += value
            a["last_seen"] = max(a["last_seen"], c.end_date)
    return sorted(agg.values(), key=lambda a: a["total"])


@api_view(["POST"])
def review_line(request, brand_id, line_id):
    """Say what a new statement line is: {"kind": "order" | "ad" | "deduction"}. Codeonto staff only."""
    require_module(request.user, get_brand(request.user, brand_id), "reconciliation")
    if not is_staff(request.user):
        raise PermissionDenied("Only Codeonto staff can classify statement lines.")
    kind = request.data.get("kind")
    if kind not in dict(PayoutLineType.KINDS):
        return Response({"detail": "kind must be order, ad or deduction"}, status=400)
    line = get_object_or_404(PayoutLineType, pk=line_id)
    line.kind, line.reviewed = kind, True
    line.save(update_fields=["kind", "reviewed"])
    return Response({"id": line.id, "kind": kind})


# ---------- payout analytics: one column per outlet, every statement line as an amount and a % of net or gross sales ----------
_NET_ID = ("net_order_value_subtotal", "total_customer_paid")  # what Swiggy says customers paid is after the discounts too
_GROSS_IDS = ("gross_order_value",)  # Zomato's older "total_order_value" is its Net order value line


def _is_net_section(s) -> bool:
    return s["id"] in _NET_ID or (s["label"] or "").lower().startswith("net order value")  # label wins: layouts reuse ids


def _is_gross_section(s) -> bool:
    return s["id"] in _GROSS_IDS or (s["label"] or "").lower().startswith("gross order value")


GROSS_ROW, GROSS_LABEL = "gross_sales_added", "Gross sales"  # our own first row where the statement has no gross line (Swiggy, Zomato's older layout)


def _has_gross_line(c) -> bool:
    return any(_is_gross_section({"id": s.get("id") or "", "label": s.get("label") or ""}) for s in c.breakdown or [])


def _sales_base(c, basis: str | None = "net") -> Decimal | None:
    """What one payout's percentages are taken of: its net sales, or its gross sales (before the restaurant's discounts). The same two
    figures as in the analytics view."""
    secs = [{"id": s.get("id") or "", "label": s.get("label") or "", "value": s.get("value"), "items": s.get("items") or []} for s in c.breakdown or []]
    net = next((s for s in secs if _is_net_section(s)), None) or next((s for s in secs if s["id"] in CUSTOMER_PAID_SECTIONS), None)
    gross = next((s for s in secs if _is_gross_section(s)), None)
    if basis == "gross" and not gross and net:
        return abs(_dec(net["value"])) + sum((abs(_dec(i.get("value"))) for i in net["items"] if "discount" in (i.get("label") or "").lower()), Decimal(0)) or None
    sec = (gross or net) if basis == "gross" else (net or gross)
    return abs(_dec(sec["value"])) or None if sec else None


def _share_of(v, base) -> float | None:
    return float((abs(v) * 100 / base).quantize(Decimal("0.01"))) if base else None


def _analytics(cycles, platform: str) -> dict:
    """Payouts of one platform added up per outlet (all its cycles in the filters), plus a total column. Each column keeps the
    statement's sections and lines in the platform's own order, and the two bases the percentages use: net sales (the
    "Net order value" line) and gross sales (the "Gross order value" line, or net sales plus the discounts when a layout has none)."""
    order, cols = {}, {}  # section id -> {"label", "items": {label}}; outlet id -> column
    total = {"key": "total", "name": "Total", "city": "", "res_id": "", "orders": 0, "net_payout": Decimal(0), "sections": {}, "cycles": 0, "start": None, "end": None}

    def add(col, sections):
        for sec in sections:
            sid = sec.get("id") or sec.get("label")
            cs = col["sections"].setdefault(sid, {"value": Decimal(0), "items": {}})
            cs["value"] += _dec(sec.get("value"))
            for it in sec.get("items") or []:
                lab = it.get("label") or ""
                cs["items"][lab] = cs["items"].get(lab, Decimal(0)) + _dec(it.get("value"))

    for c in cycles:
        if c.platform_id != platform:
            continue
        for sec in c.breakdown or []:
            sid = sec.get("id") or sec.get("label")
            o = order.setdefault(sid, {"id": sid, "label": sec.get("label") or sid, "items": {}})
            for it in sec.get("items") or []:
                o["items"].setdefault(it.get("label") or "", None)
        o = c.outlet
        col = cols.setdefault(c.outlet_id, {"key": c.outlet_id, "name": o.area or o.outlet_name, "city": o.city,
                                            "res_id": (o.swiggy_id if platform == "swiggy" else o.zomato_id) or "", "orders": 0,
                                            "net_payout": Decimal(0), "sections": {}, "cycles": 0, "start": None, "end": None})
        for tgt in (col, total):
            tgt["orders"] += c.order_count or 0
            tgt["net_payout"] += _dec(c.net_payout)
            tgt["cycles"] += 1
            tgt["start"] = c.start_date if tgt["start"] is None else min(tgt["start"], c.start_date)
            tgt["end"] = c.end_date if tgt["end"] is None else max(tgt["end"], c.end_date)
        add(col, c.breakdown or [])
        add(total, c.breakdown or [])

    sections = [{"id": s["id"], "label": s["label"], "items": list(s["items"])} for s in order.values()]

    def finish(col):
        net_sec = next((s for s in sections if _is_net_section(s)), None)
        gross_sec = next((s for s in sections if _is_gross_section(s)), None)
        net = col["sections"].get(net_sec["id"], {}).get("value") if net_sec else None
        gross = col["sections"].get(gross_sec["id"], {}).get("value") if gross_sec else None
        if gross is None and net_sec:  # layouts without a gross line: net sales plus the discounts taken off it
            disc = sum((abs(v) for lab, v in col["sections"].get(net_sec["id"], {}).get("items", {}).items() if "discount" in lab.lower()), Decimal(0))
            gross = abs(net or 0) + disc
        net, gross = (gross if net is None else net), (net if gross is None else gross)  # a layout with only one of them uses it for both
        f = lambda d: None if d is None else float(abs(d).quantize(Decimal("0.01")))
        return {"key": col["key"], "name": col["name"], "city": col["city"], "res_id": col["res_id"], "orders": col["orders"],
                "cycles": col["cycles"], "start": col["start"], "end": col["end"], "net_payout": float(col["net_payout"].quantize(Decimal("0.01"))),
                "net_base": f(net), "gross_base": f(gross),
                "values": {sid: {"value": float(v["value"].quantize(Decimal("0.01"))),
                                 "items": {k: float(x.quantize(Decimal("0.01"))) for k, x in v["items"].items()}} for sid, v in col["sections"].items()}}

    columns, whole = sorted((finish(c) for c in cols.values()), key=lambda c: (-c["orders"], c["name"])), finish(total)
    if whole["gross_base"] and not any(_is_gross_section(s) for s in sections):
        sections.insert(0, {"id": GROSS_ROW, "label": GROSS_LABEL, "items": []})
        for c in (*columns, whole):
            c["values"][GROSS_ROW] = {"value": c["gross_base"] or 0, "items": {}}
    return {"platform": platform, "sections": sections, "columns": columns, "total": whole}


def _layout_key(c) -> str:
    """The statement layout a payout uses. Zomato and Swiggy change their statements from time to time, and lines of the old and
    new layout are not the same lines (different names, letters and bases), so they must never be added up or turned into
    percentages together. A layout is named by its first statement section without its letter: 'Net order value (A)' and
    'Net order value (A)' in a variant with extra lines are one layout; 'Gross order value (A)' is another."""
    first = (c.breakdown or [{}])[0]
    label = re.sub(r"\(.*?\)", "", str(first.get("label") or first.get("id") or "")).strip().lower()
    return re.sub(r"\s+", " ", label) or "none"


def _layouts(cycles) -> list[dict]:
    """The layouts present in these payouts, newest first, with the weeks each covers."""
    found: dict[str, dict] = {}
    for c in cycles:
        first = (c.breakdown or [{}])[0]
        name = re.sub(r"\s*\(.*?\)", "", str(first.get("label") or first.get("id") or "")).strip()
        L = found.setdefault(_layout_key(c), {"key": _layout_key(c), "name": name or "No statement lines", "cycles": 0, "from": c.start_date, "to": c.end_date})
        L["cycles"] += 1
        L["from"], L["to"] = min(L["from"], c.start_date), max(L["to"], c.end_date)
    return sorted(found.values(), key=lambda L: (L["to"], L["from"]), reverse=True)


def _pick_layout(request, layouts) -> str:
    wanted = request.query_params.get("alayout")
    return wanted if any(L["key"] == wanted for L in layouts) else (layouts[0]["key"] if layouts else "")


def _analytics_platform(request, cycles) -> str:
    wanted = request.query_params.get("aplatform")  # which platform's layout to show; "platform" is the page's own filter
    have = sorted({c.platform_id for c in cycles})
    return wanted if wanted in have else ("zomato" if "zomato" in have else (have[0] if have else "zomato"))


@api_view(["GET"])
def payout_analytics(request, brand_id):
    """Zomato-style payout analytics: outlets as columns, statement lines as rows, % of net or gross sales. Uses the
    same filters as the list (dates, outlets, status, search); ?platform= picks Zomato or Swiggy (their layouts differ)."""
    cycles = [c for c, _ in _listed(request, brand_id)]
    platform = _analytics_platform(request, cycles)
    of_platform = [c for c in cycles if c.platform_id == platform]
    layouts = _layouts(of_platform)
    layout = _pick_layout(request, layouts)  # one statement layout at a time, so every % is taken from lines of the same layout
    chosen = [c for c in of_platform if _layout_key(c) == layout]
    return Response({**_analytics(chosen, platform), "platforms": sorted({c.platform_id for c in cycles}), "layouts": layouts, "layout": layout})


@api_view(["GET"])
def payout_analytics_xlsx(request, brand_id):
    """The analytics view as Excel: S.No, particular, then amount and % for each outlet and for the total."""
    import io

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    cycles = [c for c, _ in _listed(request, brand_id)]
    platform = _analytics_platform(request, cycles)
    of_platform = [c for c in cycles if c.platform_id == platform]
    layouts = _layouts(of_platform)
    layout = _pick_layout(request, layouts)
    d = _analytics([c for c in of_platform if _layout_key(c) == layout], platform)
    layout_note = next((f" · {L['name']} format, {L['from']:%d %b} to {L['to']:%d %b %Y}" for L in layouts if L["key"] == layout and len(layouts) > 1), "")
    basis = "gross" if request.query_params.get("basis") == "gross" else "net"
    key = "gross_base" if basis == "gross" else "net_base"
    cols = d["columns"] + [d["total"]]
    name = "Swiggy" if platform == "swiggy" else "Zomato"
    wb = Workbook()
    ws = wb.active
    ws.title = f"{name} payout analytics"[:31]
    bold, head, grey = Font(bold=True), PatternFill("solid", fgColor="FFC000"), PatternFill("solid", fgColor="E7E6E6")
    money, pct = '#,##0.00;[Red]-#,##0.00', "0.00%"
    ws.append(["S.No", "Particular"] + [x for c in cols for x in (f"{c['name']}\n{c['city'] or ''}\n{c['res_id']}".strip(), "")])
    for i, c in enumerate(cols):
        ws.merge_cells(start_row=1, start_column=3 + 2 * i, end_row=1, end_column=4 + 2 * i)
    for cell in ws[1]:
        cell.font, cell.fill, cell.alignment = bold, head, Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 48
    ws.append([None, f"Payout breakup · % from {'gross' if basis == 'gross' else 'net'} sales{layout_note}"])
    ws["B2"].font = Font(bold=True, size=12)
    ws.append([None, "Selected cycles"] + [x for c in cols for x in (f"{c['start']:%d %b} – {c['end']:%d %b %Y}" if c["start"] else "", "")])
    ws.append([None, "Number of orders"] + [x for c in cols for x in (c["orders"], None)])
    ws.append([None, ""] + ["Amount", "%"] * len(cols))
    for cell in ws[5]:
        cell.font = bold

    def share(col, v):
        base = col[key]
        return (abs(v) / base) if base else None

    n = 0
    for sec in d["sections"]:
        ws.append([None, sec["label"]] + [x for c in cols for x in ((c["values"].get(sec["id"]) or {}).get("value", 0), share(c, (c["values"].get(sec["id"]) or {}).get("value", 0)))])
        r = ws.max_row
        for cell in ws[r]:
            cell.font, cell.fill = bold, grey
        for lab in sec["items"]:
            n += 1
            ws.append([n, f"    {lab}"] + [x for c in cols for x in (((c["values"].get(sec["id"]) or {}).get("items") or {}).get(lab, 0),
                                                                  share(c, ((c["values"].get(sec["id"]) or {}).get("items") or {}).get(lab, 0)))])
    ws.append([None, "Net payout"] + [x for c in cols for x in (c["net_payout"], share(c, c["net_payout"]))])
    for cell in ws[ws.max_row]:
        cell.font, cell.fill = bold, PatternFill("solid", fgColor="92D050")
    for r in range(6, ws.max_row + 1):
        for i in range(len(cols)):
            ws.cell(r, 3 + 2 * i).number_format = money
            ws.cell(r, 4 + 2 * i).number_format = pct
    ws.column_dimensions["A"].width = 7
    ws.column_dimensions["B"].width = 56
    for i in range(len(cols)):
        ws.column_dimensions[get_column_letter(3 + 2 * i)].width = 16
        ws.column_dimensions[get_column_letter(4 + 2 * i)].width = 10
    ws.freeze_panes = "C6"
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="payout-analytics-{name.lower()}.xlsx"'
    return resp
