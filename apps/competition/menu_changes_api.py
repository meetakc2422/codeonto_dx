"""Staff page 'Menu': what our outlets' menus lost or had changed, as found by the collector's 2-hourly look (collector/core/menus.py)."""

from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.alerts.internal_reports import team_brands
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.outlets.staff_api import IsStaff

from .models import PLATFORMS, MenuChange, MenuNote, MenuWatch, OutletMenu, TeamNumber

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
    """Every watched outlet with what is wrong on it: the page colours brands and outlets from this."""
    out = {}
    watched = MenuWatch.objects.values("outlet_id")
    for o in BrandOutlet.objects.filter(is_active=True, id__in=watched).select_related("brand").order_by("brand__name", "outlet_name"):
        out[o.id] = {"id": o.id, "brand_id": o.brand_id, "brand": o.brand.name, "name": o.display_name,
                     "checked_at": None, "no_photo": 0, "no_desc": 0, "changes": 0, "apps": {}, "zomato_score": None}
    menus = list(OutletMenu.objects.filter(outlet_id__in=out))
    # Zomato's own menu score, the latest the collector saved for each outlet (what top restaurants nearby score comes with it)
    from apps.consult.models import ZomatoMenuScore

    for m in ZomatoMenuScore.objects.filter(outlet_id__in=out).order_by("-day"):
        if not out[m.outlet_id].get("zomato_score"):
            out[m.outlet_id]["zomato_score"] = {"score": m.score, "top": m.area_top, "day": m.day}
    # per app: when it was last read, and how many watched outlets that have a listing there have never given a menu (closed, not live, or not placed)
    checked = {}
    for m in menus:
        checked[m.platform] = max(filter(None, [checked.get(m.platform), m.checked_at]))
    have = {(m.outlet_id, m.platform) for m in menus}
    unread = {"zomato": 0, "swiggy": 0}
    for o in BrandOutlet.objects.filter(id__in=out).values("id", "zomato_id", "swiggy_id"):
        for platform, listing in (("zomato", o["zomato_id"]), ("swiggy", o["swiggy_id"])):
            unread[platform] += bool(listing) and (o["id"], platform) not in have
    for m in menus:
        row, missing = out[m.outlet_id], gaps(m.items)
        app = row["apps"][m.platform] = {"no_photo": sum(d["photo"] for d in missing), "no_desc": sum(d["desc"] for d in missing), "changes": 0}
        row["no_photo"] += app["no_photo"]
        row["no_desc"] += app["no_desc"]
        row["checked_at"] = max(filter(None, [row["checked_at"], m.checked_at]))
    for c in MenuChange.objects.filter(fixed_at__isnull=True).values("outlet_id", "platform").annotate(n=Count("id")).order_by():
        if c["outlet_id"] in out:
            row = out[c["outlet_id"]]
            row["changes"] += c["n"]
            row["apps"].setdefault(c["platform"], {"no_photo": 0, "no_desc": 0, "changes": 0})["changes"] = c["n"]
    return {"outlets": list(out.values()), "last_check": max((m.checked_at for m in menus), default=None),
            "by_app": {p: {"checked_at": checked.get(p), "unread": unread[p]} for p in ("zomato", "swiggy")}}


