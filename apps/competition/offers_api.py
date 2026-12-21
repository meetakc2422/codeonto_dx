"""Staff page 'Discounts': the coupons each of our outlets shows on Zomato and Swiggy right now (read by the collector every
2 hours), the list of coupons that are meant to run, and what appeared or vanished lately."""

import re

from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.outlets.access import is_staff
from apps.outlets.models import BrandOutlet

from .models import PLATFORMS, ExpectedOffer, MenuWatch, OfferChange, OutletOffers, PartnerOffer

CHANGES_SHOWN = 100
PERCENT = re.compile(r"(\d{1,2})\s*%(\s*off)?", re.I)  # an entry "50%" means any 50% off offer


# Same rule as the collector (collector/core/offers.py): bank and card offers are the bank's, so the page leaves them out.
BANKS = r"hdfc|icici|sbi|axis|kotak|pnb|idfc|rbl|indusind|yes ?bank|citi|amex|visa|master ?card|rupay|federal|au ?bank"
BANK_CODE = re.compile(rf"(?:{BANKS.replace(' ?', '')})\w*|\w*(?:DC|CC)\d*|\w*CARD\w*", re.I)
BANK_TEXT = re.compile(rf"\b(?:bank|cards?|credit|debit|{BANKS})\b", re.I)


def is_bank(code: str, text: str) -> bool:
    code = (code or "").strip()
    return bool(code and BANK_CODE.fullmatch(code)) or bool(BANK_TEXT.search(text or ""))


def _staff(request):
    if not is_staff(request.user):
        raise PermissionDenied("Only SocialSpork staff can see discounts.")


def offer_key(code: str, text: str) -> str:
    """Same as the collector: the code, or the text when there is none."""
    said = (code or text or "").strip()
    if m := PERCENT.fullmatch(said):
        return f"{m[1]}%"
    return (code or "").strip().upper() or " ".join((text or "").lower().split())


def running_keys(offers: list) -> set:
    """Every key the offers on a listing answer to: each one's own, and the percentage it takes off. Same as the collector."""
    own = {offer_key(x.get("code"), x.get("text")) for x in offers} | {offer_key("", x.get("text")) for x in offers if x.get("text")}
    return own | {f"{n}%" for x in offers for n in re.findall(r"(?<!\d)(\d{1,2})\s*%\s*off", x.get("text") or "", re.I)}


def _outlet_name(o: BrandOutlet) -> str:
    return o.display_name


def _brands(picked: list) -> list[dict]:
    """For the form that updates many outlets: each brand with the outlets it would reach, whatever brand the list is showing."""
    outlets = BrandOutlet.objects.filter(is_active=True).select_related("brand").order_by("brand__name", "outlet_name")
    if picked:
        outlets = outlets.filter(id__in=picked)
    read = set(OutletOffers.objects.values_list("outlet_id", flat=True))
    brands: dict = {}
    for o in outlets:
        if o.id in read or any(getattr(o, f"{code}_id", None) for code, _ in PLATFORMS):
            brands.setdefault(o.brand_id, {"id": o.brand_id, "name": o.brand.name, "outlets": []})["outlets"].append({"id": o.id, "name": _outlet_name(o)})
    return list(brands.values())


@api_view(["GET"])
def discounts(request):
    _staff(request)
    live = {(r.outlet_id, r.platform): r for r in OutletOffers.objects.all()}
    expected: dict = {}
    for e in ExpectedOffer.objects.all():
        expected.setdefault((e.outlet_id, e.platform), []).append(e)
    partner: dict = {}
    for p in PartnerOffer.objects.filter(is_active=True):
        pct = p.discount_pct
        what = (f"{pct.normalize():f}% OFF" if pct <= 100 else f"Flat ₹{(pct / 100).normalize():f} off") if pct is not None else p.tag
        label = what + (f" up to ₹{p.discount_cap}" if p.discount_cap else "") + (f" above ₹{p.min_order}" if p.min_order else "")
        partner.setdefault((p.outlet_id, p.platform), []).append({"text": label, "tag": p.tag, "start": p.start_date, "end": p.end_date,
                                                                  "for_items": p.for_items, "slots": p.slots, "read_at": p.seen_at, "showing": p.showing,
                                                                  "compared_at": p.compared_at})
    rows, missing_total = [], 0
    outlets, log = BrandOutlet.objects.filter(is_active=True), OfferChange.objects.all()
    brand = request.query_params.get("brand", "")
    if brand.isdigit():  # one brand; without it, every brand
        outlets, log = outlets.filter(brand_id=brand), log.filter(outlet__brand_id=brand)
    picked = list(MenuWatch.objects.values_list("outlet_id", flat=True))
    if picked:  # the collector reads only these; with none picked it reads every outlet
        outlets, log = outlets.filter(id__in=picked), log.filter(outlet_id__in=picked)
    log = list(log.order_by("-seen_at")[:CHANGES_SHOWN])
    for o in outlets.select_related("brand").order_by("brand__name", "outlet_name"):
        for code, _ in PLATFORMS:
            if not getattr(o, f"{code}_id", None) and not live.get((o.id, code)):
                continue
            r = live.get((o.id, code))
            shown = [x for x in (r.offers if r else []) if not is_bank(x.get("code"), x.get("text"))]
            running = running_keys(shown)
            exp = [{"id": e.id, "code": e.code, "text": e.text, "is_active": e.is_active,
                    "missing": bool(r) and e.is_active and e.key not in running} for e in expected.get((o.id, code), [])
                   if not is_bank(e.code, e.text)]
            theirs = partner.get((o.id, code), [])
            missing = sum(1 for e in exp if e["missing"])
            missing_total += missing
            rows.append({"outlet_id": o.id, "outlet": _outlet_name(o), "res_id": str(getattr(o, f"{code}_id", None) or (r.res_id if r else "") or ""), "brand": o.brand.name, "brand_id": o.brand_id, "platform": code,
                         "offers": shown, "checked_at": r.checked_at if r else None,
                         "changed_at": r.changed_at if r else None, "expected": exp, "missing": missing,
                         "partner": theirs})
    names = {o.id: _outlet_name(o) for o in BrandOutlet.objects.filter(id__in={c.outlet_id for c in log}).select_related("brand")}
    changes = [{"outlet": names.get(c.outlet_id, ""), "platform": c.platform, "kind": c.kind, "code": c.code, "text": c.text, "seen_at": c.seen_at}
               for c in log if not is_bank(c.code, c.text)]
    checked = [r["checked_at"] for r in rows if r["checked_at"]]
    return Response({"rows": rows, "changes": changes, "brands": _brands(picked),
                     "summary": {"outlets_checked": len(checked), "outlets_listed": len(rows), "missing": missing_total,
                                 "last_check": max(checked) if checked else None}})


@api_view(["POST", "DELETE"])
def expected_offer(request, offer_id: int):
    """POST {is_active} switches a coupon on or off (off = ended on purpose, no alert); DELETE removes it from the list."""
    _staff(request)
    e = ExpectedOffer.objects.filter(pk=offer_id).first()
    if not e:
        return Response({"detail": "Not found"}, status=404)
    if request.method == "DELETE":
        e.delete()
        return Response(status=204)
    e.is_active = bool(request.data.get("is_active"))
    e.last_alerted_at = None
    e.save(update_fields=["is_active", "last_alerted_at"])
    return Response({"ok": True})
