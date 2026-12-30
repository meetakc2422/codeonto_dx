"""Bulk CSV upload of a brand's stores and their Zomato / Swiggy / Google ids.

Columns (header row required, any order, case-insensitive):
    store_name, area, city, ownership, zomato_res_id, swiggy_id, google_location_id,
    district_id, dineout_id, eazydiner_link (dine-in; blank, N/A or CLOSED leaves the store as it is)

A row whose store_name matches an existing store of the brand updates it; otherwise a new
store is created. Every row is checked first (preview); saving is all-or-nothing and only
happens when no row has an error.

ownership is coco or foco ("not set" clears it; blank leaves it as it is). A file with only
zomato_res_id / swiggy_id and ownership just marks the stores holding those ids, in any of
the client's brands, and touches nothing else.

A file with zomato_res_id and swiggy_id (or z_rid and s_rid) and no store_name or ownership links
each Swiggy id to the store holding the Zomato id (apps/outlets/res_links.py). There, rows with
problems are skipped and the rest are saved.
"""

import csv
import io

from django.db import transaction
from django.utils import timezone

from . import dine_in
from .catalog import CATALOGS
from .mapping import MappingConflict, MappingError, save_brand_outlets
from .res_links import import_links
from .models import Brand, BrandOutlet

COLUMNS = {"store_name": "outlet_name", "area": "area", "city": "city",
           "ownership": "ownership", "zomato_res_id": "zomato", "swiggy_id": "swiggy", "google_location_id": "google",
           "district_id": "district", "dineout_id": "dineout", "eazydiner_link": "eazydiner"}
ALIASES = {"outlet_name": "store_name", "store": "store_name", "outlet": "store_name", "zomato": "zomato_res_id",
           "zomato_id": "zomato_res_id", "res_id": "zomato_res_id", "swiggy": "swiggy_id", "google": "google_location_id",
           "google_id": "google_location_id", "location_id": "google_location_id", "z_rid": "zomato_res_id", "s_rid": "swiggy_id",
           "district_res_id": "district_id", "district": "district_id", "dineout_res_id": "dineout_id", "dineout": "dineout_id",
           "eazydiner": "eazydiner_link", "eazy_diner_link": "eazydiner_link", "eazydiner_url": "eazydiner_link", "eazy_diner_res_id": "eazydiner_link"}
NOTHING = {"", "n/a", "na", "closed", "-"}
MAX_ROWS = 2000
REFERENCE = "reference_name"  # only there so a person can tell the rows apart
OWNERSHIP = {"coco": "coco", "company_owned": "coco", "company": "coco", "foco": "foco", "franchise_owned": "foco",
             "franchise": "foco", "not_set": "", "none": ""}


def ownership_only(rows: list[dict]) -> bool:
    keys = set().union(*rows) - {"line"} if rows else set()
    return "ownership" in keys and keys <= {"ownership", "zomato", "swiggy"}


def _read_ownership(row: dict, errors: list[str]) -> None:
    """Turn the cell into the stored value; a blank cell is dropped, so the store keeps what it has."""
    raw = row.pop("ownership", "")
    if not raw:
        return
    key = raw.strip().lower().replace(" ", "_")
    if key in OWNERSHIP:
        row["ownership"] = OWNERSHIP[key]
    else:
        errors.append(f"ownership '{raw}' must be coco, foco or not set")


def _header(name: str) -> str:
    key = name.strip().lower().replace(" ", "_")
    return ALIASES.get(key, key)


def parse(text: str) -> tuple[list[dict], list[str]]:
    """CSV text -> rows keyed by our field names, plus file-level errors."""
    reader = csv.reader(io.StringIO(text.lstrip("﻿")))
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        return [], ["The file is empty"]
    header = [_header(h) for h in rows[0]]
    ids = {"zomato_res_id", "swiggy_id"} & set(header)
    if "store_name" not in header and not ("ownership" in header and ids) and len(ids) < 2:
        return [], ["Header row must include store_name, or zomato_res_id and swiggy_id, or ownership with either id (columns: "
                    + ", ".join(COLUMNS) + ")"]
    if "store_name" not in header and {"district_id", "dineout_id", "eazydiner_link"} & set(header):
        return [], ["The dine-in columns need store_name in the header row, to know which store each line is for"]
    unknown = [h for h in header if h and h not in COLUMNS and h != REFERENCE]
    if len(rows) - 1 > MAX_ROWS:
        return [], [f"At most {MAX_ROWS} rows per upload"]
    parsed = []
    for line_no, r in enumerate(rows[1:], start=2):
        values = {header[i]: (r[i].strip() if i < len(r) else "") for i in range(len(header)) if header[i] in COLUMNS}
        parsed.append({"line": line_no, **{COLUMNS[k]: v for k, v in values.items()}})
    return parsed, [f"Ignored unknown column(s): {', '.join(unknown)}"] if unknown else []


