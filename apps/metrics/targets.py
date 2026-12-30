"""Client portfolio, "Targets": a net sales target per res ID and month, spread over the days, against what was sold.

Staff download a sheet with every outlet's res IDs, fill in the month's target and upload it. The month is then divided by weekday, because a
Monday sells far less than a Saturday: each outlet's own weekday pattern in the 8 weeks before the month, blended half and half with the
pattern of all outlets together (tried on past months, the blend came closer to the real days than equal days or an outlet's own pattern
alone, which is noisy). An outlet with little history gets the shared pattern. The days always add up to the month's target.

Net sales is the portfolio's own figure (portfolio.py). A day whose sales are not in is never read as a zero: it is left out of "achieved" and,
for what is still needed and the likely month end, taken as on target. Today is never counted, its sales are not complete."""

import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.db import connection, transaction
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff

from .models import SalesTarget
from .portfolio import _SQL, month_days, read_filter

APPS = ("zomato", "swiggy")
HISTORY_DAYS = 56
MAX_LATE = 3  # days an app's figures may lag: until then a day without them is "not in yet"
MIN_DAYS_TO_GUESS = 5  # a likely month end from fewer days would be a guess


# ---------- dividing a month ----------

def _shape(histories: list[dict]) -> list[float] | None:
    """How each weekday (Monday first) compares with the average day, 1.0 = average; None without enough history.
    Each outlet is measured against its own average first, so a big outlet doesn't decide for the small ones."""
    by_day = [[] for _ in range(7)]
    for h in histories:
        avg = sum(h.values()) / len(h) if h else 0
        if avg > 0 and len(h) >= 14:
            for d, v in h.items():
                by_day[d.weekday()].append(max(v, 0) / avg)
    if min(map(len, by_day)) < 2:
        return None
    means = [sum(x) / len(x) for x in by_day]
    middle = sum(means) / 7
    return [m / middle for m in means]


def spread(amount: float, days: list[date], own: list | None, shared: list | None) -> list[float]:
    """The month's target per day, adding up to it exactly."""
    shared = shared or [1.0] * 7
    weights = [(a + b) / 2 for a, b in zip(own, shared)] if own else shared
    total = sum(weights[d.weekday()] for d in days)
    if total <= 0:
        weights, total = [1.0] * 7, len(days)
    out = [round(amount * weights[d.weekday()] / total, 2) for d in days]
    out[-1] = round(out[-1] + amount - sum(out), 2)
    return out


# ---------- how it is going ----------

def progress(target: list, counted: list, actual: list, elapsed: int) -> dict:
    """target: per day of the month. For the days that are over (the first `elapsed`): counted is the target of the outlets whose sales are in,
    actual their sales (None: nobody's are in). "days": the day's target, sales, what it needs now, and the target of the outlets that are in."""
    month, due, base = sum(target), sum(target[:elapsed]), sum(counted[:elapsed])
    with_sales = [v for v in actual[:elapsed] if v is not None]
    sold, left = sum(with_sales), len(target) - elapsed
    need, rest = max(0.0, month - sold - (due - base)), sum(target[elapsed:])
    again = need / rest if rest else 0
    y = elapsed - 1
    pct = lambda a, b: round(100 * a / b, 1) if a is not None and b else None
    return {
        "target": round(month, 2), "due": round(base, 2), "sold": round(sold, 2) if with_sales else None, "pct": pct(sold if with_sales else None, base),
        "last_target": round(counted[y] or target[y], 2) if elapsed else None, "last_sold": actual[y] if elapsed else None,
        "last_pct": pct(actual[y], counted[y]) if elapsed else None,
        "need_day": round(need / left, 2) if left and with_sales else None, "plan_day": round(rest / left, 2) if left else None,
        "likely": round(sold + (due - base) + rest * sold / base, 2) if base and (len(with_sales) >= MIN_DAYS_TO_GUESS or not left) else None,
        "days": [[round(t, 2), actual[i] if i < elapsed else None, None if i < elapsed or not with_sales else round(t * again, 2),
                  round(counted[i], 2) if i < elapsed and actual[i] is not None else None] for i, t in enumerate(target)],
    }


