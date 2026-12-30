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
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.outlets.models import Brand, BrandOutlet
from apps.outlets.staff_api import IsStaff

from .models import BrandSheetName, BrandTarget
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


def build(month: date, today: date | None = None, only: set[int] | None = None) -> dict:
    today = today or timezone.localdate()
    days = month_days(month)
    prev = (month - timedelta(days=1)).replace(day=1)
    elapsed = sum(d < today for d in days)
    sales: dict = defaultdict(lambda: defaultdict(float))   # (brand, app) -> day -> net sales
    outlets: dict = defaultdict(set)                        # (brand, outlet, app) -> days with figures this month
    brand_of = dict(BrandOutlet.objects.filter(brand__client__is_demo=False).values_list("id", "brand_id"))
    end = min(days[-1], today - timedelta(days=1))
    with connection.cursor() as cur:
        cur.execute(_SQL, {"start": prev, "end": end, "platform": None})
        for _, outlet_id, app, day, net, *_ in cur.fetchall():
            if net is None or outlet_id not in brand_of:
                continue
            sales[(brand_of[outlet_id], app)][day] += float(net)
            if day >= month:
                outlets[(brand_of[outlet_id], outlet_id, app)].add(day)
    missing: dict = defaultdict(int)
    for (brand_id, _, _), had in outlets.items():
        missing[brand_id] += (end - min(had)).days + 1 - len(had)
    saved = {t.brand_id: float(t.amount) for t in BrandTarget.objects.filter(month=month)}
    prev_end, none = month - timedelta(days=1), {"sold": None, "days": 0, "avg": None}
    rows = []
    for b in _brands(only):
        now = {p: _app(sales.get((b.id, p), {}), month, end) if elapsed else none for p in APPS}
        before = {p: _app(sales.get((b.id, p), {}), prev, min(prev_end, end)) if prev <= end else none for p in APPS}
        rows.append({"id": b.id, "name": b.name, "client": b.client.name, "missing": missing[b.id],
                     **figures(saved.get(b.id), now, before, len(days), elapsed, (month - prev).days, prev_end < today)})
    with_target = [r for r in rows if r["target"]]
    grown = [r for r in with_target if r["growth"] is not None]
    paced = [r for r in with_target if r["avg"] is not None]
    add = lambda get: _sum(get(r) for r in with_target)
    total = None if not with_target else {
        "target": add(lambda r: r["target"]), "need": add(lambda r: r["need"]),
        "last": {p: add(lambda r, p=p: r["last"][p]) for p in (*APPS, "total")}, "now": {p: add(lambda r, p=p: r["now"][p]) for p in (*APPS, "total")},
        "growth": _pct(sum(r["target"] for r in grown), sum(r["last"]["total"] for r in grown)) if grown else None,
        "avg": add(lambda r: r["avg"]), "pace": _pct(sum(r["avg"] for r in paced), sum(r["target"] for r in paced) / len(days)) if paced else None,
        "reached": round(100 * sum(r["now"]["total"] or 0 for r in with_target) / sum(r["target"] for r in with_target), 1) if elapsed else None,
        "need_now": add(lambda r: r["need_now"]), "missing": sum(r["missing"] for r in with_target)}
    return {"month": month.isoformat()[:7], "last_month": prev.isoformat()[:7], "last_days": (month - prev).days, "last_over": prev_end < today, "days": len(days), "elapsed": elapsed,
            "till": end.isoformat() if elapsed else None, "rows": rows, "total": total}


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


@api_view(["GET"])
@permission_classes([IsStaff])
def brand_targets_xlsx(request):
    """The page as Excel, which is also the sheet to fill in: a brand without a target has an empty cell, and the file can be uploaded again."""
    month = _read_month(request)
    d = build(month, only=read_filter(request))
    prev = _month(d["last_month"])
    m, p = f"{month:%B}", f"{prev:%B}"
    head = ["Client", "Brand", "Month", "Net sales target", "Needed per day", f"Zomato {m} sales", f"Swiggy {m} sales", f"{m} sales so far", "Reached", "Average per day", "Ahead or behind",
            "Needed per day now", f"Zomato {p} sales", f"Swiggy {p} sales", f"{p} sales total", f"Planned growth over {p}"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Brand targets"
    ws.append(head)
    pc = lambda v: None if v is None else v / 100
    line = lambda r: [r["target"], r["need"], r["now"]["zomato"], r["now"]["swiggy"], r["now"]["total"], pc(r["reached"]), r["avg"], pc(r["pace"]), r["need_now"],
                      r["last"]["zomato"], r["last"]["swiggy"], r["last"]["total"], pc(r["growth"])]
    for r in d["rows"]:
        ws.append([r["client"], r["name"], f"{month:%b %Y}", *line(r)])
    if d["total"]:
        ws.append([None, "Total", None, *line(d["total"])])
    good, bad = PatternFill("solid", fgColor="D9F2E3"), PatternFill("solid", fgColor="FBE0E0")
    for row in ws.iter_rows():
        last = d["total"] and row[0].row == ws.max_row
        for c in row:
            c.font = Font(bold=c.row == 1 or bool(last))
            if c.data_type == "f":  # a name that starts with "=" is words, never a formula
                c.data_type = "s"
            if c.row > 1:
                c.number_format = "@" if c.column <= 3 else "+0.0%;-0.0%;0.0%" if c.column in (11, 16) else "0.0%" if c.column == 9 else "#,##0"
                if c.column == 11 and c.value is not None:
                    c.fill = good if c.value >= 0 else bad
    for i, w in enumerate((26, 28, 11, 17) + (17,) * 12, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "C2"
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="brand-targets_{month:%Y-%m}.xlsx"'
    return resp
