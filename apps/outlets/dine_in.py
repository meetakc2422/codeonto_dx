"""An outlet's three dine-in ids, set by staff on Brands & Outlets or by its CSV upload.

district    District's id. It is kept as the outlet's Zomato id, marked as dining: one outlet holds one such id, so a restaurant whose
            delivery id is a different number needs a second outlet for dine-in. An id our Zomato logins never listed is added here.
dineout     Swiggy Dineout's id.
eazydiner   the restaurant's page on eazydiner.com (metrics/eazydiner.py reads its offers)."""

from .models import Brand, BrandOutlet, ZomatoOutlet

FIELDS = {"district": "District ID", "dineout": "Dineout ID", "eazydiner": "EazyDiner link"}


def current(bo: BrandOutlet) -> dict[str, str]:
    row = getattr(bo, "eazydiner", None)
    return {"district": bo.zomato_id if bo.zomato and bo.zomato.is_dining else "", "dineout": bo.dineout_id or "",
            "eazydiner": f"https://www.eazydiner.com/{row.code}" if row else ""}


def eazy_code(value: str) -> str | None:
    from apps.metrics.eazydiner import code_of

    return code_of(value) or code_of(f"eazydiner.com/{value}")


def problem(brand: Brand, field: str, value: str, outlet_id: int | None, zomato_id: str | None, leaving=()) -> str | None:
    """Why this value can't be saved on the outlet (None = it can). leaving: outlets being deleted in the same save."""
    others = BrandOutlet.objects.exclude(pk=outlet_id).exclude(pk__in=leaving).select_related("brand")
    if field == "eazydiner":
        code = eazy_code(value)
        if not code or len(code) > 250:
            return "EazyDiner needs the restaurant's page link from eazydiner.com, not only its number"
        used = others.filter(eazydiner__code=code).first()
    else:
        if not (value.isascii() and value.isdigit() and len(value) <= 32):
            return f"{FIELDS[field]} '{value}' must be a number"
        if field == "dineout":
            used = others.filter(dineout_id=value).first()
        else:
            if zomato_id and zomato_id != value:
                return (f"This outlet's Zomato ID is {zomato_id}. District ID {value} is a different listing, so add a separate outlet for dine-in "
                        "and put the District ID there")
            item = ZomatoOutlet.objects.filter(pk=value).first()
            if item and item.client_id not in (None, brand.client_id):
                return f"District ID {value} belongs to another client"
            used = others.filter(zomato_id=value).first()
    return f"{FIELDS[field]} {value} is already used by {used.brand} · {used.outlet_name}" if used else None


def save(bo: BrandOutlet, values: dict[str, str], leaving=()) -> str | None:
    """Put the given ids on a saved outlet ('' clears one). Returns the first problem; the caller then undoes everything."""
    from apps.metrics import eazydiner

    now = current(bo)
    for field, value in values.items():
        if value == now[field]:
            continue
        if value and (wrong := problem(bo.brand, field, value, bo.pk, bo.zomato_id, leaving)):
            return wrong
        if field == "dineout":
            if value:  # a row merged into this one still holds it until it is deleted
                BrandOutlet.objects.filter(pk__in=leaving, dineout_id=value).update(dineout_id=None)
            bo.dineout_id = value or None
        elif field == "eazydiner":
            eazydiner.link(bo, eazy_code(value)) if value else eazydiner.EazyDinerOutlet.objects.filter(outlet=bo).delete()
        elif value:
            BrandOutlet.objects.filter(pk__in=leaving, zomato_id=value).update(zomato=None)
            item, _ = ZomatoOutlet.objects.get_or_create(pk=value, defaults={"name": bo.brand.name, "area": bo.area, "city": bo.city})
            item.client_id, item.is_dining, item.is_active = bo.brand.client_id, True, True
            item.save()
            bo.zomato = item
        else:  # the id stays as the outlet's Zomato id, only no longer as a dining one
            ZomatoOutlet.objects.filter(pk=now["district"]).update(is_dining=False)
    return None