def _add(rows: list[dict], n: int) -> dict:
    """Several outlets' days added up."""
    out = {"target": [0.0] * n, "counted": [0.0] * n, "actual": [None] * n, "missing": sum(r["missing"] for r in rows)}
    for r in rows:
        for i in range(n):
            out["target"][i] += r["target"][i]
            out["counted"][i] += r["counted"][i]
            if r["actual"][i] is not None:
                out["actual"][i] = round((out["actual"][i] or 0) + r["actual"][i], 2)
    return out


def both_apps(sales: list[dict], recent: list[dict], over: list[date]) -> tuple[dict, int]:
    """One outlet's days on its apps as one: ({day: net sales}, days on which an app had none). over: the days of the month that are over.
    A day an app is still late with is left out whole, or one app's sales would stand against the target of both; an older gap is just missing.
    An app that sold nothing this month nor in the last weeks before it is not waited for."""
    apps = [s for s, r in zip(sales, recent) if s or r]
    out, missing = {}, 0
    for i, d in enumerate(over):
        have = [s[d] for s in apps if d in s]
        whole = bool(apps) and len(have) == len(apps)
        missing += not whole
        if have and (whole or len(over) - i > MAX_LATE):
            out[d] = sum(have)
    return out, missing


def build(month: date, today: date | None = None, platform: str | None = None, only: set[int] | None = None) -> dict:
    today = today or timezone.localdate()
    days = month_days(month)
    elapsed = sum(d < today for d in days)
    history_end = min(month, today)
    history_from = history_end - timedelta(days=HISTORY_DAYS)
    history, sales = defaultdict(dict), defaultdict(dict)
    with connection.cursor() as cur:  # demo clients are left out by the query, from the shared pattern too
        cur.execute(_SQL, {"start": history_from, "end": min(days[-1], today - timedelta(days=1)), "platform": None})
        for _, outlet_id, app, day, net, *_ in cur.fetchall():
            if net is None:
                continue
            if day < history_end:
                history[(outlet_id, app)][day] = float(net)
            elif day >= month:
                sales[(outlet_id, app)][day] = float(net)
    shared = _shape(list(history.values()))

    wanted = lambda oid, app: (only is None or oid in only) and (not platform or app == platform)
    targets = [t for t in SalesTarget.objects.filter(month=month, outlet__brand__client__is_demo=False).select_related("outlet__brand__client")
               if wanted(t.outlet_id, t.platform_id)]
    clients: dict = {}
    for t in targets:
        ks = [(t.outlet_id, a) for a in ([t.platform_id] if t.platform_id else APPS)]
        past = defaultdict(float)
        for k in ks:
            for d, v in history.get(k, {}).items():
                past[d] += v
        per_day = spread(float(t.amount), days, _shape([past]) if past else None, shared)
        recent = [{d: v for d, v in history.get(k, {}).items() if d >= history_end - timedelta(days=14)} for k in ks]
        got, missing = both_apps([sales.get(k, {}) for k in ks], recent, days[:elapsed])
        actual = [got.get(d) for d in days]
        o, c = t.outlet, t.outlet.brand.client
        entry = clients.setdefault(c.id, {"id": c.id, "name": c.name, "outlets": {}})["outlets"].setdefault(o.id, {"id": o.id, "name": o.display_name, "rows": []})
        entry["rows"].append({"target": per_day, "actual": actual, "counted": [x if a is not None else 0.0 for x, a in zip(per_day, actual)],
                              "missing": missing})
    n, everything, out = len(days), [], []
    done = lambda r: {**progress(r["target"], r["counted"], r["actual"], elapsed), "missing": r["missing"]}
    for c in sorted(clients.values(), key=lambda c: c["name"].lower()):
        rows = [r for o in c["outlets"].values() for r in o["rows"]]
        everything += rows
        out.append({"id": c["id"], "name": c["name"], **done(_add(rows, n)),
                    "outlets": sorted(({"id": o["id"], "name": o["name"], **done(_add(o["rows"], n))} for o in c["outlets"].values()), key=lambda o: o["name"].lower())})
    have = {(t.outlet_id, a) for t in targets for a in ([t.platform_id] if t.platform_id else APPS)}
    return {"month": month.isoformat()[:7], "days": [d.isoformat() for d in days], "elapsed": elapsed, "clients": out,
            "total": done(_add(everything, n)) if everything else None, "no_target": len({k[0] for k in sales if wanted(*k) and k not in have})}


# ---------- the sheet ----------

HEAD = ["Client", "Brand", "Outlet", "City", "App", "Res ID", "Month", "Net sales target"]


