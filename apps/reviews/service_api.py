"""Staff page: which outlets (Zomato by res ID, Swiggy by restaurant id) get automatic review replies. Staff only; no row means no replies."""
import re

from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.outlets.access import is_staff
from apps.outlets.models import BrandOutlet

from .models import ReplyService


def _staff(request):
    if not is_staff(request.user):
        raise PermissionDenied("Only Codeonto staff can manage the reply service.")


PLATFORMS = ("zomato", "swiggy")


def _platform(value) -> str:
    return value if value in PLATFORMS else "zomato"


def _outlets(platform: str = "zomato") -> dict[str, dict]:
    """Every mapped outlet of the platform by its id there, so a row can show which outlet it is (for reading only)."""
    rows = BrandOutlet.objects.filter(is_active=True, **{f"{platform}__isnull": False}).select_related("brand__client")
    return {getattr(o, f"{platform}_id"): {"name": f"{o.brand.name} · {o.area or o.outlet_name}", "city": o.city, "client": o.brand.client.name,
                          "brand": o.brand.name, "place": o.area or o.outlet_name} for o in rows}


def _row(r: ReplyService, outlets: dict) -> dict:
    o = outlets.get(r.res_id)
    return {"id": r.id, "res_id": r.res_id, "outlet": o["name"] if o else "Not mapped to an outlet", "city": o["city"] if o else "",
            "client": o["client"] if o else "", "mapped": bool(o), "mode": r.mode, "hold_risky": r.hold_risky,
            "instructions": r.instructions, "sign_off": r.sign_off, "low_rating_contact": r.low_rating_contact, "max_per_day": r.max_per_day, "is_active": r.is_active, "enabled_by": r.enabled_by,
            "updated_at": r.updated_at}


@api_view(["GET", "POST"])
def reply_service(request):
    _staff(request)
    d = request.data if request.method == "POST" else request.query_params
    platform = _platform(d.get("platform"))
    outlets = _outlets(platform)
    if request.method == "POST":
        raw = d.get("res_ids") if isinstance(d.get("res_ids"), list) else re.split(r"[\s,;]+", str(d.get("res_ids") or d.get("res_id") or ""))
        ids = list(dict.fromkeys(str(x).strip() for x in raw if str(x).strip()))
        if not ids:
            return Response({"detail": f"Enter at least one {platform.title()} {'res ID' if platform == 'zomato' else 'restaurant id'}"}, status=400)
        unknown = [i for i in ids if i not in outlets]
        if unknown and not d.get("allow_unmapped"):
            return Response({"detail": f"Not mapped to any outlet: {', '.join(unknown[:15])}{' …' if len(unknown) > 15 else ''}. Map them on Brands & Outlets first.",
                             "unknown": unknown}, status=400)
        mode = d.get("mode") if d.get("mode") in dict(ReplyService.MODES) else "manual"
        saved = []
        for res_id in ids:
            row, _ = ReplyService.objects.update_or_create(platform=platform, res_id=res_id, defaults={
                "mode": mode, "hold_risky": bool(d.get("hold_risky", True)), "instructions": str(d.get("instructions") or "")[:2000],
                "sign_off": str(d["sign_off"])[:200].strip() if d.get("sign_off") is not None else ReplyService.SIGN_OFF,
                "low_rating_contact": " ".join(str(d.get("low_rating_contact") or "").split())[:400],
                "max_per_day": max(1, min(int(d.get("max_per_day") or 60), 500)), "is_active": bool(d.get("is_active", True)),
                "enabled_by": request.user.get_username()})
            saved.append(_row(row, outlets))
        return Response({"saved": saved}, status=201)
    rows = list(ReplyService.objects.filter(platform=platform))
    listed = {r.res_id for r in rows}
    choices = sorted(({"res_id": k, **v, "listed": k in listed} for k, v in outlets.items()),
                     key=lambda o: (o["client"].lower(), o["brand"].lower(), o["place"].lower()))
    return Response({"rows": [_row(r, outlets) for r in rows], "outlets": choices})  # outlets: what the picker offers


@api_view(["DELETE"])
def reply_service_delete(request, row_id: int):
    _staff(request)
    ReplyService.objects.filter(pk=row_id).delete()
    return Response({"ok": True})
