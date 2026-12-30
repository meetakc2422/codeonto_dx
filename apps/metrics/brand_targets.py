"""Client portfolio, "Delivery targets" by brand: one net sales target per brand and month, Zomato and Swiggy together, as the team's own sheet has it.

For every brand: the month before (Zomato, Swiggy, total), the growth the target asks for over it, the target per day (over the real number of days
of the month), sales so far, the average per day, how far that is ahead of or behind the target per day, and what each day left has to bring.

Net sales is the portfolio's own figure (portfolio.py). Today is never counted. An app whose latest days are not in yet (Swiggy's come late) is
averaged over the days up to its last one, so a late figure does not read as a bad day; more than MAX_LATE days without figures count as days.

The sheet needs a Brand and a Target column. A name is matched as written (without "[All Outlets]", capitals and signs); any other name is given back
for staff to pick the brand once, and remembered (BrandSheetName). Nothing is guessed."""

import difflib
import re
from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO

from django.db import connection, transaction
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.outlets.models import Brand, BrandOutlet
from apps.outlets.staff_api import IsStaff

from .models import BrandSheetName, BrandTarget, SalesTarget
from .portfolio import _SQL, month_days, read_filter
from .targets import _amount, _month, _read_month

APPS = ("zomato", "swiggy")
MAX_LATE = 3          # days an app's figures may lag before a missing day counts as a day
FULL_ENOUGH = 0.9     # the share of the month before that must have figures for a growth to be shown
MONTHS = {date(2000, m, 1).strftime("%B").lower(): m for m in range(1, 13)}


def key(name) -> str:
    """'The Beer Mug [All Outlets]' -> 'thebeermug': how two names are compared."""
    text = re.sub(r"[\[(]\s*all outlets?\s*[\])]", "", str(name or "").lower())
    return "".join(ch for ch in text if ch.isalnum())


def _brands(only: set[int] | None = None) -> list[Brand]:
    """Every brand of a real client with an active outlet (or one of the outlets picked)."""
    outlets = BrandOutlet.objects.filter(brand__client__is_demo=False)
    outlets = outlets.filter(is_active=True) if only is None else outlets.filter(id__in=only, is_active=True)
    return list(Brand.objects.filter(id__in=outlets.values("brand_id")).select_related("client").order_by("name", "id"))


# ---------- how it is going ----------

def _pct(a, b):
    return round(100 * (a / b - 1), 2) if a is not None and b else None


def _app(sales: dict, first: date, last: date) -> dict:
    """One brand on one app from first to last (the days that are over): {sold, days: those with figures, avg}."""
    n = (last - first).days + 1
    had = {d: v for d, v in sales.items() if first <= d <= last}
    if not had:
        return {"sold": None, "days": 0, "avg": None}
    upto = (max(had) - first).days + 1
    sold = sum(had.values())
    return {"sold": round(sold, 2), "days": len(had), "avg": sold / (upto if n - upto <= MAX_LATE else n)}


def _sum(values):
    have = [v for v in values if v is not None]
    return round(sum(have), 2) if have else None


def figures(target, now: dict, before: dict, n_days: int, elapsed: int, before_days: int, before_over: bool) -> dict:
    """The row of one brand, from what _app gives for each app this month and the month before."""
    sold, last = _sum(a["sold"] for a in now.values()), _sum(a["sold"] for a in before.values())
    avg = _sum(a["avg"] for a in now.values())
    seen = max((a["days"] for a in before.values()), default=0)
    need = target / n_days if target else None
    left = n_days - elapsed
    return {
        "target": target, "need": round(need, 2) if need else None,
        "last": {**{p: before[p]["sold"] for p in APPS}, "total": last, "days": seen},
        "growth": _pct(target, last) if target and before_over and seen >= FULL_ENOUGH * before_days else None,
        "now": {**{p: now[p]["sold"] for p in APPS}, "total": sold},
        "avg": avg, "pace": _pct(avg, need) if need else None, "reached": round(100 * sold / target, 1) if target and sold is not None else None,
        "need_now": round(max(0.0, target - (sold or 0)) / left, 2) if target and left and elapsed else None,
    }


