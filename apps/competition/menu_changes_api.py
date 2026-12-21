"""Staff page 'Menu': what our outlets' menus lost or had changed, as found by the collector's 2-hourly look (collector/core/menus.py)."""

from datetime import timedelta

from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff

from .models import MenuChange, OutletMenu

SHOWN = 500
RECENT = timedelta(days=7)  # closed changes still listed this long


def gaps(items: dict) -> list[dict]:
    """The dishes showing without a photo or a description at the last look, however long they have been so."""
    dishes = []
    for item in (items or {}).values():
        pending = item.get("pending") or {}  # a loss seen once still has the old value here
        if "gone" in pending:
            continue
        photo, desc = not item.get("photo") or "photo" in pending, not item.get("desc") or "desc" in pending
        if photo or desc:
            dishes.append({"name": item.get("name", ""), "photo": photo, "desc": desc})
    return sorted(dishes, key=lambda d: (not d["photo"], d["name"]))


def _row(c: MenuChange) -> dict:
    return {"id": c.id, "platform": c.platform, "dish": c.dish, "kind": c.kind,
            "old": "" if c.kind in ("photo", "addon") else c.old, "new": c.new, "has_photo": bool(c.photo_type),
            "seen_at": c.seen_at, "fixed_at": c.fixed_at, "closed_how": c.closed_how}


def _overview() -> dict:
    """Every outlet listed on an app, with what is wrong on it: the page colours brands and outlets from this."""
    out = {}
    for o in BrandOutlet.objects.filter(is_active=True).select_related("brand").order_by("brand__name", "outlet_name"):
        if o.zomato_id or o.swiggy_id:
            out[o.id] = {"id": o.id, "brand_id": o.brand_id, "brand": o.brand.name, "name": o.display_name,
                         "checked_at": None, "no_photo": 0, "no_desc": 0, "changes": 0}
    menus = list(OutletMenu.objects.filter(outlet__is_active=True).select_related("outlet__brand"))
    for m in menus:  # a menu read for an outlet without a saved listing id still counts
        row = out.setdefault(m.outlet_id, {"id": m.outlet_id, "brand_id": m.outlet.brand_id, "brand": m.outlet.brand.name,
                                           "name": m.outlet.display_name, "checked_at": None, "no_photo": 0, "no_desc": 0, "changes": 0})
        missing = gaps(m.items)
        row["no_photo"] += sum(d["photo"] for d in missing)
        row["no_desc"] += sum(d["desc"] for d in missing)
        row["checked_at"] = max(filter(None, [row["checked_at"], m.checked_at]))
    for c in MenuChange.objects.filter(fixed_at__isnull=True).values("outlet_id").annotate(n=Count("id")).order_by():
        if c["outlet_id"] in out:
            out[c["outlet_id"]]["changes"] = c["n"]
    return {"outlets": list(out.values()), "last_check": max((m.checked_at for m in menus), default=None)}


@api_view(["GET"])
@permission_classes([IsStaff])
def menu_changes(request):
    """GET: every outlet with its counts. GET ?outlet=ID: that outlet's open changes, those closed this week, and per app the
    dishes without a photo or description."""
    outlet = request.query_params.get("outlet", "")
    if not outlet.isdigit():
        return Response(_overview())
    changes = MenuChange.objects.filter(outlet_id=outlet).defer("photo")
    apps = [{"platform": m.platform, "checked_at": m.checked_at, "dishes": gaps(m.items)}
            for m in OutletMenu.objects.filter(outlet_id=outlet).order_by("platform")]
    return Response({"apps": apps, "open": [_row(c) for c in changes.filter(fixed_at__isnull=True).order_by("-seen_at")[:SHOWN]],
                     "closed": [_row(c) for c in changes.filter(fixed_at__gte=timezone.now() - RECENT).order_by("-fixed_at")[:100]]})


@api_view(["POST"])
@permission_classes([IsStaff])
def menu_change_ok(request, change_id):
    """The change was meant: take it off the open list."""
    c = get_object_or_404(MenuChange.objects.defer("photo"), pk=change_id, fixed_at__isnull=True)
    MenuChange.objects.filter(pk=c.pk).update(fixed_at=timezone.now(), closed_how="ok")
    return Response({})


@api_view(["GET"])
@permission_classes([IsStaff])
def menu_change_photo(request, change_id):
    c = get_object_or_404(MenuChange, pk=change_id)
    if not c.photo or c.photo_type not in ("image/jpeg", "image/png", "image/webp", "image/avif", "image/gif"):
        raise Http404("No copy of this photo")
    res = HttpResponse(bytes(c.photo), content_type=c.photo_type)
    name = "".join(ch if ch.isalnum() else "-" for ch in c.dish)[:60].strip("-") or "photo"
    res["Content-Disposition"] = f'attachment; filename="{name}.{c.photo_type.split("/")[1]}"'
    return res