def _month(value) -> date | None:
    """The first of the month from '2027-01', '01/2027', 'Jan 2027', 'January-27' or an Excel date on the 1st; None when it isn't clear."""
    if isinstance(value, (datetime, date)):
        return date(value.year, value.month, 1) if value.day == 1 else None  # "Jan 27" typed into Excel becomes 27 January: never guess
    text = re.sub(r"[\s\-/.,']+", " ", str(value or "")).strip()
    for fmt in ("%Y %m", "%m %Y", "%b %Y", "%B %Y", "%b %y", "%B %y"):
        try:
            return datetime.strptime(text, fmt).date().replace(day=1)
        except ValueError:
            pass
    return None


def _amount(value) -> Decimal | None:
    """6,00,000 or ₹600000 -> 600000; None when it is not a plain number."""
    if isinstance(value, bool):
        return None
    try:
        n = Decimal(re.sub(r"(?i)^(₹|rs\.?|inr)\s*|[,\s]", "", str(value).strip()))
    except InvalidOperation:
        return None
    return round(n, 2) if n.is_finite() and 0 <= n < 10 ** 10 else None


def _columns(row) -> dict:
    """{"id": 5, "target": 7, ...} when the row is the heading, else {}."""
    found = {}
    for i, cell in enumerate(row):
        name = re.sub(r"[^a-z]", "", str(cell or "").lower())
        key = ("id" if name in ("resid", "restaurantid", "outletid", "id") else "app" if name in ("app", "platform") else "month" if name == "month"
               else "target" if "target" in name else None)
        if key:
            found.setdefault(key, i)
    return found if "id" in found and "target" in found else {}


def read_sheet(file, default_month: date) -> tuple[dict, list[str], int]:
    """({(outlet id, app, month): amount}, what couldn't be used and why, rows left blank)."""
    try:
        ws = load_workbook(file, read_only=True, data_only=True).worksheets[0]
        rows = [list(r) for _, r in zip(range(20000), ws.iter_rows(values_only=True))]
    except Exception:  # openpyxl raises many kinds for a file that isn't a workbook
        raise ValidationError({"detail": "This file can't be opened. Please upload the Excel sheet (.xlsx)."})
    start, cols = next(((i, c) for i, c in ((i, _columns(r)) for i, r in enumerate(rows[:15])) if c), (None, {}))
    if start is None:
        raise ValidationError({"detail": "The sheet needs a heading row with Res ID and Net sales target."})
    ids = {}
    for oid, z, s in BrandOutlet.objects.filter(brand__client__is_demo=False).values_list("id", "zomato_id", "swiggy_id"):
        ids |= {("zomato", str(z)): oid} if z else {}
        ids |= {("swiggy", str(s)): oid} if s else {}
    found, problems, blank = {}, [], 0
    twice = set()
    for n, row in enumerate(rows[start + 1:], start + 2):
        cell = lambda k: row[cols[k]] if k in cols and cols[k] < len(row) else None
        rid, target = re.sub(r"\.0$", "", str(cell("id") if cell("id") is not None else "").strip().lstrip("'")), cell("target")
        if target is None or not str(target).strip():
            blank += bool(rid)
            continue
        said = str(cell("app") or "").strip().lower()
        apps = [a for a in APPS if (a, rid) in ids and (not said or said == a)]
        month = _month(cell("month")) if cell("month") not in (None, "") else default_month
        amount = _amount(target)
        why = ("no res ID" if not rid else f"res ID {rid} is not linked to an outlet{f' on {said.title()}' if said else ''}" if not apps
               else f"res ID {rid} is on both apps, please fill in App" if len(apps) > 1 else f"month “{cell('month')}” is not clear, write it like Jan 2027" if not month
               else f"month {month:%b %Y} is too far away" if abs((month - timezone.localdate()).days) > 400
               else f"target “{target}” is not a number" if amount is None else "")
        if why:
            problems.append(f"Row {n}: {why}")
            continue
        key = (ids[(apps[0], rid)], apps[0], month)
        if key in twice or found.get(key, amount) != amount:
            problems.append(f"Row {n}: res ID {rid} is in the sheet twice for {month:%b %Y} with different targets")
            found.pop(key, None)
            twice.add(key)
            continue
        found[key] = amount
    return found, problems, blank