def status(r: dict, over: bool) -> str | None:
    """In one word how a row with a target is going; None without a target or before there is anything to compare."""
    if not r["target"] or r["now"]["total"] is None:
        return None
    if over:
        return "reached" if r["now"]["total"] >= r["target"] else "near_miss" if r["reached"] >= 90 else "missed"
    if r["need_now"] == 0:
        return "reached"
    return None if r["pace"] is None else "on" if r["pace"] >= 0 else "near" if r["pace"] >= -10 else "behind"


def group(rows: list[dict], n_days: int, elapsed: int) -> dict:
    """Several brands as one row. When any of them has a target only those are added up, so that the sales and the target are of the same brands."""
    rows = [r for r in rows if r["target"]] or rows
    grown = [r for r in rows if r["growth"] is not None]
    paced = [r for r in rows if r["target"] and r["avg"] is not None]
    add = lambda get: _sum(get(r) for r in rows)
    target, sold = add(lambda r: r["target"]), add(lambda r: r["now"]["total"])
    return {
        "target": target, "need": add(lambda r: r["need"]),
        "last": {p: add(lambda r, p=p: r["last"][p]) for p in (*APPS, "total")}, "now": {p: add(lambda r, p=p: r["now"][p]) for p in (*APPS, "total")},
        "growth": _pct(sum(r["target"] for r in grown), sum(r["last"]["total"] for r in grown)) if grown else None,
        "avg": add(lambda r: r["avg"]), "pace": _pct(sum(r["avg"] for r in paced), sum(r["target"] for r in paced) / n_days) if paced else None,
        "reached": round(100 * (sold or 0) / target, 1) if target and elapsed else None,
        "need_now": add(lambda r: r["need_now"]), "missing": sum(r["missing"] for r in rows)}


def group_key(label: str) -> str:
    return " ".join(str(label or "").split()).casefold()


def shared_groups(brands: list[Brand]) -> dict[str, list[Brand]]:
    """{group: its brands}, of the brands that share one target: two or more with the same words in target_group."""
    out = defaultdict(list)
    for b in brands:
        if group_key(b.target_group):
            out[group_key(b.target_group)].append(b)
    return {k: v for k, v in out.items() if len(v) > 1}


def _merge(apps: list[dict]) -> dict:
    """What _app gives for several brands on one app, as one."""
    return {"sold": _sum(a["sold"] for a in apps), "days": max(a["days"] for a in apps), "avg": _sum(a["avg"] for a in apps)}


