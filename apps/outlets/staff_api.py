"""Client management for Codeonto staff (the dashboard's Client management section)."""

import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from .models import Client, GoogleLocation, SwiggyOutlet, ZomatoOutlet

# platform code -> (catalog model, id field, extra column)
ID_PLATFORMS = {
    "zomato": (ZomatoOutlet, "res_id", "area"),
    "swiggy": (SwiggyOutlet, "swiggy_id", "area"),
    "google": (GoogleLocation, "location_id", "address"),
}


class IsStaff(BasePermission):
    message = "Only Codeonto staff can manage clients"

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


def _client_json(c: Client, counts: bool = True) -> dict:
    data = {"id": c.id, "name": c.name, "contact_name": c.contact_name, "contact_email": c.contact_email,
            "contact_phone": c.contact_phone, "is_active": c.is_active, "daily_report": c.daily_report, "review_report": c.review_report, "stockout_tracking": c.stockout_tracking,
            "report_emails": c.report_emails, "team": c.team,
            "hidden_pages": list(c.hidden_pages or [])}
    if counts:
        data.update({"brands": c.n_brands, "users": c.n_users,
                     "ids": {"zomato": c.n_zomato, "swiggy": c.n_swiggy, "google": c.n_google}})
    return data


def _with_counts(qs):
    return qs.annotate(
        n_brands=Count("brands", distinct=True), n_users=Count("members", distinct=True),
        n_zomato=Count("zomatooutlet_set", distinct=True), n_swiggy=Count("swiggyoutlet_set", distinct=True),
        n_google=Count("googlelocation_set", distinct=True),
    )


MAX_REPORT_EMAILS = 10


def _emails(text: str) -> str:
    """'a@x.com; b@y.com' -> 'a@x.com, b@y.com', without repeats. A 400 naming the first address that isn't one."""
    found = list(dict.fromkeys(x.strip().lower() for x in re.split(r"[,;\s]+", str(text)) if x.strip()))
    for address in found:
        try:
            validate_email(address)
        except DjangoValidationError:
            raise ValidationError({"detail": f"'{address}' is not an email address"})
    if len(found) > MAX_REPORT_EMAILS:
        raise ValidationError({"detail": f"At most {MAX_REPORT_EMAILS} report email addresses"})
    return ", ".join(found)


def _fields(data: dict) -> dict:
    out = {k: (data.get(k) or "").strip() for k in ("name", "contact_name", "contact_email", "contact_phone") if k in data}
    for flag in ("is_active", "daily_report", "review_report", "stockout_tracking"):
        if flag in data:
            out[flag] = bool(data[flag])
    if "team" in data:
        out["team"] = str(data.get("team") or "")
        if out["team"] and out["team"] not in dict(Client.TEAMS):
            raise ValidationError({"detail": "Unknown team"})
    if "report_emails" in data:
        out["report_emails"] = _emails(data.get("report_emails") or "")
    if "hidden_pages" in data:
        allowed = {p["code"] for p in page_choices()}
        out["hidden_pages"] = sorted({str(c) for c in (data.get("hidden_pages") or []) if str(c) in allowed})
    return out


def page_choices() -> list[dict]:
    """The sidebar pages staff can switch off for a client, in sidebar order."""
    from apps.billing.access import EXTRA_PAGES, NOT_LISTED
    from apps.masters.models import Module

    mods = [m for m in Module.objects.filter(is_active=True).order_by("sort_order") if m.code not in NOT_LISTED]
    group = {"common": "Reputation", "industry": "Aggregator management"}
    return ([{"code": m.code, "name": m.name, "group": group.get(m.scope, "Other")} for m in mods]
            + [{"code": c, "name": n, "group": "Aggregator management"} for c, n in EXTRA_PAGES.items()])


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def clients(request):
    if request.method == "POST":
        fields = _fields(request.data)
        if not fields.get("name"):
            return Response({"detail": "Client name is required"}, status=400)
        if Client.objects.filter(name__iexact=fields["name"]).exists():
            return Response({"detail": f"A client called '{fields['name']}' already exists"}, status=400)
        c = Client.objects.create(**fields)
        return Response(_client_json(_with_counts(Client.objects.filter(pk=c.pk)).get()), status=201)
    qs = _with_counts(Client.objects.all()).order_by("-is_active", "name")
    q = (request.query_params.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(contact_name__icontains=q) | Q(contact_email__icontains=q))
    unassigned = {code: m.objects.filter(client__isnull=True, is_active=True).count()
                  for code, (m, _, _) in ID_PLATFORMS.items()}
    return Response({"clients": [_client_json(c) for c in qs], "unassigned_ids": unassigned})


