"""Dining payouts for the Reconciliation page: what Zomato's consolidated dining report says each dining outlet earned,
what it kept as commission, and what is paid, pending or carried forward."""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Count, Max, Min, Sum
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.outlets.access import get_brand, in_scope, outlet_ids
from apps.outlets.models import BrandOutlet

from .models import DiningAdLine as Ad, DiningPayoutTransaction as Tx

ZERO = Decimal("0")
PAID = {"SETTLED", "PAID", "PROCESSED", "COMPLETED"}


def _f(x) -> float:
    return float(x or ZERO)


@api_view(["GET"])
def brand_dining_payouts(request, brand_id):
    get_brand(request.user, brand_id)
    outlets = in_scope(BrandOutlet.objects.filter(brand_id=brand_id, is_active=True, zomato__is_dining=True), request.user, "id")
    ids = outlet_ids(request.query_params.get("outlet_id"))
    if ids:
        outlets = outlets.filter(id__in=ids)
    outlets = list(outlets.select_related("brand"))
    qs = Tx.objects.filter(outlet__in=outlets)
    start, end = request.query_params.get("start"), request.query_params.get("end")
    if start:
        qs = qs.filter(occurred_at__date__gte=start)
    if end:
        qs = qs.filter(occurred_at__date__lte=end)

    ads = Ad.objects.filter(outlet__in=outlets)
    if start:
        ads = ads.filter(line_date__gte=start)
    if end:
        ads = ads.filter(line_date__lte=end)
    campaign = request.query_params.get("campaign")
    if campaign:  # the lines behind one campaign
        sel = ads.filter(campaign_id=campaign)
        return Response({"ad_lines": [{"order": a.order_id, "date": a.line_date, "kind": a.kind, "amount": _f(a.amount), "status": a.settlement_status,
                                       "utr": a.utr_number, "outlet": a.outlet.display_name if a.outlet else a.res_id}
                                      for a in sel.select_related("outlet__brand").order_by("-line_date")[:500]], "count": sel.count()})
    utr, status, of = request.query_params.get("utr"), request.query_params.get("status"), request.query_params.get("of")
    if utr or status or of:  # the bills behind one settlement (bank reference), one status (e.g. PENDING) or one outlet
        sel = qs.filter(utr_number=utr) if utr else qs.filter(settlement_status__iexact=status) if status else qs.filter(outlet_id=of)
        return Response({"bills": [{"id": t.transaction_id, "outlet": t.outlet.display_name if t.outlet else t.res_id, "at": t.occurred_at,
                                    "type": t.transaction_type, "discount_type": t.discount_type, "bill": _f(t.bill_amount), "cover_charge": _f(t.cover_charge),
                                    "commission": _f(t.commission_amount), "tax": _f(t.tax_on_commission), "adjustment": _f(t.adjustment),
                                    "net": _f(t.net_receivable), "status": t.settlement_status, "utr": t.utr_number, "remarks": t.remarks}
                                   for t in sel.select_related("outlet__brand").order_by("-occurred_at")[:500]],
                         "count": sel.count()})

    def totals(q):
        a = q.aggregate(n=Count("id"), bill=Sum("bill_amount"), commission=Sum("commission_amount"), tax=Sum("tax_on_commission"),
                        net=Sum("net_receivable"), first=Min("occurred_at"), last=Max("occurred_at"))
        return {"bills": a["n"], "bill_amount": _f(a["bill"]), "commission": _f(a["commission"]), "tax": _f(a["tax"]), "net_receivable": _f(a["net"]),
                "first": a["first"], "last": a["last"]}

    by_status = defaultdict(lambda: {"bills": 0, "net": 0.0})
    for r in qs.values("settlement_status").annotate(n=Count("id"), net=Sum("net_receivable")):
        s = (r["settlement_status"] or "UNKNOWN").upper()
        by_status[s]["bills"] += r["n"]; by_status[s]["net"] += _f(r["net"])
    rows = []
    for bo in outlets:
        o = qs.filter(outlet=bo)
        t = totals(o)
        paid = _f(o.filter(settlement_status__in=list(PAID) + [s.lower() for s in PAID]).aggregate(x=Sum("net_receivable"))["x"])
        rows.append({"outlet_id": bo.id, "name": bo.display_name, "res_id": bo.zomato_id, **t, "paid": paid, "unpaid": round(t["net_receivable"] - paid, 2)})
    settlements = [{"utr": r["utr_number"], "date": r["settlement_date"], "bills": r["n"], "amount": _f(r["net"])}
                   for r in qs.exclude(utr_number="").values("utr_number", "settlement_date").annotate(n=Count("id"), net=Sum("net_receivable")).order_by("-settlement_date")[:50]]
    recent = [{"id": t.transaction_id, "outlet": t.outlet.display_name if t.outlet else t.res_id, "at": t.occurred_at, "type": t.transaction_type,
               "bill": _f(t.bill_amount), "discount_type": t.discount_type, "commission": _f(t.commission_amount), "net": _f(t.net_receivable),
               "status": t.settlement_status, "utr": t.utr_number} for t in qs.select_related("outlet__brand").order_by("-occurred_at")[:100]]
    deducted = _f(ads.filter(kind="DEDUCTION").aggregate(x=Sum("amount"))["x"])
    credited = _f(ads.filter(kind="ADDITION").aggregate(x=Sum("amount"))["x"])
    ad_by_outlet = {r["outlet_id"]: r for r in ads.values("outlet_id").annotate(n=Count("id"), net=Sum("amount"))}
    for row in rows:
        a = ad_by_outlet.get(row["outlet_id"])
        row["ads_net"] = _f(a["net"]) if a else 0.0
        row["after_ads"] = round(row["net_receivable"] + row["ads_net"], 2)
    campaigns = [{"campaign_id": r["campaign_id"], "lines": r["n"], "amount": _f(r["net"]), "first": r["a"], "last": r["b"]}
                 for r in ads.values("campaign_id").annotate(n=Count("id"), net=Sum("amount"), a=Min("line_date"), b=Max("line_date")).order_by("net")[:100]]
    ads_block = {"deducted": deducted, "credited": credited, "net": round(deducted + credited, 2), "lines": ads.count(), "campaigns": campaigns,
                 "after_ads": round(_f(qs.aggregate(x=Sum("net_receivable"))["x"]) + deducted + credited, 2)}
    return Response({"has_dining": bool(outlets), "ads": ads_block, "summary": totals(qs), "by_status": dict(by_status), "outlets": rows, "settlements": settlements, "recent": recent})


