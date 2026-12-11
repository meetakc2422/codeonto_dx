"""User activity: who signs in, from where, and how long they use the dashboard. The ping is for every signed-in user; everything
else is SocialSpork staff only."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Max, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.outlets.staff_api import IsStaff

from . import track
from .models import LoginAttempt, UserSession

IST = timezone.get_fixed_timezone(330)


def _days(request, default: int = 30) -> int:
    try:
        return max(1, min(track.RETENTION_DAYS, int(request.query_params.get("days") or default)))
    except ValueError:
        return default


def _client_of(u) -> str:
    m = getattr(u, "client_membership", None)
    return m.client.name if m else ""


@api_view(["POST"])
def ping(request):
    """{page}: the dashboard is open and in use. Sent every minute by the page while it is in front of the user."""
    track.ping(request, str(request.data.get("page") or ""))
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([IsStaff])
def users(request):
    """?days=30: every login with its visits in the period (count, days active, minutes, last seen, last address and device) and
    failed sign-ins; logins with no visit at all are listed too, so the ones who never come back show up."""
    days = _days(request)
    since = timezone.now() - timedelta(days=days)
    stats = {r["user"]: r for r in UserSession.objects.filter(last_seen_at__gte=since).values("user").annotate(
        visits=Count("id"), seconds=Sum("seconds"), last_seen=Max("last_seen_at"))}
    active_days: dict[int, set] = {}
    for uid, started in UserSession.objects.filter(last_seen_at__gte=since).values_list("user", "started_at"):
        active_days.setdefault(uid, set()).add(timezone.localtime(started, IST).date())
    fails = dict(LoginAttempt.objects.filter(created_at__gte=since, success=False, user__isnull=False).values("user")
                 .annotate(n=Count("id")).values_list("user", "n"))
    last = {}
    for s in UserSession.objects.filter(last_seen_at__gte=since).order_by("user", "-last_seen_at").distinct("user"):
        last[s.user_id] = s
    rows = []
    for u in get_user_model().objects.filter(Q(is_active=True) | Q(pk__in=stats.keys())).select_related("client_membership__client"):
        st, s = stats.get(u.pk), last.get(u.pk)
        minutes = round((st["seconds"] or 0) / 60) if st else 0
        rows.append({"id": u.pk, "username": u.username, "name": u.get_full_name(), "client": _client_of(u), "is_staff": u.is_staff,
                     "is_active": u.is_active, "visits": st["visits"] if st else 0, "active_days": len(active_days.get(u.pk, ())),
                     "minutes": minutes, "avg_minutes": round(minutes / st["visits"], 1) if st and st["visits"] else 0,
                     "last_seen": st["last_seen"] if st else None, "last_login": u.last_login,
                     "last_ip": s.ip if s else None, "last_device": s.device if s else "", "failed_logins": fails.get(u.pk, 0)})
    rows.sort(key=lambda r: (r["last_seen"] is None, -(r["last_seen"].timestamp() if r["last_seen"] else 0), r["username"]))
    unknown = LoginAttempt.objects.filter(created_at__gte=since, success=False, user__isnull=True).count()
    return Response({"days": days, "users": rows, "unknown_failed": unknown, "retention_days": track.RETENTION_DAYS})


def _session_json(s: UserSession) -> dict:
    end = s.ended_at or s.last_seen_at
    return {"id": s.id, "started_at": s.started_at, "ended_at": s.ended_at, "last_seen_at": s.last_seen_at, "open": s.ended_at is None,
            "minutes": round(s.seconds / 60, 1), "span_minutes": round((end - s.started_at).total_seconds() / 60, 1),
            "pages": sorted(({"page": k, "minutes": round(v / 60, 1)} for k, v in (s.pages or {}).items() if v), key=lambda p: -p["minutes"]),
            "ip": s.ip, "device": s.device, "source": s.source}


def _attempt_json(a: LoginAttempt) -> dict:
    return {"id": a.id, "at": a.created_at, "username": a.username, "user_id": a.user_id, "method": a.get_method_display(), "success": a.success,
            "reason": a.reason, "ip": a.ip, "device": a.device}


@api_view(["GET"])
@permission_classes([IsStaff])
def user_detail(request, user_id):
    """?days=30: one login's visits and sign-in attempts, newest first."""
    days = _days(request)
    since = timezone.now() - timedelta(days=days)
    u = get_object_or_404(get_user_model().objects.select_related("client_membership__client"), pk=user_id)
    sessions = UserSession.objects.filter(user=u, last_seen_at__gte=since)[:300]
    attempts = LoginAttempt.objects.filter(user=u, created_at__gte=since)[:300]
    return Response({"user": {"id": u.pk, "username": u.username, "name": u.get_full_name(), "client": _client_of(u), "is_staff": u.is_staff},
                     "days": days, "sessions": [_session_json(s) for s in sessions], "attempts": [_attempt_json(a) for a in attempts]})


@api_view(["GET"])
@permission_classes([IsStaff])
def attempts(request):
    """?days=7&failed=1: sign-in attempts across all logins, including usernames that don't exist."""
    days = _days(request, 7)
    qs = LoginAttempt.objects.filter(created_at__gte=timezone.now() - timedelta(days=days))
    if request.query_params.get("failed") == "1":
        qs = qs.filter(success=False)
    return Response({"days": days, "attempts": [_attempt_json(a) for a in qs[:500]]})
