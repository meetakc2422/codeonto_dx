"""Dining slot alerts: at lunch, evening and dinner time, tell the client's contacts (WhatsApp / email) which of today's
District offers have fewer slots left than the limit set for that outlet, so they can check and update them.

Run by send_daily_reports every half hour; it decides whether it is time. Slots are read every 15 minutes, and a reading
older than FRESH is not used, so an alert never quotes a stale number."""

from datetime import time, timedelta

from django.utils import timezone as djtz

from apps.billing.access import page_hidden
from apps.metrics.models import DiningOfferSnapshot as Offer, DiningSlotAlert
from apps.stockouts.models import AlertRecipient

from . import slot_email
from .models import AlertDelivery
from .notify import IST, MAX_TRIES, _cfg, _whatsapp, in_quiet_hours, recipient_outlets

KIND = "dining_slots"
CHECKS = [(time(12, 0), "Lunch"), (time(17, 0), "Dinner"), (time(19, 0), "Dinner")]
WINDOW = timedelta(hours=1)  # a run this long after a check time still does it
FRESH = timedelta(minutes=45)


def _due(now):
    for at, meal in CHECKS:
        start = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
        if start <= now < start + WINDOW:
            return at, meal
    return None


def _low(now, meal: str, said: list[str]) -> dict:
    """{client id: (client, [offer rows])} for offers under their limit."""
    out = {}
    limits = DiningSlotAlert.objects.filter(
        outlet__is_active=True, outlet__zomato__is_dining=True, outlet__zomato__is_active=True, outlet__brand__is_active=True,
        outlet__brand__client__is_active=True, outlet__brand__client__is_demo=False).select_related("outlet__brand__client", "outlet__zomato")
    for row in limits.order_by("outlet_id"):
        bo, below = row.outlet, row.lunch_below if meal == "Lunch" else row.dinner_below
        client = bo.brand.client
        if below is None or page_hidden(client, "dining"):
            continue
        rid = bo.zomato_id
        latest = Offer.objects.filter(res_id=rid).order_by("-taken_at").values_list("taken_at", flat=True).first()
        if latest is None or now - latest > FRESH:
            said.append(f"{bo.display_name}: slot alert skipped, no reading in the last {int(FRESH.total_seconds() // 60)} minutes")
            continue
        offers = Offer.objects.filter(res_id=rid, taken_at=latest, for_date=now.date(), meal_time__in=[meal, "All Day"],
                                      slots_left__isnull=False, slots_left__lt=below).order_by("meal_time", "offer")
        for o in offers:
            out.setdefault(client.id, (client, []))[1].append({
                "outlet": bo.id, "brand": bo.brand.name, "name": ", ".join(x for x in (bo.brand.name, bo.area) if x),
                "meal": o.meal_time, "offer": o.offer, "left": o.slots_left, "below": below, "read_at": latest.astimezone(IST)})
    return out


def run(now=None, dry_run: bool = False) -> list[str]:
    now = (now or djtz.now()).astimezone(IST)
    due = _due(now)
    if not due:
        return []
    at, meal = due
    said = []
    ref = f"dining:{now.date()}:{at:%H%M}"
    for client, found in _low(now, meal, said).values():
        for r in AlertRecipient.objects.filter(client=client, is_active=True, dining_alerts=True):
            mine = recipient_outlets(r)
            rows = [x for x in found if x["outlet"] in mine]
            done = AlertDelivery.objects.filter(recipient=r, kind=KIND, ref=ref)
            if not rows or in_quiet_hours(r, now) or done.filter(status="sent").exists() or done.filter(status="failed").count() >= MAX_TRIES:
                continue
            brands = {x["brand"] for x in rows}
            who = brands.pop() if len(brands) == 1 else client.name
            lines = [f"{x['name']}: {x['meal']} {x['offer']}, {x['left']} left" for x in rows]
            read_at = min(x["read_at"] for x in rows)
            subject, text, html = slot_email.render(rows, read_at)
            template = _cfg("WHATSAPP_TEMPLATE_DINING_SLOTS")
            if r.channel == "whatsapp" and not template:
                said.append(f"{who}: WhatsApp slot alert to {r.address} not sent, WHATSAPP_TEMPLATE_DINING_SLOTS is not set")
                continue
            if dry_run:
                said.append(f"{who}: would tell {r.address}: " + " | ".join(lines))
                continue
            if r.channel == "whatsapp":
                error = _whatsapp(r.address, template, [who, f"{read_at:%I:%M %p}".lstrip("0"), "\n".join(lines)])
            else:
                error = slot_email.send(r.address, subject, text, html)
            AlertDelivery.objects.create(recipient=r, client=client, kind=KIND, ref=ref, channel=r.channel, address=r.address,
                                         status="failed" if error else "sent", summary=subject, error=error or "")
            said.append(f"{who}: {'FAILED ' + error if error else 'slot alert sent'} · {r.address}")
    return said
