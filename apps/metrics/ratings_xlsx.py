"""Zomato and Swiggy ratings side by side, one row per outlet of a brand, as Excel.

Ratings are a running figure the platforms keep (the collector saves today's value each day), so each outlet shows its
latest value in the period, and the change is that value minus the first one in the period. Combined and total ratings
are weighted by the number of ratings, as everywhere else on the dashboard.

GET /api/brands/<id>/ratings/xlsx?start=&end=&outlet_id=
"""

from datetime import date, timedelta
from decimal import Decimal

from rest_framework.decorators import api_view

from apps.outlets.access import get_brand, in_scope, outlet_ids

from .api import _range
from .models import MetricDaily

PLATFORMS = ("zomato", "swiggy")
CODES = ("listing_rating", "rating_count", "total_reviews", "weekly_rating", "weekly_rating_count")


def _weighted(pairs) -> float | None:
    """[(rating, number of ratings)] -> the rating over all of them; a rating without a count counts once."""
    pairs = [(r, c or 1) for r, c in pairs if r is not None]
    total = sum(c for _, c in pairs)
    return round(sum(r * c for r, c in pairs) / total, 2) if total else None


def ratings_table(user, brand, start: date, end: date, only=None) -> dict:
    """{"rows": [...], "total": {...}}: each row is one outlet with zomato_* and swiggy_* figures (None where the platform has none)."""
    outlets = in_scope(brand.outlets.filter(is_active=True).select_related("brand"), user, "id")
    if only:
        outlets = outlets.filter(id__in=only)
    outlets = sorted(outlets, key=lambda o: ((o.city or "").lower(), o.display_name.lower()))
    first, last, as_of, daily = {}, {}, {}, {}
    rows = (MetricDaily.objects.filter(outlet__in=[o.id for o in outlets], platform_id__in=PLATFORMS, kpi__code__in=CODES,
                                       metric_date__range=(start, end))
            .order_by("metric_date").values_list("outlet_id", "platform_id", "kpi__code", "metric_date", "value"))
    for oid, platform, code, day, value in rows:
        key = (oid, platform, code)
        v = float(value) if isinstance(value, Decimal) else value
        first.setdefault(key, v)
        last[key] = v
        as_of[oid] = max(as_of.get(oid, day), day)
        if code == "listing_rating":
            daily.setdefault((oid, platform), {})[day] = v

    out = []
    for o in outlets:
        row = {"outlet_id": o.id, "outlet": o.display_name, "city": o.city, "zomato_id": o.zomato_id or "", "swiggy_id": o.swiggy_id or "",
               "as_of": as_of.get(o.id)}
        for p in PLATFORMS:
            rating, start_rating = last.get((o.id, p, "listing_rating")), first.get((o.id, p, "listing_rating"))
            row[f"{p}_rating"] = rating
            row[f"{p}_count"] = last.get((o.id, p, "rating_count"))
            row[f"{p}_change"] = round(rating - start_rating, 2) if rating is not None and start_rating is not None else None
        row["zomato_reviews"] = last.get((o.id, "zomato", "total_reviews"))
        row["swiggy_week_rating"] = last.get((o.id, "swiggy", "weekly_rating"))
        row["swiggy_week_count"] = last.get((o.id, "swiggy", "weekly_rating_count"))
        row["combined_rating"] = _weighted([(row["zomato_rating"], row["zomato_count"]), (row["swiggy_rating"], row["swiggy_count"])])
        for p in PLATFORMS:
            row[f"{p}_by_day"] = daily.get((o.id, p), {})
        out.append(row)

    def col(k):
        return [r[k] for r in out if r[k] is not None]

    total = {"outlet": "All outlets", "city": "", "zomato_id": "", "swiggy_id": "", "as_of": max(as_of.values()) if as_of else None,
             "zomato_change": None, "swiggy_change": None}
    for p in PLATFORMS:
        total[f"{p}_rating"] = _weighted([(r[f"{p}_rating"], r[f"{p}_count"]) for r in out])
        total[f"{p}_count"] = sum(col(f"{p}_count")) if col(f"{p}_count") else None
    total["zomato_reviews"] = sum(col("zomato_reviews")) if col("zomato_reviews") else None
    total["swiggy_week_rating"] = _weighted([(r["swiggy_week_rating"], r["swiggy_week_count"]) for r in out])
    total["swiggy_week_count"] = sum(col("swiggy_week_count")) if col("swiggy_week_count") else None
    total["combined_rating"] = _weighted([(r["combined_rating"], (r["zomato_count"] or 0) + (r["swiggy_count"] or 0)) for r in out])
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return {"rows": out, "total": total, "days": days}


