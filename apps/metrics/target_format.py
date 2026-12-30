"""The one set Excel for targets: a sheet "By brand" and a sheet "By outlet", a row each and a column per month. It is downloaded with what is saved,
filled in, and uploaded on either targets page (brand_targets.py, targets.py), which still take their older sheets too.

A row is found by its Brand ID or Outlet ID, and the brand written next to it has to be the same one: a sheet of which only some columns were sorted
is refused row by row instead of giving a brand someone else's target. Only targets are read. An empty cell changes nothing, 0 removes a target."""

import re
from collections import defaultdict
from datetime import date
from io import BytesIO

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from rest_framework.decorators import api_view, permission_classes

from apps.outlets.models import Brand, BrandOutlet
from apps.outlets.staff_api import IsStaff

from . import brand_targets, targets
from .models import BrandTarget, SalesTarget
from .portfolio import read_filter

MONTHS = 6
RUPEES = "[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;#,##0"
BRAND_HEAD, OUTLET_HEAD = ["Client", "Brand", "Brand ID", "Shared group"], ["Client", "Brand", "Outlet", "City", "Zomato ID", "Swiggy ID", "Outlet ID"]
HOW = ["Fill in the yellow cells: the net sales wanted in that month, in rupees (for example 500000 or 5,00,000).",
       "By brand: one target for the whole brand, Zomato and Swiggy together.",
       "Shared group: when one target covers several brands, write the same group name next to each of them (for example Spice Route) and the target next to just one of them. 0 takes a brand out of its group.",
       "By outlet: one target for the outlet, Zomato and Swiggy together. Fill in only the sheet you need. A brand's own target always counts. Without one, its outlets' targets are added up, once every outlet that sells has a target.",
       "An empty cell changes nothing. 0 removes a saved target.",
       "Do not change Brand ID or Outlet ID. You can delete rows or month columns you do not need, or write another month in a heading, like Jan 2027.",
       "Only targets are read from this file. Sales always come from the dashboard.",
       "Upload it under Client portfolio, Delivery targets, Upload targets."]