@api_view(["GET", "PATCH"])
@permission_classes([IsStaff])
def client_detail(request, client_id):
    c = get_object_or_404(_with_counts(Client.objects.all()), pk=client_id)
    if request.method == "PATCH":
        fields = _fields(request.data)
        if "name" in fields and not fields["name"]:
            return Response({"detail": "Client name cannot be empty"}, status=400)
        if fields.get("name") and Client.objects.filter(name__iexact=fields["name"]).exclude(pk=c.pk).exists():
            return Response({"detail": f"A client called '{fields['name']}' already exists"}, status=400)
        Client.objects.filter(pk=c.pk).update(**fields)
        c = _with_counts(Client.objects.all()).get(pk=c.pk)
    brands = c.brands.annotate(n_outlets=Count("outlets")).select_related("industry").order_by("name")
    users = c.members.select_related("user").order_by("user__username")
    return Response({
        **_client_json(c),
        "page_choices": page_choices(),
        "brand_list": [{"id": b.id, "name": b.name, "industry": b.industry.name, "stores": b.n_outlets,
                        "is_active": b.is_active} for b in brands],
        "user_list": [{"id": m.user_id, "username": m.user.username, "name": m.user.get_full_name(),
                       "email": m.user.email, "role": m.role, "is_active": m.user.is_active,
                       "last_login": m.user.last_login} for m in users],
    })


@api_view(["POST"])
@permission_classes([IsStaff])
def client_report_test(request, client_id):
    """Send yesterday's report of the client's first brand to a number typed in (usually our own), to check it before switching on."""
    from datetime import timedelta

    from django.utils import timezone

    from apps.alerts import daily_report

    c = get_object_or_404(Client, pk=client_id)
    phone = str(request.data.get("phone") or "").strip()
    if len([ch for ch in phone if ch.isdigit()]) < 10:
        return Response({"detail": "Enter a 10 digit mobile number"}, status=400)
    brand = c.brands.filter(is_active=True).order_by("name").first()
    if not brand:
        return Response({"detail": "This client has no brand yet"}, status=400)
    day = timezone.now().astimezone(daily_report.IST).date() - timedelta(days=1)
    error, _ = daily_report.send_report(brand, day, phone)
    if error:
        return Response({"detail": f"Not sent: {error}"}, status=400)
    return Response({"ok": True, "brand": brand.name})


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def client_ids(request, client_id, platform):
    """GET ?scope=available|owned&q=&page=  ·  POST {"op": "assign"|"remove", "ids": [...]}"""
    c = get_object_or_404(Client, pk=client_id)
    if platform not in ID_PLATFORMS:
        return Response({"detail": f"Unknown platform '{platform}'"}, status=404)
    model, pk, extra = ID_PLATFORMS[platform]

    if request.method == "POST":
        ids = [str(i) for i in request.data.get("ids") or []]
        op = request.data.get("op")
        if op == "dining":  # staff mark an id as a dine-in listing or not (Zomato only)
            if not hasattr(model, "is_dining"):
                return Response({"detail": "Only Zomato ids can be marked as dining."}, status=400)
            on = bool(request.data.get("value"))
            done = model.objects.filter(pk__in=ids).update(is_dining=on)
            return Response({"done": done, "message": f"{done} id{'' if done == 1 else 's'} marked {'dining' if on else 'not dining'}"})
        if not ids or op not in ("assign", "remove"):
            return Response({"detail": "Send op (assign/remove) and ids"}, status=400)
        if op == "assign":
            done = model.objects.filter(pk__in=ids, client__isnull=True).update(client=c)
            return Response({"done": done, "skipped": len(ids) - done,
                             "message": f"Assigned {done} IDs to {c}"
                                        + (f"; {len(ids) - done} skipped (already belong to a client)" if done < len(ids) else "")})
        in_use = model.objects.filter(pk__in=ids, client=c, brand_outlet__isnull=False).count()
        done = model.objects.filter(pk__in=ids, client=c, brand_outlet__isnull=True).update(client=None)
        return Response({"done": done, "skipped": in_use,
                         "message": f"Removed {done} IDs from {c}"
                                    + (f"; {in_use} kept because a store uses them" if in_use else "")})

    qp = request.query_params
    if qp.get("scope") == "owned":
        qs = model.objects.filter(client=c).select_related("brand_outlet__brand")
    else:
        qs = model.objects.filter(client__isnull=True, is_active=True)
    q = (qp.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(**{f"{pk}__icontains": q}) | Q(name__icontains=q) | Q(city__icontains=q)
                       | Q(**{f"{extra}__icontains": q}))
    page = Paginator(qs.order_by("-is_active", "name", "city"), 100).get_page(qp.get("page"))
    rows = []
    for o in page:
        bo = getattr(o, "brand_outlet", None) if qp.get("scope") == "owned" else None
        rows.append({"id": getattr(o, pk), "name": o.name, "extra": getattr(o, extra), "city": o.city,
                     "is_active": o.is_active, "is_dining": getattr(o, "is_dining", None), "store": f"{bo.brand} · {bo.outlet_name}" if bo else None})
    return Response({"total": page.paginator.count, "page": page.number, "pages": page.paginator.num_pages,
                     "extra_label": extra.title(), "results": rows})