def build(month: date, today: date | None = None, only: set[int] | None = None) -> dict:
    today = today or timezone.localdate()
    days = month_days(month)
    prev = (month - timedelta(days=1)).replace(day=1)
    elapsed = sum(d < today for d in days)
    sales: dict = defaultdict(lambda: defaultdict(float))   # (brand, app) -> day -> net sales
    outlets: dict = defaultdict(set)                        # (brand, outlet, app) -> days with figures this month
    by_outlet: dict = defaultdict(lambda: defaultdict(float))  # (outlet, app) -> day -> net sales
    places = {o.id: o for o in BrandOutlet.objects.filter(brand__client__is_demo=False).select_related("brand")}
    brand_of = {i: o.brand_id for i, o in places.items()}
    end = min(days[-1], today - timedelta(days=1))
    with connection.cursor() as cur:
        cur.execute(_SQL, {"start": prev, "end": end, "platform": None})
        for _, outlet_id, app, day, net, *_ in cur.fetchall():
            if net is None or outlet_id not in brand_of:
                continue
            sales[(brand_of[outlet_id], app)][day] += float(net)
            by_outlet[(outlet_id, app)][day] += float(net)
            if day >= month:
                outlets[(brand_of[outlet_id], outlet_id, app)].add(day)
    missing, gaps = defaultdict(int), defaultdict(int)      # days without figures: per brand, per outlet
    for (brand_id, outlet_id, _), had in outlets.items():
        n = (end - min(had)).days + 1 - len(had)
        missing[brand_id] += n
        gaps[outlet_id] += n
    saved = {t.brand_id: float(t.amount) for t in BrandTarget.objects.filter(month=month)}
    of_outlet = {t.outlet_id: float(t.amount) for t in SalesTarget.objects.filter(month=month, platform__isnull=True)}  # shown inside the brand
    prev_end, none = month - timedelta(days=1), {"sold": None, "days": 0, "avg": None}
    over, before_days = elapsed == len(days), (month - prev).days

    def row(source, ks, target, missed):
        """The figures of a brand, an outlet or brands that share a target, from their days in source."""
        now = {p: _merge([_app(source.get((k, p), {}), month, end) for k in ks]) if elapsed else none for p in APPS}
        before = {p: _merge([_app(source.get((k, p), {}), prev, min(prev_end, end)) for k in ks]) if prev <= end else none for p in APPS}
        r = {"missing": missed, **figures(target, now, before, len(days), elapsed, before_days, prev_end < today)}
        return {**r, "status": status(r, over)}

    inside: dict = defaultdict(list)                        # brand -> its outlets with sales in these two months or a target
    for oid in {oid for oid, _ in by_outlet} | (set(of_outlet) & set(places)):
        o = places[oid]
        inside[o.brand_id].append({"id": oid, "name": o.area or o.outlet_name or o.display_name, "city": o.city or "", **row(by_outlet, [oid], of_outlet.get(oid), gaps[oid])})
    for found in inside.values():
        found.sort(key=lambda o: (-(o["now"]["total"] or 0), -(o["last"]["total"] or 0), o["name"].lower()))
    # a brand without a target of its own: its outlets' targets added up, but only once every outlet that sells has one, or a part would stand for the whole
    summed = {}
    for brand_id, found in inside.items():
        having = [o["target"] for o in found if o["target"]]
        if having and brand_id not in saved and all(o["target"] for o in found if o["now"]["total"]):
            summed[brand_id] = sum(having)
    # brands that share a target: always all of them, also when the filter picks one, or the target would stand against a part of its sales
    everyone = _brands()
    groups = shared_groups(everyone)
    in_group = {b.id: k for k, bs in groups.items() for b in bs}
    picked = {b.id for b in (_brands(only) if only is not None else everyone)}
    wanted = {in_group[i] for i in picked if i in in_group}
    rows = [{"id": b.id, "name": b.name, "client": b.client.name, "client_id": b.client_id, "shared": b.id in in_group, "from_outlets": b.id in summed and b.id not in in_group,
             **row(sales, [b.id], None if b.id in in_group else saved.get(b.id, summed.get(b.id)), missing[b.id]), "outlets": inside.get(b.id, [])}
            for b in everyone if b.id in picked or in_group.get(b.id) in wanted]
    clients, shared = [], []
    for k in sorted(wanted):
        ids = [b.id for b in groups[k]]
        target = sum(saved.get(i, 0) for i in ids) or None  # written next to one of them, or in parts
        g = row(sales, ids, target, sum(missing[i] for i in ids))
        shared.append(g)
        clients.append({"id": f"g{min(ids)}", "name": " ".join(groups[k][0].target_group.split()), "shared": True, **g, "brands": ids})
    for cid in dict.fromkeys(r["client_id"] for r in rows if not r["shared"]):
        mine = [r for r in rows if r["client_id"] == cid and not r["shared"]]
        g = {k: v for k, v in mine[0].items() if k not in ("id", "name", "client", "client_id", "shared", "outlets")} if len(mine) == 1 else group(mine, len(days), elapsed)
        clients.append({"id": cid, "name": mine[0]["client"], "shared": False, **g, "status": status(g, over), "brands": [r["id"] for r in mine]})
    clients.sort(key=lambda c: (c["target"] is None, c["pace"] is None, c["pace"] or 0, c["name"].lower()))  # the furthest behind first, those without a target last
    with_target = [r for r in [*rows, *shared] if r["target"]]
    covered = sum(bool(r["target"]) for r in rows) + sum(len(c["brands"]) for c in clients if c["shared"] and c["target"])
    return {"month": month.isoformat()[:7], "last_month": prev.isoformat()[:7], "last_days": before_days, "last_over": prev_end < today, "days": len(days), "elapsed": elapsed,
            "till": end.isoformat() if elapsed else None, "rows": rows, "clients": clients, "covered": covered, "total": group(with_target, len(days), elapsed) if with_target else None}


# ---------- the sheet ----------

