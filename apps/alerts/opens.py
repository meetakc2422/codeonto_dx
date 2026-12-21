"""Who opened the reports we send: each link is noted when it is made, each visit when it happens. Nothing here may ever stop
a report being sent or downloaded, so failures are logged and swallowed."""

import logging
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.http import Http404, HttpResponseRedirect
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.activity.track import client_ip, device_label
from apps.outlets.access import is_staff

from .models import ReportLink, ReportOpen

log = logging.getLogger(__name__)
IP_DAYS = 90
SHOWN_DAYS = 30
# previews and scanners that fetch a link by themselves, before (or without) a person tapping it
AUTOMATIC = re.compile(r"bot\b|bot/|crawler|spider|preview|^WhatsApp|facebookexternalhit|Slackbot|TelegramBot|GoogleImageProxy|SafeLinks|"
                       r"Proofpoint|Mimecast|Barracuda|curl/|wget|python-requests|httpx|Go-http-client", re.I)


def note_link(path: str, brand_id: int, kind: str, sent_to: str = "", created_by: str = "") -> None:
    try:
        ReportLink.objects.create(token=path.rstrip("/").rsplit("/", 1)[-1], brand_id=brand_id, kind=kind,
                                  sent_to=sent_to[:255], created_by=created_by[:150])
    except Exception:  # noqa: BLE001
        log.exception("could not note the report link for brand %s", brand_id)


def forget_old_ips() -> None:
    ReportOpen.objects.filter(opened_at__lt=timezone.now() - timedelta(days=IP_DAYS), ip__isnull=False).update(ip=None)


def note_open(request, token: str) -> None:
    if request.method != "GET":
        return
    try:
        link = ReportLink.objects.filter(token=token).first()
        if not link:
            return
        agent = request.META.get("HTTP_USER_AGENT", "")
        user = getattr(request, "user", None)
        ReportOpen.objects.create(link=link, ip=client_ip(request), user_agent=agent[:300],
                                  automatic=not agent or bool(AUTOMATIC.search(agent)),
                                  staff=bool(user and user.is_authenticated and is_staff(user)))
        forget_old_ips()
    except Exception:  # noqa: BLE001
        log.exception("could not note a report open")


def new_go_link(brand_id: int, sent_to: str) -> str:
    """The address of a tracked button to the Reviews page."""
    path = f"/go/{secrets.token_urlsafe(16)}"
    note_link(path, brand_id, ReportLink.REVIEWS, sent_to)
    return path


def go(request, token):
    """The review email's button: note the visit, then on to the Reviews page. The destination is fixed, never taken from the link."""
    if not ReportLink.objects.filter(token=token, kind=ReportLink.REVIEWS).exists():
        raise Http404
    note_open(request, token)
    return HttpResponseRedirect(f"{(getattr(settings, 'SITE_URL', '') or '').rstrip('/')}/#/reviews")


@api_view(["GET"])
def report_opens(request):
    if not is_staff(request.user):
        raise PermissionDenied("Only SocialSpork staff can see report opens.")
    forget_old_ips()
    links = (ReportLink.objects.filter(created_at__gte=timezone.now() - timedelta(days=SHOWN_DAYS))
             .select_related("brand", "brand__client").prefetch_related("opens"))
    kinds = dict(ReportLink.KIND_CHOICES)
    rows, brands = [], {}
    for link in links:
        visits = list(link.opens.all())
        real = [v for v in visits if not v.automatic and not v.staff]
        last = max((v.opened_at for v in real), default=None)
        rows.append({"id": link.id, "brand": link.brand.name, "kind": kinds.get(link.kind, link.kind), "sent_to": link.sent_to,
                     "sent_at": link.created_at, "opens": len(real), "ignored": len(visits) - len(real), "last_opened": last,
                     "visits": [{"at": v.opened_at, "ip": v.ip, "device": device_label(v.user_agent), "automatic": v.automatic, "staff": v.staff}
                                for v in visits[:20]]})
        b = brands.setdefault(link.brand_id, {"brand": link.brand.name, "client": link.brand.client.name, "sent": 0, "opened": 0, "last_opened": None})
        b["sent"] += 1
        b["opened"] += bool(real)
        if last and (not b["last_opened"] or last > b["last_opened"]):
            b["last_opened"] = last
    return Response({"brands": sorted(brands.values(), key=lambda b: (-b["opened"], b["brand"])), "links": rows[:300], "days": SHOWN_DAYS})