# ---- Monthly summary: one row per outlet and month, as the brands' own payout sheets lay it out ----
GST = Decimal("1.18")  # Zomato charges 18% GST on ads; its ad lines are the amount with the tax
ADVANCE_REVERSE = "ADVANCE_REVERSE"  # Zomato paid each bill's money in advance, then takes it back on the settlement: not an ad, and nets to zero


def has_report_bills(user, brand_id) -> bool:
    """Bills from the consolidated report for one of this brand's outlets the user can see (shows the Dining side of Reconciliation)."""
    return Tx.objects.filter(outlet__in=in_scope(BrandOutlet.objects.filter(brand_id=brand_id, is_active=True), user, "id")).exists()


def _pct(part, whole):
    return round(float(part) / float(whole) * 100, 2) if whole else None


def _monthly(request, brand_id) -> dict:
    """Bills from Zomato's consolidated dining report (zomato.dining_payouts), added up per outlet and calendar month of the bill.
    Gross = bill amount; Discounts = instant discount; Net = Gross − Discounts (what commission is charged on); Ads + Tax = the
    ad lines of the month (charges less credits); Bank credit = what the bills earned after commission and its tax, less the ads.
    Payout % of net and of gross = Bank credit ÷ Net and ÷ Gross."""
    from django.db.models.functions import TruncMonth

    get_brand(request.user, brand_id)
    outlets = in_scope(BrandOutlet.objects.filter(brand_id=brand_id, is_active=True), request.user, "id")
    ids = outlet_ids(request.query_params.get("outlet_id"))
    if ids:
        outlets = outlets.filter(id__in=ids)
    outlets = {o.id: o for o in outlets.select_related("brand")}
    start, end = request.query_params.get("start"), request.query_params.get("end")
    bills = Tx.objects.filter(outlet_id__in=outlets)
    ads = Ad.objects.filter(outlet_id__in=outlets).exclude(order_id=ADVANCE_REVERSE)
    if start:
        bills, ads = bills.filter(occurred_at__date__gte=start), ads.filter(line_date__gte=start)
    if end:
        bills, ads = bills.filter(occurred_at__date__lte=end), ads.filter(line_date__lte=end)

    cells: dict[tuple, dict] = {}
    blank = lambda: {"bills": 0, "gross": ZERO, "discounts": ZERO, "commission": ZERO, "tax": ZERO, "earned": ZERO, "ads_tax": ZERO}
    for r in (bills.annotate(m=TruncMonth("occurred_at")).values("outlet_id", "m")
              .annotate(n=Count("id"), gross=Sum("bill_amount"), disc=Sum("instant_discount"), com=Sum("commission_amount"),
                        tax=Sum("tax_on_commission"), earned=Sum("net_receivable"))):
        c = cells.setdefault((r["outlet_id"], r["m"].date()), blank())
        c.update(bills=r["n"], gross=r["gross"] or ZERO, discounts=r["disc"] or ZERO, commission=r["com"] or ZERO, tax=r["tax"] or ZERO,
                 earned=r["earned"] or ZERO)
    for r in ads.annotate(m=TruncMonth("line_date")).values("outlet_id", "m").annotate(x=Sum("amount")):
        cells.setdefault((r["outlet_id"], r["m"]), blank())["ads_tax"] = -(r["x"] or ZERO)  # charges are negative lines

    def finish(c: dict) -> dict:
        net = c["gross"] - c["discounts"]
        bank = c["earned"] - c["ads_tax"]
        return {"bills": c["bills"], "gross": _f(c["gross"]), "discounts": _f(c["discounts"]), "discount_pct": _pct(c["discounts"], c["gross"]),
                "net": _f(net), "ads_tax": _f(c["ads_tax"]), "ads": round(float(c["ads_tax"] / GST), 2), "ads_pct": _pct(c["ads_tax"], net),
                "commission": _f(c["commission"]), "tax_on_commission": _f(c["tax"]), "bank_credit": _f(bank),
                "net_payout_pct": _pct(bank, net), "gross_payout_pct": _pct(bank, c["gross"])}

    rows, total = [], blank()
    for (oid, month), c in sorted(cells.items(), key=lambda kv: (outlets[kv[0][0]].brand.name.lower(), outlets[kv[0][0]].display_name.lower(), kv[0][0], kv[0][1])):
        o = outlets[oid]
        rows.append({"outlet_id": oid, "brand": o.brand.name, "outlet": o.area or o.outlet_name or o.display_name, "res_id": o.zomato_id or "",
                     "month": month, "platform": "Zomato dining", **finish(c)})
        for k in total:
            total[k] += c[k]
    last = bills.aggregate(x=Max("updated_at"))["x"]
    return {"rows": rows, "total": finish(total), "updated": last}


