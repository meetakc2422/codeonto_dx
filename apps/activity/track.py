"""Recording sign-ins and time spent. Every function here swallows its own failures: tracking must never stop anyone signing in
or using the dashboard."""

import hashlib
import ipaddress
import logging
import re
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import LoginAttempt, UserSession

log = logging.getLogger(__name__)

IDLE = timedelta(minutes=15)  # no activity for this long ends a visit; the next ping starts a new one
PING_MAX = 90  # seconds one ping may add: the page pings every 60 s while in use, so a longer gap is time away, not use
RETENTION_DAYS = 90


def client_ip(request) -> str | None:
    """The visitor's address. Behind nginx it is the last X-Forwarded-For entry (the one nginx itself added; earlier ones can be
    typed by anyone), else X-Real-IP, else the connection's own address. None when none of them is a valid address."""
    meta = request.META
    forwarded = [p.strip() for p in (meta.get("HTTP_X_FORWARDED_FOR") or "").split(",") if p.strip()]
    for candidate in ([forwarded[-1]] if forwarded else []) + [meta.get("HTTP_X_REAL_IP") or "", meta.get("REMOTE_ADDR") or ""]:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
    return None


_OS = [("iPhone", r"iPhone"), ("iPad", r"iPad"), ("Android", r"Android"), ("Windows", r"Windows"), ("Mac", r"Macintosh|Mac OS X"),
       ("Linux", r"Linux")]
_BROWSER = [("SocialSpork app", r"okhttp|Dart|SocialSpork|Expo|CFNetwork"), ("Edge", r"Edg/"), ("Opera", r"OPR/"), ("Chrome", r"Chrome/|CriOS"),
            ("Firefox", r"Firefox/|FxiOS"), ("Safari", r"Safari/")]


def device_label(user_agent: str) -> str:
    """'Mac · Chrome', 'Android · SocialSpork app'... from the browser's description of itself; '' when there is none."""
    ua = user_agent or ""
    os_name = next((n for n, p in _OS if re.search(p, ua)), "")
    browser = next((n for n, p in _BROWSER if re.search(p, ua)), "")
    return " · ".join(x for x in (os_name, browser) if x)


def _ua(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:300]


def session_key(request) -> str | None:
    """A hash naming this login: the web session, or the app's token. None when there is neither."""
    header = request.META.get("HTTP_AUTHORIZATION", "")
    raw = header[7:].strip() if header.startswith("Bearer ") else getattr(getattr(request, "session", None), "session_key", None)
    return hashlib.sha256(raw.encode()).hexdigest() if raw else None


def _prune() -> None:
    """Drops what is older than RETENTION_DAYS, at most once a day."""
    if cache.add("activity-pruned", 1, 24 * 3600):
        cutoff = timezone.now() - timedelta(days=RETENTION_DAYS)
        LoginAttempt.objects.filter(created_at__lt=cutoff).delete()
        UserSession.objects.filter(last_seen_at__lt=cutoff).delete()


def record_login(request, username: str, user=None, success: bool = False, method: str = "password", reason: str = "",
                 source: str = "web", key: str | None = None) -> None:
    """Notes one sign-in attempt; a successful one also starts a visit. key: the app's token hash, which isn't on the request yet."""
    try:
        if user is None and username:
            from django.contrib.auth import get_user_model
            user = get_user_model().objects.filter(username__iexact=username).first()
        ua = _ua(request)
        LoginAttempt.objects.create(user=user, username=(username or "")[:150], method=method, success=success, reason=reason[:40],
                                    ip=client_ip(request), device=device_label(ua), user_agent=ua)
        if success and user is not None:
            key = key or session_key(request)
            if key:
                now = timezone.now()
                UserSession.objects.create(user=user, key=key, source=source, started_at=now, last_seen_at=now, ip=client_ip(request),
                                           device=device_label(ua), user_agent=ua)
        _prune()
    except Exception:  # noqa: BLE001  see the module note
        log.exception("activity: couldn't record a sign-in")


def ping(request, page: str = "") -> None:
    """The dashboard is open and in use: adds the time since the last ping (at most PING_MAX) to this visit, or starts a new visit
    after IDLE without activity."""
    try:
        key = session_key(request)
        if not key or not request.user.is_authenticated:
            return
        now = timezone.now()
        page = re.sub(r"[^a-z0-9_\-]", "", (page or "").lower())[:40] or "other"
        s = UserSession.objects.filter(user=request.user, key=key, ended_at__isnull=True, last_seen_at__gte=now - IDLE).order_by("-last_seen_at").first()
        if s is None:
            ua = _ua(request)
            UserSession.objects.create(user=request.user, key=key, source="app" if request.META.get("HTTP_AUTHORIZATION") else "web",
                                       started_at=now, last_seen_at=now, ip=client_ip(request), device=device_label(ua), user_agent=ua)
            return
        add = max(0, min(PING_MAX, int((now - s.last_seen_at).total_seconds())))
        s.seconds += add
        s.pages = {**(s.pages or {}), page: (s.pages or {}).get(page, 0) + add}
        s.last_seen_at = now
        s.save(update_fields=["seconds", "pages", "last_seen_at"])
    except Exception:  # noqa: BLE001
        log.exception("activity: couldn't record a ping")


def end(request) -> None:
    """Logout: closes this login's open visit."""
    try:
        key = session_key(request)
        if key and request.user.is_authenticated:
            UserSession.objects.filter(user=request.user, key=key, ended_at__isnull=True).update(ended_at=timezone.now())
    except Exception:  # noqa: BLE001
        log.exception("activity: couldn't close a visit")
