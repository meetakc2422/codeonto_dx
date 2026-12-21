"""Consultations: Compass staff only. See the daily consultation each client was sent (it goes out on its own), preview a day,
switch clients on, and see whether earlier advice worked."""

from datetime import date, timedelta

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.outlets.models import Client
from apps.outlets.staff_api import IsStaff

from . import plans, service
from .models import Advice, Consultation, ConsultPlan, ConsultSetting


def _c(c: Consultation) -> dict:
    return {"id": c.id, "client_id": c.client_id, "client": c.client.name, "day": c.day.isoformat(), "status": c.status,
            "header": c.header, "text": c.text, "email_text": c.email_text, "findings": c.findings, "missing": c.missing,
            "funnel": c.funnel, "plan": c.plan, "plan_status": ConsultPlan.objects.filter(id=c.plan.get("id")).values_list("status", flat=True).first() if c.plan else None,
            "created_at": c.created_at, "sent_at": c.sent_at, "error": c.error, "tries": c.tries,
            "link": f"/c/{c.token}" if c.token else "", "link_live": bool(c.token) and service.is_live(c)}


@api_view(["GET"])
@permission_classes([IsStaff])
def consultations(request):
    """?day=YYYY-MM-DD (default: the latest day built) &client=ID (only that client; switched_on says whether it gets consultations)."""
    day = request.query_params.get("day")
    if day:
        day = date.fromisoformat(day)
    else:
        last = Consultation.objects.order_by("-day").values_list("day", flat=True).first()
        day = last or service.djtz.now().astimezone(service.IST).date() - timedelta(days=1)
    rows = Consultation.objects.filter(day=day).select_related("client")
    client = request.query_params.get("client")
    switched_on = None
    if client:
        rows = rows.filter(client_id=client)
        switched_on = ConsultSetting.objects.filter(client_id=client, is_active=True).exists()
    days = list(Consultation.objects.order_by("-day").values_list("day", flat=True).distinct()[:30])
    return Response({"day": day.isoformat(), "days": [d.isoformat() for d in days], "consultations": [_c(c) for c in rows], "switched_on": switched_on})


@api_view(["POST"])
@permission_classes([IsStaff])
def build(request):
    """{day, client?}: preview now, whatever the time. Nothing is sent; the daily run rebuilds and sends yesterday's."""
    day = date.fromisoformat(request.data.get("day") or (service.djtz.now().astimezone(service.IST).date() - timedelta(days=1)).isoformat())
    cid = request.data.get("client")
    if cid:
        clients = [get_object_or_404(Client, id=cid)]
    else:
        clients = [s.client for s in ConsultSetting.objects.filter(is_active=True).select_related("client")]
    said = []
    for client in clients:
        c = service.build(client, day, service.missing_data(client, day))
        said.append(f"{client.name}: " + (f"{len(c.findings)} findings" if c else "no figures for that day, or already sent"))
    return Response({"day": day.isoformat(), "said": said})


@api_view(["GET", "PUT"])
@permission_classes([IsStaff])
def settings_view(request):
    """GET: every active client and its setting. PUT {client, is_active, whatsapp, email, voice}."""
    if request.method == "PUT":
        client = get_object_or_404(Client, id=request.data.get("client"))
        s, _ = ConsultSetting.objects.get_or_create(client=client)
        if "is_active" in request.data:
            s.is_active = bool(request.data["is_active"])
        if request.data.get("voice") in ("en", "hi"):
            s.voice = request.data["voice"]
        for f in ("whatsapp", "email"):
            if f in request.data:
                setattr(s, f, str(request.data[f] or "").strip())
        s.full_clean()
        s.save()
    by_client = {s.client_id: s for s in ConsultSetting.objects.all()}
    rows = []
    for c in Client.objects.filter(is_active=True, is_demo=False).order_by("name"):
        s = by_client.get(c.id)
        rows.append({"client": c.id, "name": c.name, "is_active": bool(s and s.is_active),
                     "whatsapp": s.whatsapp if s else "", "email": s.email if s else "", "voice": s.voice if s else "en",
                     "contact_phone": c.contact_phone, "contact_email": c.contact_email})
    return Response({"clients": rows})


@api_view(["GET"])
@permission_classes([IsStaff])
def advice(request):
    """?days=30: advice given, newest first, with whether it worked."""
    days = max(1, min(180, int(request.query_params.get("days") or 30)))
    since = service.djtz.now().date() - timedelta(days=days)
    rows = (Advice.objects.filter(given_on__gte=since).filter(consultation__status="sent")
            .select_related("consultation__client", "outlet__brand"))
    return Response({"advice": [{"id": a.id, "client": a.consultation.client.name, "outlet": f"{a.outlet.brand.name} · {a.outlet.area or a.outlet.outlet_name}",
                                 "platform": a.platform, "rule": a.rule, "given_on": a.given_on.isoformat(), "due": a.due.isoformat(),
                                 "problem": a.problem, "action": a.action, "rupees": float(a.rupees) if a.rupees is not None else None,
                                 "result": a.result, "result_text": a.result_text} for a in rows]})


@api_view(["POST"])
@permission_classes([IsStaff])
def plan_action(request):
    """{plan, action: start | dismiss, date?}: start once the owner has made the change (default today); dismiss drops it."""
    plan = get_object_or_404(ConsultPlan, id=request.data.get("plan"))
    action = request.data.get("action")
    today = service.djtz.now().astimezone(service.IST).date()
    if action == "start" and plan.status == "proposed":
        try:
            plan.started_on = date.fromisoformat(request.data["date"]) if request.data.get("date") else today
        except ValueError:
            return Response({"detail": "Give the date as YYYY-MM-DD"}, status=400)
        plan.status = "running"
    elif action == "dismiss" and plan.status in ("proposed", "running"):
        plan.status, plan.finished_on = "dismissed", today
    else:
        return Response({"detail": "That plan can't be changed this way"}, status=400)
    plan.save()
    return Response({"status": plan.status, "started_on": plan.started_on})