def _read_month(request) -> date:
    text = request.query_params.get("month") or ""
    if not text:
        return timezone.localdate().replace(day=1)
    try:
        return datetime.strptime(text, "%Y-%m").date()
    except ValueError:
        raise ValidationError({"detail": "Use ?month=YYYY-MM"})


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def targets(request):
    """GET: the month's targets and how they are going. POST a filled sheet as "file": saves the rows it understands, names the others.
    A blank target leaves the saved one as it is; 0 removes it."""
    month = _read_month(request)
    if request.method == "GET":
        platform = request.query_params.get("platform") or None
        if platform not in (None, *APPS):
            raise ValidationError({"detail": "platform must be zomato or swiggy"})
        return Response(build(month, platform=platform, only=read_filter(request)))
    file = request.FILES.get("file")
    if not file:
        raise ValidationError({"detail": "Pick the filled Excel sheet first."})
    if file.size > 5 * 1024 * 1024:
        raise ValidationError({"detail": "This file is larger than 5 MB. Please upload only the target sheet."})
    from .target_format import take

    if (done := take(file)) is not None:
        return Response(done)
    found, problems, blank = read_sheet(file, month)
    return Response({**store(found), "blank": blank, "problems": problems})


@transaction.atomic
def store(found: dict) -> dict:
    """Save {(outlet id, app or None for both together, month): amount}; 0 removes a target.
    An outlet has one target for both apps or one per app, never the two: what comes in replaces the other kind."""
    removed = 0
    both = {(o, m): v for (o, a, m), v in found.items() if a is None}
    found = {k: v for k, v in found.items() if k[1]}
    keep_both = [SalesTarget(outlet_id=o, platform_id=None, month=m, amount=v, updated_at=timezone.now()) for (o, m), v in both.items() if v]
    for (outlet_id, m), amount in both.items():
        gone = SalesTarget.objects.filter(outlet_id=outlet_id, month=m).delete()[0]
        removed += bool(gone and not amount)
    SalesTarget.objects.bulk_create(keep_both)
    for (outlet_id, app, m), amount in found.items():
        if not amount:
            removed += SalesTarget.objects.filter(outlet_id=outlet_id, platform_id=app, month=m).delete()[0]
    keep = [SalesTarget(outlet_id=o, platform_id=a, month=m, amount=v, updated_at=timezone.now()) for (o, a, m), v in found.items() if v]
    SalesTarget.objects.bulk_create(keep, update_conflicts=True, unique_fields=["outlet", "platform", "month"], update_fields=["amount", "updated_at"])
    for t in keep:
        SalesTarget.objects.filter(outlet_id=t.outlet_id, month=t.month, platform__isnull=True).delete()
    return {"saved": len(keep) + len(keep_both), "removed": removed, "months": sorted({t.month.isoformat()[:7] for t in [*keep, *keep_both]})}


@api_view(["GET"])
@permission_classes([IsStaff])
def targets_sheet(request):
    """The sheet to fill in: a row for every active outlet and app, with the month's targets saved so far."""
    month, only = _read_month(request), read_filter(request)
    saved = {(t.outlet_id, t.platform_id): t.amount for t in SalesTarget.objects.filter(month=month)}
    wb = Workbook()
    ws = wb.active
    ws.title = "Targets"
    ws.append(HEAD)
    outlets = (BrandOutlet.objects.filter(is_active=True, brand__client__is_demo=False).select_related("brand__client")
               .order_by("brand__client__name", "brand__name", "city", "area", "outlet_name"))
    for o in outlets:
        for app, rid in (("zomato", o.zomato_id), ("swiggy", o.swiggy_id)):
            if rid and (only is None or o.id in only):
                ws.append([o.brand.client.name, o.brand.name, o.area or o.outlet_name, o.city, app.title(), str(rid), f"{month:%b %Y}", saved.get((o.id, app))])
    for row in ws.iter_rows():
        for c in row:
            c.font = Font(bold=c.row == 1)
            if c.data_type == "f":  # a name that starts with "=" is words, never a formula
                c.data_type = "s"
            if c.column in (6, 7):
                c.number_format = "@"  # stays text, so Excel doesn't turn "Jan 2027" into a date or shorten a long ID
            if c.column == 8 and c.row > 1:
                c.number_format = "#,##0"
    for i, w in enumerate((26, 24, 30, 16, 10, 14, 12, 18), 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="sales-targets_{month:%Y-%m}.xlsx"'
    return resp
