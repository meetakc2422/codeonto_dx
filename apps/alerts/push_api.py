"""Phone push notifications: the app registers the phone's Expo push token after login (and when it changes), reads and
changes which alerts this person wants, and removes the token on logout. A phone only gets pushes while it has a row here."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import PushDevice

TOGGLES = ["offline_alerts", "online_alerts", "best_seller_alerts"]


def _valid(token) -> bool:
    return isinstance(token, str) and token.startswith(("ExponentPushToken[", "ExpoPushToken[")) and token.endswith("]") and len(token) < 200


def _json(d: PushDevice) -> dict:
    return {t: getattr(d, t) for t in TOGGLES}


@api_view(["POST", "DELETE"])
def device(request):
    """POST {token, platform, app_version}: register this phone for the signed-in user (moves it if another user had it).
    DELETE {token}: forget it (logout or notifications switched off)."""
    token = request.data.get("token")
    if not _valid(token):
        return Response({"detail": "A valid Expo push token is required"}, status=400)
    if request.method == "DELETE":
        PushDevice.objects.filter(token=token, user=request.user).delete()
        return Response({"ok": True})
    d, _ = PushDevice.objects.update_or_create(token=token, defaults={
        "user": request.user, "platform": str(request.data.get("platform") or "")[:10],
        "app_version": str(request.data.get("app_version") or "")[:20], "is_active": True})
    return Response(_json(d), status=201)


@api_view(["GET", "PATCH"])
def settings(request):
    """The alert toggles for one phone: ?token=... to read, {token, offline_alerts, ...} to change."""
    token = request.query_params.get("token") if request.method == "GET" else request.data.get("token")
    d = PushDevice.objects.filter(token=token, user=request.user).first() if _valid(token) else None
    if not d:
        return Response({"detail": "This phone is not registered for notifications"}, status=404)
    if request.method == "PATCH":
        changed = [t for t in TOGGLES if isinstance(request.data.get(t), bool)]
        for t in changed:
            setattr(d, t, request.data[t])
        if changed:
            d.save(update_fields=changed + ["last_seen_at"])
    return Response(_json(d))