def _heading(row) -> dict:
    """{"brand": 0, "target": 6, ...} when the row is the heading, else {}. "said": the month a heading like "December Target" names."""
    found = {}
    for i, cell in enumerate(row):
        words = re.sub(r"[^a-z]+", " ", str(cell or "").lower()).split()
        name = "".join(words)
        k = "brand" if name in ("brand", "brandname") else "client" if name in ("client", "clientname") else "month" if name == "month" else "target" if "target" in words else None
        if k and k not in found:
            found[k] = i
            if k == "target":
                found["said"] = next((MONTHS[w] for w in words if w in MONTHS), None)
    return found if "brand" in found and "target" in found else {}


def read_sheet(file, default_month: date) -> dict:
    """{"found": {(brand id, month): amount}, "unknown": names to match by hand, "problems": what can't be used and why, "blank": rows without a target}."""
    try:
        book = load_workbook(file, read_only=True, data_only=True)
        sheets = [[list(r) for _, r in zip(range(5000), ws.iter_rows(values_only=True))] for ws in book.worksheets[:10]]
    except Exception:  # openpyxl raises many kinds for a file that isn't a workbook
        raise ValidationError({"detail": "This file can't be opened. Please upload the Excel sheet (.xlsx)."})
    rows, start, cols = next(((rows, i, c) for rows in sheets for i, c in ((i, _heading(r)) for i, r in enumerate(rows[:15])) if c), (None, None, {}))
    if rows is None:
        raise ValidationError({"detail": "The sheet needs a heading row with Brand and Target."})
    if cols["said"] and "month" not in cols and cols["said"] != default_month.month:
        raise ValidationError({"detail": f"The sheet's heading says {rows[start][cols['target']]}, but {default_month:%B %Y} is picked on the page. Pick the right month first."})
    brands = _brands()
    by_key, by_client = defaultdict(set), {}
    for b in brands:
        by_key[key(b.name)].add(b.id)
        by_client[(key(b.client.name), key(b.name))] = b.id
    known = {b.id for b in brands}
    told = {n: b for n, b in BrandSheetName.objects.values_list("name", "brand_id") if b in known}
    found, unknown, problems, blank, twice = {}, [], [], 0, set()
    for n, row in enumerate(rows[start + 1:], start + 2):
        cell = lambda k: row[cols[k]] if k in cols and cols[k] < len(row) else None
        name, target = str(cell("brand") or "").strip(), cell("target")
        if not key(name) or key(name) in ("total", "grandtotal", "allbrands"):
            continue
        if target is None or not str(target).strip():
            blank += 1
            continue
        month = _month(cell("month")) if cell("month") not in (None, "") else default_month
        amount = _amount(target)
        why = (f"month “{cell('month')}” is not clear, write it like Jan 2027" if not month else f"month {month:%b %Y} is too far away" if abs((month - timezone.localdate()).days) > 400
               else f"target “{target}” is not a number" if amount is None else "")
        if why:
            problems.append(f"Row {n}, {name}: {why}")
            continue
        same = by_key.get(key(name), set())
        brand_id = by_client.get((key(cell("client")), key(name))) or told.get(key(name)) or (next(iter(same)) if len(same) == 1 else None)
        if not brand_id:
            close = difflib.get_close_matches(key(name), list(by_key), 1, 0.75) or [k for k in by_key if len(key(name)) > 3 and (k.startswith(key(name)) or key(name).startswith(k) and len(k) > 3)]
            guess = by_key[close[0]] if len(close) == 1 else set()
            unknown.append({"name": name, "amount": float(amount), "month": month.isoformat()[:7], "guess": next(iter(guess)) if len(guess) == 1 else None})
            continue
        k = (brand_id, month)
        if k in twice or found.get(k, amount) != amount:
            problems.append(f"Row {n}: {name} is in the sheet twice for {month:%b %Y} with different targets")
            found.pop(k, None)
            twice.add(k)
            continue
        found[k] = amount
    return {"found": found, "unknown": unknown, "problems": problems, "blank": blank}