@api_view(["GET"])
@permission_classes([IsStaff])
def menu_changes(request):
    """GET: every outlet with its counts. GET ?outlet=ID: that outlet's open changes, those closed this week, and per app the
    dishes without a photo or description."""
    outlet = request.query_params.get("outlet", "")
    if not outlet.isdigit():
        return Response(_overview())
    changes = MenuChange.objects.filter(outlet_id=outlet).defer("photo")
    notes = {(n.platform, n.dish): {"note": n.note, "note_by": n.by.get_full_name() or n.by.get_username() if n.by else "", "note_at": n.updated_at,
                                   "quiet_until": n.quiet_until}
             for n in MenuNote.objects.filter(outlet_id=outlet).select_related("by")}
    from apps.consult.models import ZomatoMenuScore

    score = ZomatoMenuScore.objects.filter(outlet_id=outlet).order_by("-day").first()
    apps = [{"platform": m.platform, "checked_at": m.checked_at,
             "score": {"score": score.score, "top": score.area_top, "day": score.day} if score and m.platform == "zomato" else None,
             "dishes": [{**d, **notes.get((m.platform, d["name"][:300]), {"note": "", "quiet_until": None})} for d in gaps(m.items)]}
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


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def menu_watch(request):
    """GET: every active outlet and whether it is watched. POST {outlet_ids}: watch exactly these."""
    outlets = BrandOutlet.objects.filter(is_active=True).select_related("brand").order_by("brand__name", "outlet_name")
    if request.method == "POST":
        ids = request.data.get("outlet_ids")
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return Response({"detail": "outlet_ids must be a list of outlet numbers"}, status=400)
        keep = set(outlets.filter(id__in=ids).values_list("id", flat=True))
        with transaction.atomic():
            dropped = MenuWatch.objects.exclude(outlet_id__in=keep)
            # the remembered menu goes too: watched again later, it starts from that day's menu, not an old one
            OutletMenu.objects.filter(outlet_id__in=list(dropped.values_list("outlet_id", flat=True))).delete()
            dropped.delete()
            MenuWatch.objects.bulk_create([MenuWatch(outlet_id=i) for i in keep], ignore_conflicts=True)
    watched = set(MenuWatch.objects.values_list("outlet_id", flat=True))
    return Response({"outlets": [{"id": o.id, "brand_id": o.brand_id, "brand": o.brand.name, "name": o.display_name,
                                  "watched": o.id in watched} for o in outlets]})


@api_view(["POST"])
@permission_classes([IsStaff])
def menu_note(request):
    """{outlet_id, platform, dish, note, quiet_until}: keep a note on a dish, and optionally a date (YYYY-MM-DD) before which it
    raises no alert email. With both empty it is removed."""
    data = request.data
    outlet = str(data.get("outlet_id") or "")
    platform, dish, note = data.get("platform"), str(data.get("dish") or "")[:300], str(data.get("note") or "").strip()[:500]
    if not outlet.isdigit() or platform not in dict(PLATFORMS) or not dish or not BrandOutlet.objects.filter(pk=outlet).exists():
        return Response({"detail": "Pick a dish"}, status=400)
    said = str(data.get("quiet_until") or "")
    try:
        until = date.fromisoformat(said) if said else None
    except ValueError:
        return Response({"detail": "That date isn't valid"}, status=400)
    if note or until:
        MenuNote.objects.update_or_create(outlet_id=outlet, platform=platform, dish=dish,
                                          defaults={"note": note, "quiet_until": until, "by": request.user})
    else:
        MenuNote.objects.filter(outlet_id=outlet, platform=platform, dish=dish).delete()
    return Response({})


@api_view(["POST"])
@permission_classes([IsStaff])
def team_number_test(request):
    """Send the last day's menu losses to one saved number now."""
    from apps.alerts import menu_report

    phone = str(request.data.get("phone") or "")
    if not TeamNumber.objects.filter(phone=phone).exists():
        return Response({"detail": "Save this number first, then send the test."}, status=400)
    error = menu_report.send_test(phone)
    return Response({"detail": error}, status=400) if error else Response({"sent": True})


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def team_numbers(request):
    """GET: the team's WhatsApp numbers, and the teams and brands to pick from. POST {numbers: [{phone, name, all_brands, team, brand_ids}]}:
    the list becomes exactly these. A number with a team hears about that team's brands plus the ones ticked."""
    brands = Brand.objects.filter(outlets__is_active=True).select_related("client").distinct().order_by("client__name", "name")
    if request.method == "POST":
        rows = request.data.get("numbers")
        if not isinstance(rows, list):
            return Response({"detail": "Send the list of numbers"}, status=400)
        known = set(brands.values_list("id", flat=True))
        wanted = {}
        for row in rows:
            phone = "".join(ch for ch in str(row.get("phone") or "") if ch.isdigit())
            if len(phone) == 10:
                phone = "91" + phone
            if not 11 <= len(phone) <= 15:
                return Response({"detail": f"'{row.get('phone')}' isn't a WhatsApp number. Use 10 digits, or add the country code."}, status=400)
            every = row.get("all_brands", True) is not False
            picked = [] if every else [i for i in row.get("brand_ids") or [] if i in known]
            team = "" if every else str(row.get("team") or "")
            if team and team not in dict(Client.TEAMS):
                return Response({"detail": f"Pick a team from the list for {row.get('phone')}."}, status=400)
            if not every and not team and not picked:
                return Response({"detail": f"Pick a team or at least one brand for {row.get('phone')}, or choose All brands."}, status=400)
            wanted[phone] = (str(row.get("name") or "").strip()[:80], every, team, picked)
        with transaction.atomic():
            TeamNumber.objects.all().delete()
            for phone, (name, every, team, picked) in wanted.items():
                TeamNumber.objects.create(phone=phone, name=name, all_brands=every, team=team).brands.set(picked)
    return Response({"brands": [{"id": b.id, "name": b.name, "client": b.client.name} for b in brands],
                     "teams": [{"code": code, "name": label, "brands": len(team_brands(code))} for code, label in Client.TEAMS],
                     "numbers": [{"phone": n.phone, "name": n.name, "all_brands": n.all_brands, "team": n.team, "brand_ids": [b.id for b in n.brands.all()]}
                                 for n in TeamNumber.objects.prefetch_related("brands")]})
