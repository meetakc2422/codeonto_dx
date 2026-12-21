from datetime import date, timedelta

from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.billing.access import require_module
from apps.outlets.access import get_brand, in_scope, require_outlet_edit, outlet_ids

from . import insights, zomato_actions
from .links import reviews_for_complaints
from .models import Complaint

# the platform's response window ends within this many hours: shown as "expiring soon"
EXPIRING_HOURS = 6


def _json(c: Complaint, reviews=None) -> dict:
    return {"review": (reviews or {}).get(c.id), "id": c.id, "platform": c.platform_id, "outlet_id": c.outlet_id, "outlet_name": c.outlet.display_name,
            "order_id": c.order_id, "issue_type": c.issue_type, "issue_detail": c.issue_detail, "items": c.items,
            "customer_name": c.customer_name, "customer_context": c.customer_context, "platform_status": c.platform_status,
            "resolution": c.resolution, "refund_amount": float(c.refund_amount) if c.refund_amount is not None else None,
            "raised_at": c.raised_at, "expires_at": c.expires_at, "status": c.status, "note": c.note,
            "assigned_to": (c.assigned_to.get_full_name() or c.assigned_to.username) if c.assigned_to else None,
            "resolved_at": c.resolved_at}


def _filtered(request, brand_id, prior=False):
    """The complaints in view; prior=True gives the period just before it, of the same length, for "up or down"."""
    require_module(request.user, get_brand(request.user, brand_id), "tickets")
    qp = request.query_params
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    if prior:
        span = end - start + timedelta(days=1)
        start, end = start - span, start - timedelta(days=1)
    qs = in_scope(Complaint.objects.filter(outlet__brand_id=brand_id, raised_at__date__range=(start, end)), request.user)
    if outlet_ids(qp.get("outlet_id")):
        qs = qs.filter(outlet_id__in=outlet_ids(qp.get("outlet_id")))
    if qp.get("platform"):
        qs = qs.filter(platform_id=qp["platform"])
    return qs, qp


def _listed(request, brand_id):
    """The complaints the list shows for these filters (the page and the Excel download share this)."""
    qs, qp = _filtered(request, brand_id)
    if qp.get("status"):
        qs = qs.filter(status=qp["status"])
    if qp.get("issue_type"):
        qs = qs.filter(issue_type=qp["issue_type"])
    if qp.get("q"):
        q = qp["q"]
        qs = qs.filter(Q(issue_detail__icontains=q) | Q(items__icontains=q) | Q(order_id__icontains=q) | Q(customer_name__icontains=q))
    return qs, qp


@api_view(["GET"])
def brand_complaints(request, brand_id):
    qs, qp = _listed(request, brand_id)
    offset, limit = int(qp.get("offset", 0)), min(int(qp.get("limit", 25)), 200)
    page = list(qs.select_related("outlet__brand", "assigned_to")[offset:offset + limit])
    reviews = reviews_for_complaints(request.user, get_brand(request.user, brand_id), page)  # the review of the same order, if the client has that page
    return Response([_json(c, reviews) for c in page])


@api_view(["GET"])
def complaints_summary(request, brand_id):
    qs, _ = _filtered(request, brand_id)
    now = timezone.now()
    totals = qs.aggregate(total=Count("id"), open=Count("id", filter=Q(status="open")),
                          in_progress=Count("id", filter=Q(status="in_progress")),
                          resolved=Count("id", filter=Q(status="resolved")), refunds=Sum("refund_amount"),
                          expiring=Count("id", filter=~Q(status="resolved") & Q(expires_at__gt=now,
                                                                              expires_at__lte=now + timedelta(hours=EXPIRING_HOURS))))
    totals["refunds"] = float(totals["refunds"] or 0)
    insight = insights.build(qs.values_list("items", "issue_type", "issue_detail", "customer_context", "refund_amount", "outlet_id").iterator())
    return Response({
        **totals, **insight, "previous_total": _filtered(request, brand_id, prior=True)[0].count(),
        "by_issue": [{"issue_type": r["issue_type"] or "other", "count": r["count"], "refunds": float(r["refunds"] or 0)}
                     for r in qs.values("issue_type").annotate(count=Count("id"), refunds=Sum("refund_amount")).order_by("-count")],
        "by_outlet": [{"outlet_id": r["outlet_id"], "count": r["count"], "open": r["open"], "refunds": float(r["refunds"] or 0)}
                      for r in qs.values("outlet_id").annotate(count=Count("id"), open=Count("id", filter=~Q(status="resolved")),
                                                               refunds=Sum("refund_amount")).order_by("-count")[:20]],
    })