def store(found: dict) -> dict:
    """Save {(brand id, month): amount}; 0 removes a target."""
    removed = 0
    for (brand_id, m), amount in found.items():
        if not amount:
            removed += BrandTarget.objects.filter(brand_id=brand_id, month=m).delete()[0]
    keep = [BrandTarget(brand_id=b, month=m, amount=v, updated_at=timezone.now()) for (b, m), v in found.items() if v]
    BrandTarget.objects.bulk_create(keep, update_conflicts=True, unique_fields=["brand", "month"], update_fields=["amount", "updated_at"])
    return {"saved": len(keep), "removed": removed, "months": sorted({t.month.isoformat()[:7] for t in keep})}


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def brand_targets(request):
    """GET: the month, a row per brand. POST a sheet as "file": saves the brands it knows, gives back the names to match."""
    month = _read_month(request)
    if request.method == "GET":
        return Response(build(month, only=read_filter(request)))
    file = request.FILES.get("file")
    if not file:
        raise ValidationError({"detail": "Pick the filled Excel sheet first."})
    if file.size > 5 * 1024 * 1024:
        raise ValidationError({"detail": "This file is larger than 5 MB. Please upload only the target sheet."})
    from .target_format import take

    if (done := take(file)) is not None:
        return Response(done)
    got = read_sheet(file, month)
    return Response({**store(got["found"]), "unknown": got["unknown"], "problems": got["problems"], "blank": got["blank"],
                     "brands": [{"id": b.id, "name": b.name, "client": b.client.name} for b in _brands()] if got["unknown"] else []})


@api_view(["POST"])
@permission_classes([IsStaff])
def match_names(request):
    """The names staff matched by hand: {"rows": [{"name", "brand_id", "amount", "month"}]}. Saves their targets and remembers the names."""
    rows = request.data.get("rows") if isinstance(request.data, dict) else None
    if not isinstance(rows, list) or not rows or len(rows) > 2000:
        raise ValidationError({"detail": "Pick at least one brand."})
    known, found, names = {b.id: b.name for b in _brands()}, {}, {}
    for r in rows:
        r = r if isinstance(r, dict) else {}
        name, amount, month = str(r.get("name") or "").strip()[:200], _amount(r.get("amount")), _month(r.get("month"))
        if r.get("brand_id") not in known or not key(name) or amount is None or month is None:
            raise ValidationError({"detail": f"“{name}” could not be saved. Please upload the sheet again."})
        k = (r["brand_id"], month)
        if k in found:
            raise ValidationError({"detail": f"{known[r['brand_id']]} is picked for two names. Each brand takes one target a month."})
        found[k], names[key(name)] = amount, r["brand_id"]
    had = {(t.brand_id, t.month): t for t in BrandTarget.objects.filter(brand_id__in=[b for b, _ in found])}
    clash = [known[b] for (b, m), v in found.items() if (b, m) in had and had[(b, m)].amount != v]
    if clash:
        raise ValidationError({"detail": f"{', '.join(clash)} already has another target for that month. Clear it first (upload 0) or pick another brand."})
    with transaction.atomic():
        out = store(found)
        BrandSheetName.objects.bulk_create([BrandSheetName(name=n, brand_id=b) for n, b in names.items()], update_conflicts=True, unique_fields=["name"], update_fields=["brand"])
    return Response(out)


RUPEES = '[>=10000000]"₹"##\\,##\\,##\\,##0;[>=100000]"₹"##\\,##\\,##0;"₹"#,##0'   # 1,00,000 as India writes it
SIGNED = "+0.0%;-0.0%;0.0%"
STATUS = {"reached": ("Reached", "CDEFD9", "146C3A"), "on": ("On track", "E3F6EA", "17803F"), "near": ("Slightly behind", "FFF3C4", "8A5A00"), "behind": ("Behind", "FBDDDD", "B42318"),
          "near_miss": ("Just missed", "FFF3C4", "8A5A00"), "missed": ("Missed", "FBDDDD", "B42318")}