def check(brand: Brand, rows: list[dict], assign_unowned: bool = False) -> list[dict]:
    """Annotate each row with action (create/update) and its errors. No writes."""
    existing = {o.outlet_name.strip().lower(): o for o in brand.outlets.all()}
    seen_ids: dict[tuple, int] = {}
    seen_names: dict[str, int] = {}
    for row in rows:
        errors = []
        _read_ownership(row, errors)
        name = row.get("outlet_name", "")
        store = existing.get(name.lower()) if name else None
        row["action"] = "update" if store else "create"
        row["id"] = store.id if store else None
        if not name:
            errors.append("store_name is empty")
        elif name.lower() in seen_names:
            errors.append(f"store_name repeats line {seen_names[name.lower()]}")
        else:
            seen_names[name.lower()] = row["line"]
        for code, fname in BrandOutlet.PLATFORM_FIELDS.items():
            ext = row.get(code, "")
            if not ext:
                continue
            if (code, ext) in seen_ids:
                errors.append(f"{code} {ext} repeats line {seen_ids[(code, ext)]}")
                continue
            seen_ids[(code, ext)] = row["line"]
            model, pk, _, _ = CATALOGS[code]
            item = model.objects.select_related("brand_outlet__brand").filter(**{pk: ext}).first()
            if not item:
                errors.append(f"{code} {ext} not found in catalog")
            elif item.client_id != brand.client_id and not (assign_unowned and item.client_id is None):
                errors.append(f"{code} {ext} is not in {brand.client}'s access")
            elif not item.is_active:
                errors.append(f"{code} {ext} is inactive")
            else:
                bo = getattr(item, "brand_outlet", None)
                if bo and bo.id != row["id"]:
                    errors.append(f"{code} {ext} is already used by {bo.brand} · {bo.outlet_name}")
        zomato = row["zomato"] if "zomato" in row else (store.zomato_id if store else None)
        for field in dine_in.FIELDS:
            if row.get(field, "").lower() in NOTHING:
                row.pop(field, None)
                continue
            value = row[field]
            if (field, value) in seen_ids:
                errors.append(f"{dine_in.FIELDS[field]} {value} repeats line {seen_ids[(field, value)]}")
                continue
            seen_ids[(field, value)] = row["line"]
            wrong = dine_in.problem(brand, field, value, row["id"], zomato)
            if wrong:
                errors.append(wrong)
        row["errors"] = errors
    return rows


def check_ownership(brand: Brand, rows: list[dict]) -> list[dict]:
    """Find each row's store by its ids across the client's brands. No writes."""
    stores = list(BrandOutlet.objects.filter(brand__client_id=brand.client_id).select_related("brand"))
    by_id = {(code, getattr(s, f"{code}_id")): s for s in stores for code in ("zomato", "swiggy") if getattr(s, f"{code}_id")}
    seen: dict[int, int] = {}
    for row in rows:
        errors: list[str] = []
        _read_ownership(row, errors)
        found = {}
        ids = [(code, row[code]) for code in ("zomato", "swiggy") if row.get(code)]
        for code, ext in ids:
            store = by_id.get((code, ext))
            if store:
                found[store.pk] = store
            else:
                errors.append(f"{code} {ext} is not mapped to any of {brand.client}'s stores")
        if not ids:
            errors.append("give a zomato_res_id or a swiggy_id")
        if len(found) > 1:
            errors.append("the two ids belong to different stores")
        store = next(iter(found.values())) if len(found) == 1 else None
        if store and store.pk in seen:
            errors.append(f"same store as line {seen[store.pk]}")
        elif store:
            seen[store.pk] = row["line"]
        row["id"] = store.pk if store else None
        row["outlet_name"] = f"{store.brand.name} · {store.outlet_name}" if store else ""
        row["city"] = store.city if store else ""
        row["action"] = "update" if store and "ownership" in row and row["ownership"] != store.ownership else "unchanged"
        row["errors"] = errors
    return rows


def links_ids(rows: list[dict]) -> bool:
    keys = set().union(*rows) if rows else set()
    return "outlet_name" not in keys and {"zomato", "swiggy"} <= keys and not ownership_only(rows)


def import_csv(brand: Brand, text: str, commit: bool, assign_unowned: bool = False) -> dict:
    rows, file_errors = parse(text)
    if links_ids(rows):
        return import_links(brand, rows, file_errors, commit, assign_unowned)
    only = ownership_only(rows)
    if rows:
        rows = check_ownership(brand, rows) if only else check(brand, rows, assign_unowned)
    bad = [r for r in rows if r["errors"]]
    result = {"rows": rows, "file_errors": file_errors, "committed": False, "ownership_only": only,
              "summary": {"rows": len(rows), "create": sum(r["action"] == "create" for r in rows),
                          "update": sum(r["action"] == "update" for r in rows), "errors": len(bad)}}
    blocking = [e for e in file_errors if not e.startswith("Ignored")]
    if not commit or bad or blocking or not rows:
        return result
    if only:
        with transaction.atomic():
            for value in {r["ownership"] for r in rows if r["action"] == "update"}:
                BrandOutlet.objects.filter(pk__in=[r["id"] for r in rows if r["action"] == "update" and r["ownership"] == value]) \
                    .update(ownership=value, updated_at=timezone.now())
        result["committed"] = True
        return result
    payload = [{"id": r["id"], **{k: r[k] for k in ("outlet_name", "area", "city", "ownership", "zomato", "swiggy", "google", *dine_in.FIELDS) if k in r}}
               for r in rows]
    try:
        save_brand_outlets(brand, payload, [], move_conflicts=False, assign_unowned=assign_unowned)
    except (MappingError, MappingConflict) as e:  # something changed between check and save
        result["file_errors"].append(f"Not saved: {e if isinstance(e, MappingError) else e.conflicts}")
        return result
    result["committed"] = True
    return result