@api_view(["PATCH"])
def update_complaint(request, complaint_id):
    """The client's ticket on a complaint: {status?, note?}. Moving it to in_progress assigns it to whoever did."""
    c = get_object_or_404(Complaint.objects.select_related("outlet__brand", "assigned_to"), pk=complaint_id)
    require_module(request.user, get_brand(request.user, c.outlet.brand_id), "tickets")
    require_outlet_edit(request.user, c.outlet_id)
    status = request.data.get("status")
    if status is not None:
        if status not in dict(Complaint.STATUS_CHOICES):
            return Response({"detail": "Unknown status"}, status=400)
        if status == "in_progress" and not c.assigned_to_id:
            c.assigned_to = request.user
        c.resolved_at = timezone.now() if status == "resolved" else None
        c.status = status
    if "note" in request.data:
        c.note = (request.data.get("note") or "").strip()[:5000]
    c.save()
    return Response(_json(c))


def _answerable(request, complaint_id) -> Complaint:
    c = get_object_or_404(Complaint.objects.select_related("outlet__brand", "outlet__zomato__account"), pk=complaint_id, platform_id="zomato")
    require_module(request.user, get_brand(request.user, c.outlet.brand_id), "tickets")
    require_outlet_edit(request.user, c.outlet_id)
    return c


@api_view(["GET"])
def zomato_complaint(request, complaint_id):
    """What can be done with this complaint right now, read live from Zomato, and what has been done from here."""
    c = _answerable(request, complaint_id)
    history = [{"kind": a.kind, "status": a.status, "by": a.by, "at": a.created_at, "amount": a.payload.get("amount"),
                "reason": a.payload.get("description")} for a in c.actions.all()[:10]]
    try:
        now = zomato_actions.live(c)
    except zomato_actions.Refused as e:
        return Response({"detail": str(e), "history": history}, status=409)
    num = lambda v: float(v) if v is not None else None
    return Response({"state": now["state"], "requested": num(now["requested"]), "options": [num(x) for x in now["options"]],
                     "min": num(now["min"]), "max": num(now["max"]), "issues_on_order": now["issues_on_order"],
                     "reasons": zomato_actions.REASONS, "live": zomato_actions.enabled(), "history": history})


@api_view(["POST"])
def zomato_complaint_action(request, complaint_id):
    """{action: "refund", amount} or {action: "dismiss", reason, text}. Money: see zomato_actions for the safeguards."""
    c = _answerable(request, complaint_id)
    kind = request.data.get("action")
    if kind not in ("refund", "dismiss"):
        return Response({"detail": "Unknown action"}, status=400)
    try:
        result = zomato_actions.send(c, kind, request.user, amount=request.data.get("amount"),
                                     reason=request.data.get("reason"), text=request.data.get("text") or "")
    except zomato_actions.Refused as e:
        return Response({"detail": str(e)}, status=409)
    return Response(result)


@api_view(["GET"])
def brand_complaints_xlsx(request, brand_id):
    """Every complaint matching the filters on the Complaints page (no paging), as Excel."""
    import io

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    qs, _ = _listed(request, brand_id)
    brand = get_brand(request.user, brand_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Complaints"
    ws.append(["Raised", "Outlet", "Platform", "Order ID", "Issue", "Details", "Items", "Customer", "Refund", "Platform status",
               "Resolution", "Response window ends", "Ticket status", "Assigned to", "Resolved", "Note"])
    for c in ws[1]:
        c.font = Font(bold=True)

    def naive(d):
        return d.replace(tzinfo=None) if d else None

    for c in qs.select_related("outlet__brand", "assigned_to").order_by("-raised_at")[:20000]:
        ws.append([naive(c.raised_at), c.outlet.display_name, c.platform_id, c.order_id, c.issue_type or "", c.issue_detail or "", c.items or "",
                   c.customer_name or "", float(c.refund_amount) if c.refund_amount is not None else None, c.platform_status or "",
                   c.resolution or "", naive(c.expires_at), c.status, (c.assigned_to.get_full_name() or c.assigned_to.username) if c.assigned_to else "",
                   naive(c.resolved_at), c.note or ""])
    for col, w in zip("ABCDEFGHIJKLMNOP", (18, 42, 10, 18, 16, 60, 40, 22, 10, 16, 20, 18, 12, 18, 18, 40)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for i in (0, 11, 14):
            row[i].number_format = "dd mmm yyyy hh:mm"
        row[5].alignment = row[15].alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{brand.name} complaints.xlsx"'.replace("/", "-")
    return resp
