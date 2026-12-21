"""Staff page 'Menu': what our outlets' menus lost or had changed, as found by the collector's 2-hourly look (collector/core/menus.py)."""

from datetime import timedelta

from django.db.models import Count, Max
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.outlets.staff_api import IsStaff

from .models import MenuChange, OutletMenu

SHOWN = 500
RECENT = timedelta(days=7)  # closed changes still listed this long


def _row(c: MenuChange) -> dict:
    return {"id": c.id, "outlet": c.outlet.display_name, "brand": c.outlet.brand.name, "platform": c.platform, "dish": c.dish, "kind": c.kind,
            "old": "" if c.kind in ("photo", "addon") else c.old, "new": c.new, "has_photo": bool(c.photo_type),
            "seen_at": c.seen_at, "fixed_at": c.fixed_at, "closed_how": c.closed_how}


@api_view(["GET"])
@permission_classes([IsStaff])
def menu_changes(request):
    """GET ?brand=ID (without it, every brand): the open changes, the ones closed this week, and how many menus are watched."""
    changes = MenuChange.objects.select_related("outlet__brand").defer("photo")
    menus = OutletMenu.objects.all()
    brand = request.query_params.get("brand", "")
    if brand.isdigit():
        changes, menus = changes.filter(outlet__brand_id=brand), menus.filter(outlet__brand_id=brand)
    watched = menus.aggregate(menus=Count("id"), last=Max("checked_at"))
    waiting = changes.filter(fixed_at__isnull=True)
    return Response({"open": [_row(c) for c in waiting.order_by("-seen_at")[:SHOWN]], "open_total": waiting.count(),
                     "closed": [_row(c) for c in changes.filter(fixed_at__gte=timezone.now() - RECENT).order_by("-fixed_at")[:100]],
                     "watched": watched["menus"], "last_check": watched["last"]})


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
