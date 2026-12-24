"""Staff page "Reports control": the evening sales report on WhatsApp (see internal_reports.py): switch on/off, set the time, pick who gets
it and for which brands, see each person's message, send a test, see what went out. Staff only."""
import re
from datetime import time

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from apps.outlets.access import is_staff
from apps.outlets.models import Brand

from . import internal_reports as ir
from .models import InternalReport, InternalReportRecipient
from .notify import IST


def _staff(request):
    if not is_staff(request.user):
        raise PermissionDenied("Only SocialSpork staff can manage reports.")


def _report(slug: str) -> InternalReport:
    ir.reports()
    try:
        return InternalReport.objects.get(slug=slug)
    except InternalReport.DoesNotExist:
        raise NotFound("No such report") from None


def _phone(value) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return "91" + digits if len(digits) == 10 else digits


def _snap(f: dict | None) -> dict:
    if not f:
        return {"read": False}
    return {"read": True, "taken_at": f["taken_at"], "outlets": f["outlets"], "trading": f["trading"], "sales": round(f["sales"]),
            "orders": f["orders"], "evening": ir.fresh(f), "whole": ir.whole(f), "expected": f["expected"]}


def _row(r: InternalReport, today) -> dict:
    c = ir.compose(today)
    return {"slug": r.slug, "name": r.name, "is_active": r.is_active, "send_time": r.send_time.strftime("%H:%M"),
            "recipients": [{"id": p.id, "name": p.name, "phone": p.phone, "is_active": p.is_active, "all_brands": p.all_brands,
                            "brands": [{"id": b.id, "name": b.name} for b in p.brands.all()]} for p in r.recipients.prefetch_related("brands").order_by("id")],
            "preview": c["preview"], "zomato": _snap(c["zomato"]), "swiggy": _snap(c["swiggy"]),
            "history": [{"day": s.day, "phone": s.phone, "status": s.status, "error": s.error, "at": s.created_at} for s in r.sends.all()[:20]],
            "collector_time": "19:50"}


@api_view(["GET"])
def reports_control(request):
    _staff(request)
    today = timezone.now().astimezone(IST).date()
    brands = Brand.objects.filter(is_active=True).select_related("client").order_by("client__name", "name")
    return Response({"reports": [_row(r, today) for r in ir.reports()], "today": today,
                     "brands": [{"id": b.id, "name": b.name, "client": b.client.name} for b in brands]})


def _picked(data) -> tuple[bool, list[int]] | None:
    """(every brand?, brand ids) from the request; None when neither was chosen, so nobody gets every brand by accident."""
    ids = data.get("brands") if isinstance(data.get("brands"), list) else []
    ids = list(Brand.objects.filter(is_active=True, id__in=[i for i in ids if str(i).isdigit()]).values_list("id", flat=True))
    if data.get("all_brands") is True:
        return True, []
    return (False, ids) if ids else None


PICK = "Pick the brands this number gets, or choose All brands."


@api_view(["PATCH"])
def report_update(request, slug: str):
    _staff(request)
    r, d = _report(slug), request.data
    if "is_active" in d:
        r.is_active = bool(d["is_active"])
    if d.get("send_time"):
        try:
            h, m = str(d["send_time"]).split(":")[:2]
            r.send_time = time(int(h), int(m))
        except (ValueError, TypeError):
            return Response({"detail": "Enter the time as HH:MM, e.g. 20:00"}, status=400)
    if r.is_active and not r.recipients.filter(is_active=True).exists():
        return Response({"detail": "Add at least one WhatsApp number before switching this on."}, status=400)
    r.updated_by = request.user.get_username()
    r.save()
    return Response(_row(r, timezone.now().astimezone(IST).date()))


@api_view(["POST"])
def report_recipient_add(request, slug: str):
    _staff(request)
    r = _report(slug)
    phone = _phone(request.data.get("phone"))
    if len(phone) < 11:
        return Response({"detail": "Enter the WhatsApp number with country code, e.g. 919876543210"}, status=400)
    picked = _picked(request.data)
    if not picked:
        return Response({"detail": PICK}, status=400)
    with transaction.atomic():
        p, _ = InternalReportRecipient.objects.update_or_create(report=r, phone=phone, defaults={
            "name": str(request.data.get("name") or "")[:120].strip(), "is_active": True, "all_brands": picked[0]})
        p.brands.set(picked[1])
    return Response(_row(r, timezone.now().astimezone(IST).date()), status=201)


def _person(r: InternalReport, recipient_id: int) -> InternalReportRecipient:
    try:
        return r.recipients.get(pk=recipient_id)
    except InternalReportRecipient.DoesNotExist:
        raise NotFound("That number is no longer on the list") from None


@api_view(["POST"])
def report_recipient_message(request, slug: str, recipient_id: int):
    """The message this person would get now, with a working link to their PDF. Sends nothing."""
    _staff(request)
    c = ir.message_for(_person(_report(slug), recipient_id))
    return Response({"message": c["preview"], "pdf": c["params"][4]} if c else {"detail": PICK}, status=200 if c else 400)


@api_view(["PATCH", "DELETE"])
def report_recipient(request, slug: str, recipient_id: int):
    """Change which brands a number gets, or take it off the list."""
    _staff(request)
    r = _report(slug)
    if request.method == "PATCH":
        p, picked = _person(r, recipient_id), _picked(request.data)
        if not picked:
            return Response({"detail": PICK}, status=400)
        with transaction.atomic():
            p.all_brands = picked[0]
            p.save(update_fields=["all_brands"])
            p.brands.set(picked[1])
        return Response(_row(r, timezone.now().astimezone(IST).date()))
    r.recipients.filter(pk=recipient_id).delete()
    if r.is_active and not r.recipients.filter(is_active=True).exists():
        r.is_active = False
        r.save(update_fields=["is_active"])
    return Response(_row(r, timezone.now().astimezone(IST).date()))


@api_view(["POST"])
def report_test(request, slug: str):
    """Send the latest figures to one of the report's numbers now."""
    _staff(request)
    r = _report(slug)
    phone = _phone(request.data.get("phone"))
    if not r.recipients.filter(phone=phone).exists():
        return Response({"detail": "Send tests only to numbers on the list."}, status=400)
    error = ir.send_test(r, phone)
    if error:
        return Response({"detail": f"WhatsApp refused it: {error}"}, status=502)
    return Response(_row(r, timezone.now().astimezone(IST).date()))