@api_view(["GET"])
@permission_classes([IsStaff])
def brand_targets_xlsx(request):
    """The page as Excel, which is also the sheet to fill in: a brand without a target has an empty cell, and the file can be uploaded again.
    Only a brand's own row has its name under Brand; the rows that add up have it empty, which is how the upload skips them."""
    month = _read_month(request)
    d = build(month, only=read_filter(request))
    resp = HttpResponse(_book(month, d), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="brand-targets_{month:%Y-%m}.xlsx"'
    return resp


def _book(month: date, d: dict) -> bytes:
    prev, over = _month(d["last_month"]), d["elapsed"] == d["days"]
    m, p = f"{month:%B}", f"{prev:%B}"
    till = date.fromisoformat(d["till"]) if d["till"] else None
    navy, white, thin = PatternFill("solid", fgColor="0B1229"), Font(bold=True, color="FFFFFF"), Side(style="thin", color="E2E8F0")
    pc = lambda v: None if v is None else v / 100
    # (heading, width, number format, value of a row), by group
    groups = [
        (f"{m} target", "1D4E89", [("Net sales target", 17, RUPEES, lambda r: r["target"]), ("Needed per day", 15, RUPEES, lambda r: r["need"])]),
        (f"{m} so far" if till and not over else f"{m} sales", "17803F", [
            (f"{m} sales so far", 17, RUPEES, lambda r: r["now"]["total"]), ("Reached", 16, "0.0%", lambda r: pc(r["reached"])), ("Status", 16, "@", lambda r: STATUS[r["status"]][0] if r.get("status") else None),
            ("Average per day", 15, RUPEES, lambda r: r["avg"]), ("Ahead or behind", 13, SIGNED, lambda r: pc(r["pace"])), ("Needed per day now", 15, RUPEES, lambda r: r["need_now"]),
            (f"Zomato {m} sales", 16, RUPEES, lambda r: r["now"]["zomato"]), (f"Swiggy {m} sales", 16, RUPEES, lambda r: r["now"]["swiggy"])]),
        (f"{p}, for reference", "64748B", [(f"{p} sales total", 16, RUPEES, lambda r: r["last"]["total"]), (f"Planned growth over {p}", 16, SIGNED, lambda r: pc(r["growth"])),
                                           (f"Zomato {p} sales", 16, RUPEES, lambda r: r["last"]["zomato"]), (f"Swiggy {p} sales", 16, RUPEES, lambda r: r["last"]["swiggy"])])]
    cols = [c for _, _, cs in groups for c in cs]
    wb = Workbook()
    ws = wb.active
    ws.title = "Brand targets"
    ws.sheet_view.showGridLines = False
    n = 3 + len(cols)

    def text(cell, value):
        cell.value = value
        if cell.data_type == "f":  # a name that starts with "=" is words, never a formula
            cell.data_type = "s"

    for r in (1, 2):
        for c in range(1, n + 1):
            ws.cell(r, c).fill = navy
    ws["A1"], ws["A2"] = f"SocialSpork  |  Delivery targets, {month:%B %Y}", (f"Net sales on Zomato and Swiggy together, till {till.day} {till:%b %Y}" if till else "The month has not started")
    ws["A1"].font, ws["A2"].font = Font(bold=True, size=16, color="FFFFFF"), Font(color="CBD5E1")
    ws.row_dimensions[1].height = 28
    t = d["total"]
    if t:
        cards = [("Total target", t["target"], RUPEES), ("Sold so far", t["now"]["total"], RUPEES), ("Reached", pc(t["reached"]), "0.0%"), ("Ahead or behind", pc(t["pace"]), SIGNED), ("Needed per day now", t["need_now"], RUPEES)]
        for col, (label, value, nf) in zip((1, 2, 4, 6, 8), [c for c in cards if c[1] is not None]):
            a, b = ws.cell(4, col, label), ws.cell(5, col, value)
            a.font, b.font, b.number_format, b.alignment = Font(size=10, color="64748B"), Font(bold=True, size=15), nf, Alignment(horizontal="left")
        ws.row_dimensions[5].height = 24
    top, head = 7, 8
    col = 4
    for c in range(1, 4):
        ws.cell(top, c).fill = navy
    for title, colour, cs in groups:
        ws.merge_cells(start_row=top, start_column=col, end_row=top, end_column=col + len(cs) - 1)
        c = ws.cell(top, col, title)
        c.font, c.fill, c.alignment = white, PatternFill("solid", fgColor=colour), Alignment(horizontal="center")
        for i in range(col, col + len(cs)):
            h = ws.cell(head, i, cs[i - col][0])
            h.font, h.fill = white, PatternFill("solid", fgColor=colour)
        col += len(cs)
    for i, (label, w) in enumerate((("Client", 30), ("Brand", 30), ("Month", 11)), 1):
        c = ws.cell(head, i, label)
        c.font, c.fill = white, navy
        ws.column_dimensions[get_column_letter(i)].width = w
    for i, c in enumerate(cols, 4):
        ws.column_dimensions[get_column_letter(i)].width = c[1]
    for c in ws[head]:
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="left" if c.column <= 3 else "center")
    ws.row_dimensions[head].height = 34
    at = {c[0]: i for i, c in enumerate(cols, 4)}

    def put(client, brand, r, look=""):
        row = ws.max_row + 1
        for i, v in enumerate((client, brand, f"{month:%b %Y}" if brand else None), 1):
            text(ws.cell(row, i), v)
            ws.cell(row, i).number_format = "@"  # stays text, so Excel doesn't turn "Jan 2027" into a date
        for i, (_, _, nf, get) in enumerate(cols, 4):
            c = ws.cell(row, i, get(r))
            c.number_format = nf
        shade = {"total": "DCE8F7", "client": "F1F5F9"}.get(look)
        for c in ws[row]:
            c.border = Border(bottom=thin)
            c.font = Font(bold=bool(look) or c.column == at["Net sales target"])
            if shade:
                c.fill = PatternFill("solid", fgColor=shade)
        if brand and not r["target"] and not r["shared"]:
            ws.cell(row, at["Net sales target"]).fill = PatternFill("solid", fgColor="FFFBE6")  # to fill in
        if r.get("status"):
            _, back, ink = STATUS[r["status"]]
            for k in ("Status", "Ahead or behind"):
                c = ws.cell(row, at[k])
                c.fill, c.font = PatternFill("solid", fgColor=back), Font(bold=True, color=ink)
            ws.cell(row, at["Status"]).alignment = Alignment(horizontal="center")

    if t:
        put(f"All brands with a target ({d['covered']})", None, {**t, "status": status(t, over)}, "total")
    by_id, split = {r["id"]: r for r in d["rows"]}, False
    for c in d["clients"]:
        if not c["target"] and not split:
            split = True
            if t:
                row = ws.max_row + 1
                ws.cell(row, 1, "No target yet").font = Font(bold=True, color="8A5A00")
                ws.row_dimensions[row].height = 26
                ws.cell(row, 1).alignment = Alignment(vertical="bottom")
        brands = [by_id[i] for i in c["brands"]]
        if c["shared"]:
            put(f"{c['name']}: {len(brands)} brands, one shared target", None, c, "client")
        elif len(brands) > 1:
            having = sum(bool(b["target"]) for b in brands)
            put(f"{c['name']}: {having} of {len(brands)} brands with a target" if 0 < having < len(brands) else f"{c['name']}: {len(brands)} brands together", None, c, "client")
        for b in brands:
            put(b["client"], b["name"], b)
    if ws.max_row > head:
        k = get_column_letter(at["Reached"])
        ws.conditional_formatting.add(f"{k}{head + 1}:{k}{ws.max_row}", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color="9BD5B0"))
    ws.freeze_panes = ws.cell(head + 1, 3)

    out = wb.create_sheet("Outlets")
    out.sheet_view.showGridLines = False
    out.append(["Client", "Brand", "Outlet", "City", f"{m} sales so far", "Average per day", f"Zomato {m} sales", f"Swiggy {m} sales", f"{p} sales total", f"Zomato {p} sales", f"Swiggy {p} sales", f"{m} outlet target", "Reached"])
    for c in out[1]:
        c.font, c.fill, c.alignment = white, navy, Alignment(wrap_text=True, vertical="center")
        out.column_dimensions[c.column_letter].width = 28 if c.column <= 3 else 16
    for c in d["clients"]:
        for b in (by_id[i] for i in c["brands"]):
            for o in b["outlets"]:
                row = out.max_row + 1
                for i, v in enumerate((b["client"], b["name"], o["name"], o["city"]), 1):
                    text(out.cell(row, i), v)
                for i, v in enumerate((o["now"]["total"], o["avg"], o["now"]["zomato"], o["now"]["swiggy"], o["last"]["total"], o["last"]["zomato"], o["last"]["swiggy"], o["target"]), 5):
                    out.cell(row, i, v).number_format = RUPEES
                out.cell(row, 13, pc(o["reached"])).number_format = "0.0%"
    out.freeze_panes = "D2"
    out.auto_filter.ref = out.dimensions
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
