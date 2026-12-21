"""Yesterday's sales report, sent to each switched-on client's WhatsApp number once both apps' figures are in.

`manage.py send_daily_reports` runs every half hour (cron). Between SEND_FROM and SEND_UNTIL (India time) it sends one message
per brand per day: the same PDF as the Export page, behind a 7-day link. Nothing goes out until yesterday's figures have been
refreshed this morning for the brand's trading outlets on every platform; if they are still missing at LATE_FROM, the team is
emailed once. Every send is logged in alert_deliveries, so nothing is sent twice; a failed send is retried, up to MAX_TRIES."""

import logging
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

from django.core.mail import send_mail
from django.utils import timezone as djtz

from apps.metrics.models import MetricDaily
from apps.metrics.report import _pdf_bytes, keep_shared_pdf
from apps.outlets.models import Brand

from . import opens
from .models import AlertDelivery
from .notify import IST, MAX_TRIES, _cfg, _whatsapp

log = logging.getLogger(__name__)
KIND = "daily_report"
SEND_FROM, LATE_FROM, SEND_UNTIL = time(8), time(15), time(20)
READY_SHARE = 0.9  # an outlet that is shut for a day has no figures: do not hold the whole brand for it
PLATFORMS = ("zomato", "swiggy")
_SYSTEM = SimpleNamespace(is_authenticated=True, is_staff=True)  # the report builder asks who is looking: the system sees the whole brand


def readiness(brand, day: date) -> tuple[bool, str]:
    """(are `day`'s figures in?, what is missing). Expected: every outlet and app that had orders in the week before. A figure
    counts only if saved after `day` ended, as the daytime runs also save that day's half-finished numbers."""
    orders = MetricDaily.objects.filter(outlet__brand=brand, outlet__is_active=True, kpi__code="delivered_orders", platform_id__in=PLATFORMS)
    expected = defaultdict(set)
    for platform, outlet in orders.filter(metric_date__range=(day - timedelta(days=7), day - timedelta(days=1)), value__gt=0).values_list("platform_id", "outlet_id"):
        expected[platform].add(outlet)
    if not expected:
        return False, "no orders in the week before"
    day_over = datetime.combine(day + timedelta(days=1), time(0), tzinfo=IST)
    got = defaultdict(set)
    for platform, outlet in orders.filter(metric_date=day, updated_at__gte=day_over).values_list("platform_id", "outlet_id"):
        got[platform].add(outlet)
    missing = [f"{p.title()} {len(o - got[p])} of {len(o)} outlets" for p, o in sorted(expected.items()) if len(o & got[p]) < READY_SHARE * len(o)]
    return not missing, ", ".join(missing)


def send_report(brand, day: date, phone: str) -> tuple[str | None, str]:
    """Build the PDF for `day` and WhatsApp its link. (None when sent, else the error; the link)."""
    request = SimpleNamespace(user=_SYSTEM, query_params={"start": day.isoformat(), "end": day.isoformat()})
    pdf = _pdf_bytes(request, brand.id)[0]
    when = f"{day.day} {day:%b %Y}"
    path = keep_shared_pdf(pdf, f"{brand.name} - Sales report - {when}.pdf")["path"]
    opens.note_link(path, brand.id, opens.ReportLink.DAILY, sent_to=phone)
    link = _cfg("SITE_URL", "https://compass.codeonto.com").rstrip("/") + path
    return _whatsapp(phone, _cfg("WHATSAPP_TEMPLATE_DAILY_REPORT", "daily_sales_report"), [brand.name, when, link]), link


def _tell_team(late: list[str], day: date) -> None:
    to = [e.strip() for e in (_cfg("ALERT_OPS_EMAILS", "") or "").split(",") if e.strip()]
    if not to:
        log.warning("daily report: ALERT_OPS_EMAILS is empty, so the team was not told about: %s", "; ".join(late))
        return
    send_mail(f"Compass: daily report not sent for {len(late)} brand(s)", f"Figures for {day} are not in yet:\n\n" + "\n".join(late), None, to)


def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    if not SEND_FROM <= now.time() < SEND_UNTIL:
        return []
    day = now.date() - timedelta(days=1)
    said, late = [], []
    brands = Brand.objects.filter(is_active=True, client__is_active=True, client__is_demo=False, client__daily_report=True).select_related("client")
    for brand in brands:
        ref = f"report:{brand.id}:{day}"
        log_rows = AlertDelivery.objects.filter(kind=KIND, ref=ref)
        if log_rows.filter(status="sent").exists() or log_rows.filter(status="failed").count() >= MAX_TRIES:
            continue
        phone = brand.client.contact_phone.strip()
        if not phone:
            said.append(f"{brand.name}: switched on but the client has no phone number")
            continue
        ready, missing = readiness(brand, day)
        if not ready:
            said.append(f"{brand.name}: waiting ({missing})")
            if now.time() >= LATE_FROM and not log_rows.filter(status="late").exists():
                late.append(f"{brand.name}: {missing}")
                if not dry_run:
                    AlertDelivery.objects.create(client=brand.client, kind=KIND, ref=ref, channel="email", address="team", status="late", summary=missing)
            continue
        if dry_run:
            said.append(f"{brand.name}: would send to {phone}")
            continue
        try:
            error, link = send_report(brand, day, phone)
        except Exception as e:  # noqa: BLE001  one brand's failure must not stop the rest
            log.exception("daily report failed for brand %s", brand.id)
            error, link = str(e) or e.__class__.__name__, ""
        AlertDelivery.objects.create(client=brand.client, kind=KIND, ref=ref, channel="whatsapp", address=phone,
                                     status="failed" if error else "sent", summary=link, error=error or "")
        said.append(f"{brand.name}: {'FAILED ' + error if error else 'sent to ' + phone}")
    if late and not dry_run:
        _tell_team(late, day)
    return said