# (heading, key, number format, width)
COLUMNS = [
    ("Outlet", "outlet", None, 38), ("City", "city", None, 14), ("Zomato res ID", "zomato_id", None, 14), ("Swiggy ID", "swiggy_id", None, 12),
    ("Zomato rating", "zomato_rating", "0.00", 10), ("Zomato no. of ratings", "zomato_count", "#,##0", 12),
    ("Zomato written reviews", "zomato_reviews", "#,##0", 12), ("Zomato change in period", "zomato_change", "0.00", 12),
    ("Swiggy rating", "swiggy_rating", "0.00", 10), ("Swiggy no. of ratings", "swiggy_count", "#,##0", 12),
    ("Swiggy rating this week", "swiggy_week_rating", "0.00", 12), ("Swiggy ratings this week", "swiggy_week_count", "#,##0", 12),
    ("Swiggy change in period", "swiggy_change", "0.00", 12),
    ("Combined rating", "combined_rating", "0.00", 11), ("Latest data", "as_of", "dd mmm yyyy", 13),
]


@api_view(["GET"])
def brand_ratings_xlsx(request, brand_id):
    import io

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    from rest_framework.exceptions import PermissionDenied

    from .report import open_sections

    brand = get_brand(request.user, brand_id)
    if "reputation" not in open_sections(request.user, brand.client):  # the same rule as the report's Ratings section
        raise PermissionDenied("Your plan doesn't include ratings.")
    start, end = _range(request)
    d = ratings_table(request.user, brand, start, end, outlet_ids(request.query_params.get("outlet_id")))

    wb = Workbook()
    ws = wb.active
    ws.title = "Ratings"
    ws.append([f"{brand.name}: Zomato and Swiggy ratings, {start:%d %b %Y} to {end:%d %b %Y}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Each outlet's latest rating in the period; change = latest minus the first in the period. Combined and totals are weighted by number of ratings."])
    ws["A2"].font = Font(italic=True, color="666666")
    ws.append([])
    ws.append([c[0] for c in COLUMNS])
    zomato, swiggy = PatternFill("solid", fgColor="FDE2E4"), PatternFill("solid", fgColor="FFE8D6")
    for i, cell in enumerate(ws[4]):
        key = COLUMNS[i][1]
        cell.font = Font(bold=True)
        cell.fill = zomato if key.startswith("zomato_") and key != "zomato_id" else swiggy if key.startswith("swiggy_") and key != "swiggy_id" else PatternFill("solid", fgColor="DDEBF7")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[4].height = 34
    for r in [*d["rows"], d["total"]]:
        ws.append([r[k] for _, k, _, _ in COLUMNS])
        for i, cell in enumerate(ws[ws.max_row]):
            if COLUMNS[i][2]:
                cell.number_format = COLUMNS[i][2]
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)
    for i, (_, _, _, width) in enumerate(COLUMNS, start=1):
        ws.column_dimensions[ws.cell(row=4, column=i).column_letter].width = width
    ws.freeze_panes = "B5"
    ws.auto_filter.ref = f"A4:{ws.cell(row=4, column=len(COLUMNS)).column_letter}{ws.max_row - 1}"

    # one sheet per platform: outlets down the side, every day of the period across, that day's rating in each cell
    for p, name, color in (("zomato", "Zomato by day", "FDE2E4"), ("swiggy", "Swiggy by day", "FFE8D6")):
        sd = wb.create_sheet(name)
        sd.append([f"{brand.name}: {p.title()} rating on each day, {start:%d %b %Y} to {end:%d %b %Y}"])
        sd["A1"].font = Font(bold=True, size=13)
        sd.append(["The rating the platform showed that day. Blank: nothing was collected for that outlet that day."])
        sd["A2"].font = Font(italic=True, color="666666")
        sd.append([])
        sd.append(["Outlet", f"{p.title()} ID", *d["days"]])
        for cell in sd[4]:
            cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor=color)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.number_format = "dd mmm"
        for r in d["rows"]:
            sd.append([r["outlet"], r[f"{p}_id"], *[r[f"{p}_by_day"].get(day) for day in d["days"]]])
            for cell in sd[sd.max_row][2:]:
                cell.number_format = "0.00"
        sd.column_dimensions["A"].width, sd.column_dimensions["B"].width = 38, 12
        for i in range(3, len(d["days"]) + 3):
            sd.column_dimensions[sd.cell(row=4, column=i).column_letter].width = 8
        sd.freeze_panes = "C5"

    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="ratings_{start}_to_{end}.xlsx"'
    return resp