@api_view(["GET"])
def brand_dining_monthly(request, brand_id):
    return Response(_monthly(request, brand_id))


@api_view(["GET"])
def brand_dining_monthly_xlsx(request, brand_id):
    """The monthly summary as Excel, in the columns of the brands' payout sheets."""
    import io

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    d = _monthly(request, brand_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Dining payouts by month"
    head = ["Brand", "Subzone", "Res ID", "Month", "Platform", "Bills", "Gross Sales", "Discounts", "Discount %", "Net Sales (Gross-Discount)",
            "Ads+Tax", "Ads", "Ads% from NOV", "Commissions", "Tax on Comm.", "Bank Credit", "NOV Payout%", "GOV Payout %"]
    ws.append(head)
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 34
    pc = lambda v: None if v is None else v / 100

    def line(label_cols, r):
        ws.append([*label_cols, r["bills"], r["gross"], r["discounts"], pc(r["discount_pct"]), r["net"], r["ads_tax"], r["ads"], pc(r["ads_pct"]),
                   r["commission"], r["tax_on_commission"], r["bank_credit"], pc(r["net_payout_pct"]), pc(r["gross_payout_pct"])])

    for r in d["rows"]:
        line([r["brand"], r["outlet"], r["res_id"], r["month"].strftime("%b %Y"), r["platform"]], r)
    line(["Total", "", "", "", ""], d["total"])
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)
    for row in ws.iter_rows(min_row=2):
        for i, cell in enumerate(row):
            if head[i].endswith("%") or head[i] == "Ads% from NOV":
                cell.number_format = "0.00%"
            elif i >= 6:
                cell.number_format = "#,##0;[Red]-#,##0"
    for i, w in enumerate([18, 26, 12, 10, 14, 8] + [13] * 12, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    ws.freeze_panes = "F2"
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="dining-payouts-by-month.xlsx"'
    return resp
