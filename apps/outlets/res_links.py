"""Link Swiggy ids to stores by Zomato res id, from a sheet that pairs them.

Each row finds the client's store (any brand) holding the Zomato id and gives it the Swiggy id. A Swiggy id that sits
on a Swiggy-only row of its own moves over with its history. Anything that needs a person to decide is skipped.
"""

from django.db import transaction

from .mapping import MappingConflict, MappingError, save_brand_outlets
from .models import Brand, BrandOutlet, SwiggyOutlet

EMPTY = ("", "null", "[null]")


def _label(store: BrandOutlet) -> str:
    return f"{store.brand.name} · {store.outlet_name}"


def check_links(brand: Brand, rows: list[dict], assign_unowned: bool) -> list[dict]:
    """Annotate each row with action (add / move / unchanged / skip) and why. No writes."""
    stores = BrandOutlet.objects.filter(brand__client_id=brand.client_id).select_related("brand")
    by_zomato = {s.zomato_id: s for s in stores if s.zomato_id}
    by_swiggy = {s.swiggy_id: s for s in stores if s.swiggy_id}
    wanted = [r.get("swiggy", "") for r in rows]
    catalog = {i.swiggy_id: i for i in SwiggyOutlet.objects.filter(swiggy_id__in=wanted)}
    taken = set(BrandOutlet.objects.filter(swiggy_id__in=wanted).exclude(brand__client_id=brand.client_id).values_list("swiggy_id", flat=True))
    pairs = [(r.get("zomato", ""), r.get("swiggy", "")) for r in rows]
    repeated = [{v for v in column if v not in EMPTY and column.count(v) > 1} for column in zip(*pairs)]

    for row in rows:
        zomato, swiggy = row.get("zomato", ""), row.get("swiggy", "")
        errors, note, action = [], "", "skip"
        store, other = by_zomato.get(zomato), by_swiggy.get(swiggy)
        item = catalog.get(swiggy)
        if zomato.lower() in EMPTY or swiggy.lower() in EMPTY:
            errors.append("needs both a Zomato and a Swiggy id")
        elif zomato in repeated[0] or swiggy in repeated[1]:
            errors.append("an id in this row is also in another row")
        elif not store:
            errors.append(f"zomato {zomato} is not mapped to any of {brand.client}'s stores")
        elif store.swiggy_id == swiggy:
            action = "unchanged"
        elif store.swiggy_id:
            errors.append(f"this store already has swiggy {store.swiggy_id}")
        elif not item:
            errors.append(f"swiggy {swiggy} not found in catalog")
        elif swiggy in taken or (item.client_id != brand.client_id and not (assign_unowned and item.client_id is None)):
            errors.append(f"swiggy {swiggy} is not in {brand.client}'s access")
        elif other and (other.zomato_id or other.google_id):
            errors.append(f"swiggy {swiggy} is on {_label(other)}, which has other ids too")
        elif other:
            action, note = "move", f"moves from {_label(other)} with its history"
        elif not item.is_active:
            errors.append(f"swiggy {swiggy} is inactive")
        else:
            action = "add"
        row.update(id=store.pk if store else None, outlet_name=_label(store) if store else "", city=store.city if store else "",
                   action=action, note=note, errors=errors, source=other.pk if action == "move" else None)
    return rows


@transaction.atomic
def _link(row: dict, assign_unowned: bool) -> str:
    store = BrandOutlet.objects.select_related("brand").get(pk=row["id"])
    save_brand_outlets(store.brand, [{"id": store.pk, "outlet_name": store.outlet_name, "swiggy": row["swiggy"]}], [],
                       move_conflicts=True, assign_unowned=assign_unowned)
    return _retire(row["source"], store.pk) if row["source"] else ""


def _retire(source_id: int, target_id: int) -> str:
    """Delete the row a Swiggy id moved away from, but only when nothing would be lost with it."""
    source, target = BrandOutlet.objects.get(pk=source_id), BrandOutlet.objects.get(pk=target_id)
    if source.ownership and not target.ownership:
        BrandOutlet.objects.filter(pk=target.pk).update(ownership=source.ownership)
    left = False
    for rel in BrandOutlet._meta.related_objects:
        if rel.many_to_many:  # managers and alert recipients assigned to the old row now get the kept one
            for holder in rel.related_model.objects.filter(**{rel.field.name: source}):
                getattr(holder, rel.field.name).add(target)
        elif rel.related_model.objects.filter(**{rel.field.name: source}).exists():
            left = True
    if left:
        return f"the old row '{source.outlet_name}' still holds other data, so it was kept"
    source.delete()
    return ""


def import_links(brand: Brand, rows: list[dict], file_errors: list[str], commit: bool, assign_unowned: bool) -> dict:
    rows = check_links(brand, rows, assign_unowned)
    done = False
    if commit:
        for row in rows:
            if row["action"] not in ("add", "move"):
                continue
            try:
                row["note"] = _link(row, assign_unowned) or row["note"]
                done = True
            except (MappingError, MappingConflict) as e:  # something changed between check and save
                row["action"], row["errors"] = "skip", [str(e) if isinstance(e, MappingError) else "id is in use"]
    count = {a: sum(r["action"] == a for r in rows) for a in ("add", "move", "unchanged")}
    return {"rows": rows, "file_errors": file_errors, "committed": done, "link": True,
            "summary": {"rows": len(rows), **count, "errors": sum(bool(r["errors"]) for r in rows)}}