def _months(first: date) -> list[date]:
    return [date(first.year + (first.month - 1 + i) // 12, (first.month - 1 + i) % 12 + 1, 1) for i in range(MONTHS)]


@api_view(["GET"])
@permission_classes([IsStaff])
def target_format(request):
    """The Excel to fill in, from ?month= on, with the targets saved so far."""
    first, only = targets._read_month(request), read_filter(request)
    resp = HttpResponse(_book(_months(first), only), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="target-format_{first:%Y-%m}.xlsx"'
    return resp


def _book(months: list[date], only: set[int] | None) -> bytes:
    navy, yellow, grey, line = (PatternFill("solid", fgColor=c) for c in ("0B1229", "FFFBE6", "F1F5F9", "1D4E89"))
    thin = Side(style="thin", color="E2E8F0")
    wb = Workbook()

    def sheet(ws, head, widths, rows, id_col):
        ws.append([*head, *(f"{m:%b %Y}" for m in months)])
        for r in rows:
            ws.append(r)
        n = len(head)
        for row in ws.iter_rows():
            for c in row:
                if c.data_type == "f":  # a name that starts with "=" is words, never a formula
                    c.data_type = "s"
                if c.row == 1:
                    c.font, c.fill, c.alignment, c.number_format = Font(bold=True, color="FFFFFF"), navy if c.column <= n else line, Alignment(horizontal="left" if c.column <= n else "center"), "@"
                    continue
                c.border = Border(bottom=thin, left=thin)
                c.number_format = RUPEES if c.column > n else "@"
                if c.column >= id_col:
                    c.fill = yellow if c.column > id_col else grey
        for i, w in enumerate([*widths, *[14] * len(months)], 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.row_dimensions[1].height = 24
        ws.freeze_panes = ws.cell(2, n + 1)
        ws.auto_filter.ref = ws.dimensions
        if ws.max_row > 1:
            check = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True, showErrorMessage=True, errorTitle="Target", error="Please write only the amount in rupees, like 500000.")
            ws.add_data_validation(check)
            check.add(f"{get_column_letter(n + 1)}2:{get_column_letter(n + len(months))}{ws.max_row}")

    ws = wb.active
    ws.title = "By brand"
    saved = {(t.brand_id, t.month): t.amount for t in BrandTarget.objects.filter(month__in=months)}
    brands = sorted(brand_targets._brands(only), key=lambda b: (b.client.name.lower(), b.name.lower()))
    sheet(ws, BRAND_HEAD, (30, 32, 10, 22), [[b.client.name, b.name, str(b.id), b.target_group or None, *(saved.get((b.id, m)) for m in months)] for b in brands], 3)

    kept = {(t.outlet_id, t.month): t.amount for t in SalesTarget.objects.filter(month__in=months, platform__isnull=True)}
    outlets = (BrandOutlet.objects.filter(is_active=True, brand__client__is_demo=False).select_related("brand__client")
               .order_by("brand__client__name", "brand__name", "city", "area", "outlet_name"))
    sheet(wb.create_sheet("By outlet"), OUTLET_HEAD, (26, 26, 28, 16, 13, 13, 10), [
        [o.brand.client.name, o.brand.name, o.area or o.outlet_name, o.city, *(str(x) if x else None for x in (o.zomato_id, o.swiggy_id)), str(o.id), *(kept.get((o.id, m)) for m in months)]
        for o in outlets if only is None or o.id in only], 7)

    how = wb.create_sheet("How to fill")
    how.column_dimensions["A"].width = 120
    how["A1"], how["A1"].font = "How to fill in the targets", Font(bold=True, size=14)
    for i, text in enumerate(HOW, 3):
        how.cell(i, 1, text).alignment = Alignment(wrap_text=True, vertical="top")
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------- reading it back ----------

def _heading(row) -> tuple[dict, dict] | None:
    """({"brandid": 2, "brand": 1, ...}, {column: month}) when the row is a heading of this format, else None."""
    names, months = {}, {}
    for i, cell in enumerate(row):
        month = targets._month(cell) if cell not in (None, "") else None
        if month:
            months[i] = month
        elif cell not in (None, ""):
            names.setdefault(re.sub(r"[^a-z]", "", str(cell).lower()), i)
    return (names, months) if months and ({"brandid", "outletid", "resid"} & set(names)) and not any("target" in n for n in names) else None


def read(file) -> dict | None:
    """None when the file is not in this format. Else {"brands": {(brand id, month): amount}, "outlets": {(outlet id, month): amount},
    "groups": {brand id: shared group, "" to take it out}, "problems"}."""
    try:
        file.seek(0)
        book = load_workbook(file, read_only=True, data_only=True)
        sheets = [(ws.title, [list(r) for _, r in zip(range(20000), ws.iter_rows(values_only=True))]) for ws in book.worksheets[:10]]
    except Exception:  # not a workbook: the older reader says so
        return None
    finally:
        file.seek(0)
    parts = []
    for title, rows in sheets:
        at = next((i for i, r in enumerate(rows[:15]) if _heading(r)), None)
        if at is not None:
            parts.append((title, at, *_heading(rows[at]), rows))
    if not parts:
        return None
    key, today = brand_targets.key, timezone.localdate()
    brands, by_name = {b.id: b for b in brand_targets._brands()}, defaultdict(list)
    for b in brands.values():
        by_name[key(b.name)].append(b.id)
    places = {str(o.id): o for o in BrandOutlet.objects.filter(brand__client__is_demo=False).select_related("brand")}
    got, problems, groups = {"brands": {}, "outlets": {}}, [], {}
    twice = set()
    for title, start, names, months, rows in parts:
        kind = "outlets" if {"outletid", "resid"} & set(names) else "brands"
        known = {"client", "brand", "brandid", "outlet", "city", "app", "resid", "zomatoid", "swiggyid", "outletid", "sharedgroup"}
        if kind == "outlets" and "outletid" not in names:  # the first version of this sheet had a row per app
            if any(i < len(r) and r[i] not in (None, "") for r in rows[start + 1:] for i in months):
                problems.append(f"{title}: this is the older format, with a target per app. Please download the target format again, it has one target per outlet")
            continue
        for i, cell in enumerate(rows[start]):  # a month nobody can read must not be dropped without a word
            if i not in months and cell not in (None, "") and re.sub(r"[^a-z]", "", str(cell).lower()) not in known and any(i < len(r) and r[i] not in (None, "") for r in rows[start + 1:]):
                problems.append(f"{title}: the heading “{cell}” is not a month, write it like Jan 2027")
        for m in {m for m in months.values() if abs((m - today).days) > 400}:
            problems.append(f"{title}: {m:%b %Y} is too far away")
        if len(set(months.values())) < len(months):
            problems.append(f"{title}: a month is there twice, nothing was taken from this sheet")
            continue
        for n, row in enumerate(rows[start + 1:], start + 2):
            cell = lambda k: re.sub(r"\.0$", "", str(row[names[k]]).strip().lstrip("'")) if k in names and names[k] < len(row) and row[names[k]] is not None else ""
            filled = {m: row[i] for i, m in months.items() if i < len(row) and str(row[i] if row[i] is not None else "").strip() and abs((m - today).days) <= 400}
            share = " ".join(cell("sharedgroup").split())[:120] if kind == "brands" else ""
            if not filled and not share:
                continue
            brand, why, where = cell("brand"), "", None
            if kind == "brands":
                bid = cell("brandid")
                if not bid and not brand:
                    continue  # a line of the sheet's own, such as a sum
                same = [int(bid)] if bid.isdigit() and int(bid) in brands else [] if bid else by_name.get(key(brand), [])
                if len(same) != 1:
                    why = f"Brand ID {bid} is not a brand in the dashboard" if bid else f"{brand}: no brand has this name, or several do. Please fill in its Brand ID"
                elif brand and key(brands[same[0]].name) != key(brand):
                    why = f"Brand ID {bid} is {brands[same[0]].name}, but the row says {brand}"
                else:
                    where = (same[0],)
            else:
                oid = cell("outletid")
                if not oid and not brand:
                    continue
                if oid not in places:
                    why = f"Outlet ID {oid} is not an outlet in the dashboard" if oid else "no Outlet ID"
                elif brand and key(places[oid].brand.name) != key(brand):
                    why = f"Outlet ID {oid} is an outlet of {places[oid].brand.name}, but the row says {brand}"
                else:
                    where = (places[oid].id,)
            if why:
                problems.append(f"{title}, row {n}: {why}")
                continue
            if share:
                share = "" if share == "0" else share
                if groups.setdefault(where[0], share) != share:
                    problems.append(f"{title}, row {n}: this brand is there twice with different shared groups")
            for m, value in filled.items():
                amount, k = targets._amount(value), (*where, m)
                if amount is None:
                    problems.append(f"{title}, row {n}: “{value}” for {m:%b %Y} is not an amount")
                elif (kind, k) in twice or got[kind].get(k, amount) != amount:
                    problems.append(f"{title}, row {n}: this {kind[:-1]} is there twice for {m:%b %Y} with different targets")
                    got[kind].pop(k, None)
                    twice.add((kind, k))
                else:
                    got[kind][k] = amount
    return {**got, "groups": groups, "problems": problems}


def take(file) -> dict | None:
    """Save a filled sheet of this format and say what changed; None when the file is an older sheet."""
    got = read(file)
    if got is None:
        return None
    was = {(t.brand_id, t.month): t.amount for t in BrandTarget.objects.filter(brand_id__in={k[0] for k in got["brands"]})}
    had = {(t.outlet_id, t.month): t.amount for t in SalesTarget.objects.filter(outlet_id__in={k[0] for k in got["outlets"]}, platform__isnull=True)}
    new = lambda found, old: {k: v for k, v in found.items() if (old.get(k) or 0) != v}
    brands, outlets = new(got["brands"], was), new(got["outlets"], had)
    with transaction.atomic():
        a, b = brand_targets.store(brands), targets.store({(o, None, m): v for (o, m), v in outlets.items()})
        named = {x.id: x.target_group for x in Brand.objects.filter(id__in=got["groups"])}
        moved = [i for i, label in got["groups"].items() if named[i] != label]
        for i in moved:
            Brand.objects.filter(id=i).update(target_group=got["groups"][i])
        if moved:
            alone = defaultdict(list)
            for x in brand_targets._brands():
                if x.target_group:
                    alone[brand_targets.group_key(x.target_group)].append(x)
            got["problems"] += [f"Shared group {v[0].target_group}: only {v[0].name} is in it, so nothing is shared yet" for v in alone.values() if len(v) == 1]
    return {"saved": a["saved"] + b["saved"], "saved_brands": a["saved"], "saved_outlets": b["saved"], "removed": a["removed"] + b["removed"],
            "grouped": len(moved), "same": len(got["brands"]) + len(got["outlets"]) - len(brands) - len(outlets), "blank": 0, "problems": got["problems"], "unknown": [], "brands": [],
            "months": sorted({*a["months"], *b["months"]})}
