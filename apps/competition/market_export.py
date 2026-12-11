"""Excel workbook comparing an outlet's menu on a delivery app (Zomato or Swiggy) with competitors', in every aspect we read."""

import re
from functools import lru_cache
from io import BytesIO
from zoneinfo import ZoneInfo

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import dishes
from .api import _outlet
from .models import MarketCompetitor, MarketRestaurant, MarketSpot
from .export_dashboard import add_dashboard, add_notes, print_ready
from .market_api import _area, _insights, _market, load_menu, our_res_id
from .errors import upstream_error

IST = ZoneInfo("Asia/Kolkata")
MATCH_AT = 0.6  # share of the dishes' distinctive words they must have in common to count as the same dish
NOISE = re.compile(r"\(.*?\)|\[.*?\]|regular packaging|serves? \d+|\d+\s*(pcs|pc|pieces|ml|gm|g|kg)\b|[^a-z0-9 ]")
PROTEINS = {"chicken", "mutton", "lamb", "fish", "prawn", "prawns", "egg", "paneer", "tofu", "pork", "beef", "crab", "veg", "mushroom"}
# words too common to tell dishes apart on their own
GENERIC = PROTEINS | {"and", "with", "in", "of", "the", "a", "sauce", "special", "bowl", "combo", "fried", "fry", "spicy", "classic",
                      "boneless", "full", "half", "large", "small", "regular", "box", "meal", "dish", "style", "new",
                      "make", "your", "own", "hamper", "pack", "platter", "bucket", "family", "party",
                      "ice", "cream"}  # every ice-cream shop's items share these; "Ice Cream (1Kg)" must not match "Anjeer Ice Cream"


@lru_cache(maxsize=None)
def _cached_words(name: str) -> frozenset:
    return frozenset(NOISE.sub(" ", name.lower()).split())


def _words(name: str) -> frozenset:
    return _cached_words(name)  # matching compares every dish with every other dish, so each name is cleaned once


def _size(item: dict) -> tuple:
    """Portion plus piece count / bucket, so '3 pcs' wings never line up with a 12-piece bucket."""
    name = item["name"].lower()
    pcs = re.search(r"(\d+)\s*(?:pcs|pc|pieces)\b", name)
    return dishes.classify(item)["portion"], pcs.group(1) if pcs else "", "bucket" in name


def _match(item: dict, menu: list[dict]) -> tuple[dict | None, float]:
    """The competitor dish most like ours: same veg / non-veg, same main protein, and most of their distinctive words
    shared (Kung Pao Chicken matches Kung Pao Chicken, not Bang Bang Chicken). None when nothing is close enough."""
    mine = _words(item["name"])
    key, protein = mine - GENERIC, mine & PROTEINS
    if not key:
        return None, 0.0
    best, score = None, 0.0
    for other in menu:
        if other.get("veg") != item.get("veg"):
            continue
        theirs = _words(other["name"])
        if protein and (theirs & PROTEINS) and not (protein & theirs):
            continue
        tk = theirs - GENERIC
        if not tk:
            continue
        s = len(key & tk) / max(len(key), len(tk))
        if s > score:
            best, score = other, s
    return (best, score) if score >= MATCH_AT else (None, score)


def _restaurants(mk, outlet, res_ids, with_us=True):
    """[(label, MarketRestaurant, is_us)]: ours first when with_us and known, then the asked-for (default: every tracked)
    competitors. A restaurant whose menu was never read is read now."""
    place = _area(outlet, mk)
    ours = our_res_id(outlet, mk, find=with_us)[0]
    wanted = [r for r in res_ids if r and r != ours] or list(
        MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=mk.code).order_by("-restaurant__rating").values_list("restaurant__res_id", flat=True))
    out = []
    for rid, is_us in ([(ours, True)] if ours and with_us else []) + [(r, False) for r in wanted]:
        r = MarketRestaurant.objects.filter(platform=mk.code, res_id=rid).first()
        if (not r or not r.items or (mk.code == "swiggy" and "address" not in (r.info or {}))) and place:
            r = load_menu(mk, rid, place, force=bool(r and r.items))  # a Swiggy menu read before addresses were kept is read again once
        if r and place and hasattr(mk, "profile") and not (r.info or {}).get("address"):
            try:  # the restaurant's info page carries its address and hours: one light call, kept on the restaurant
                p = mk.profile(place, rid)
                r.info = {**(r.info or {}), "cuisines": p["cuisines"], "cost_text": p["cost_text"], "address": p["address"],
                          "open_text": p["open_text"], "timings": p["timings"], "profile_at": timezone.now().isoformat()}
                r.save(update_fields=["info"])
            except mk.Error:
                pass  # no address in the report rather than no report
        if r:
            where = ", ".join(x for x in ((outlet.area, outlet.city) if is_us else ((r.info or {}).get("area"), None)) if x)
            name = f"{r.name} ({where})" if where and where.lower() not in r.name.lower() else r.name
            out.append(("You · " + name if is_us else name, r, is_us))
    return out


@api_view(["GET"])
def export(request, brand_id, outlet_id, platform):
    """?res_ids=a,b (default: every tracked competitor); ?us=0 leaves the outlet itself out. Sheets: summary, dish prices, dish types, offers, best sellers,
    categories, combos, out of stock, menu gaps, full menus."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    mk = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    ids = [x.strip() for x in (request.query_params.get("res_ids") or "").split(",") if x.strip()]
    try:
        rows = _restaurants(mk, outlet, ids, with_us=request.query_params.get("us", "1") != "0")
    except mk.Error as e:
        return upstream_error(e)
    if not rows:
        return Response({"detail": f"Nothing to export yet: compare with at least one {mk.name} restaurant first."}, status=400)
    ins = {r.res_id: _insights(r) for _, r, _ in rows}
    us = next((r for _, r, is_us in rows if is_us), None)

    wb = Workbook()
    sheets = []

    def sheet(title, head, data, widths=None):
        ws = wb.create_sheet(title) if sheets else wb.active
        ws.title = title
        ws.append(head)
        for row in data:
            ws.append(row)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0B1229")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "B2" if title == "Summary" else "A2"
        if title != "Summary" and ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions  # filter and sort on any column
        ws.row_dimensions[1].height = 24
        print_ready(ws, title_rows="1:1", landscape=True)
        for i, col in enumerate(ws.columns, 1):
            width = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), (widths or {}).get(i, 48))
        sheets.append(ws)
        return ws

    # 1. summary: one column per restaurant, one row per measure
    def pct(n, of):
        return round(100 * n / of) if of else None
    measures = [
        (f"{mk.name} restaurant ID", lambda r, i: r.res_id),
        ("Address", lambda r, i: (r.info or {}).get("address", "")),
        ("Map position (lat, lng)", lambda r, i: (r.info or {}).get("lat_lng", "")),
        ("Open today", lambda r, i: (r.info or {}).get("open_text", "")),
        ("Cost for two", lambda r, i: (r.info or {}).get("cost_for_two", "")),
        ("Cuisines", lambda r, i: ", ".join((r.info or {}).get("cuisines") or [])),
        ("Rating", lambda r, i: r.rating), ("Ratings (votes)", lambda r, i: r.votes),
        ("Menu items", lambda r, i: i.get("items")), ("Categories", lambda r, i: i.get("categories")),
        ("Average item price (₹)", lambda r, i: i.get("avg_price")), ("Veg items %", lambda r, i: i.get("veg_pct")),
        ("Items out of stock now", lambda r, i: len(i.get("out_of_stock") or [])),
        ("Out of stock %", lambda r, i: pct(len(i.get("out_of_stock") or []), i.get("items"))),
        ("Items with a photo %", lambda r, i: i.get("photo_pct")), ("Items without a photo", lambda r, i: len(i.get("no_photo") or [])),
        ("Items with a description %", lambda r, i: i.get("desc_pct")), ("Items without a description", lambda r, i: len(i.get("no_desc") or [])),
        ("Offers running", lambda r, i: len(r.offers or [])), ("Best offer", lambda r, i: (r.offers or [{}])[0].get("text", "")),
        ("Combos shown", lambda r, i: len(r.combos or [])),
        ("Top dish", lambda r, i: ((i.get("top_sellers") or [{}])[0]).get("name", "")),
        ("Top dish price (₹)", lambda r, i: ((i.get("top_sellers") or [{}])[0]).get("price")),
        ("Bestseller-tagged items", lambda r, i: len(i.get("bestsellers") or [])),
        ("Menu read at (IST)", lambda r, i: r.menu_refreshed_at.astimezone(IST).strftime("%d %b %Y %H:%M") if r.menu_refreshed_at else ""),
    ]
    sheet("Summary", ["Measure", *[label for label, _, _ in rows]],
          [[name, *[f(r, ins[r.res_id]) for _, r, _ in rows]] for name, f in measures], {1: 30, **{c: 36 for c in range(2, 2 + len(rows))}})

    # side by side: the same dish on every selected menu on one row, prices in neighbouring columns
    groups = []  # {"rep": first item seen, "by": {res_id: item}}
    for _, r, _ in rows:
        for item in r.items:
            free = [g for g in groups if r.res_id not in g["by"]]
            # the same name first; else the closest name of the same size (a 12-piece bucket is not 3 wings)
            size = _size(item)
            same_size = [g for g in free if _size(g["rep"]) == size]
            g = next((g for g in same_size if _words(g["rep"]["name"]) == _words(item["name"])), None)
            if not g:
                m, _score = _match(item, [g["rep"] for g in same_size])
                g = next((g for g in free if g["rep"] is m), None) if m else None
            if g:
                g["by"][r.res_id] = item
            else:
                groups.append({"rep": item, "by": {r.res_id: item}})
    groups.sort(key=lambda g: (-len(g["by"]), dishes.classify(g["rep"])["label"] or "~", g["rep"]["name"]))
    head = ["Dish", "Dish type", "Size", f"On menus (of {len(rows)})"]
    head += [f"{label}: price (₹)" for label, _, _ in rows] + ["Lowest (₹)", "Highest (₹)", "Gap (₹)"]
    head += [f"{label}: dish" for label, _, _ in rows]
    data = []
    for g in groups:
        c = dishes.classify(g["rep"])
        prices = [(g["by"].get(r.res_id) or {}).get("price") for _, r, _ in rows]
        have = [p for p in prices if p]
        data.append([g["rep"]["name"], c["label"], c["portion"], len(g["by"]), *prices,
                     min(have) if have else None, max(have) if have else None, (max(have) - min(have)) if len(have) > 1 else None,
                     *[(g["by"].get(r.res_id) or {}).get("name", "") for _, r, _ in rows]])
    sheet("Side by side", head, data, {1: 40})

    # 2. our dishes against the most alike dish on each competitor's menu
    comps = [(label, r) for label, r, is_us in rows if not is_us]
    if us and comps:
        head = ["Our dish", "Dish type", "Size", "Our price (₹)"]
        for label, _ in comps:
            head += [f"{label}: dish", "price (₹)", "difference (₹)", "how matched"]
        data = []
        for item in sorted(us.items, key=lambda i: (dishes.classify(i)["label"] or "~", i["name"])):
            c = dishes.classify(item)
            row = [item["name"], c["label"], c["portion"], item["price"]]
            for _, r in comps:
                m, basis = dishes.match(item, r.items)
                if not m:
                    m, _score = _match(item, r.items)
                    basis = "similar name" if m else ""
                comparable = m and m["price"] and item["price"] and "other size" not in basis
                row += [m["name"], m["price"], (m["price"] - item["price"]) if comparable else None, basis] if m else ["", None, None, ""]
            data.append(row)
        sheet("Dish prices", head, data, {1: 44})

    # each dish type and size on every menu: how many variants and at what price, side by side
    kinds = {}
    for label, r, _ in rows:
        for i in r.items:
            c = dishes.classify(i)
            if c["label"] and i.get("price"):
                kinds.setdefault((c["label"], c["portion"]), {}).setdefault(r.res_id, []).append(i["price"])
    order = sorted(kinds, key=lambda k: (-(us.res_id in kinds[k]) if us else 0, -len(kinds[k]), k))
    head = ["Dish type", "Size"]
    for label, _, _ in rows:
        head += [f"{label}: items", "avg (₹)", "lowest (₹)"]
    data = []
    for k in order:
        row = [*k]
        for _, r, _ in rows:
            ps = kinds[k].get(r.res_id) or []
            row += [len(ps) or None, round(sum(ps) / len(ps)) if ps else None, min(ps) if ps else None]
        data.append(row)
    sheet("Dish types", head, data, {1: 28})

    every = [(label, r) for label, r, _ in rows]
    sheet("Offers", ["Restaurant", "Offer", "Code"], [[label, o.get("text", ""), o.get("code", "")] for label, r in every for o in r.offers or []])
    sheet("Best sellers", ["Restaurant", "Rank", "Dish", "Price (₹)", "Repeat rate %", "Ratings / popularity"],
          [[label, n, t["name"], t["price"], round(t["reorder"] * 100) if t.get("reorder") is not None else None, round(t["popularity"]) if t.get("popularity") else None]
           for label, r in every for n, t in enumerate(ins[r.res_id].get("top_sellers") or [], 1)])
    sheet("Categories", ["Restaurant", "Category", "Items", "Average price (₹)", "Lowest (₹)", "Highest (₹)"],
          [[label, c, v["items"], v["avg_price"], v["min"], v["max"]] for label, r in every for c, v in (ins[r.res_id].get("by_category") or {}).items()])
    sheet("Combos", ["Restaurant", "Combo", "Price", "Ordered by"], [[label, c["name"], c["price"], c["ordered_by"]] for label, r in every for c in r.combos or []])
    sheet("Out of stock", ["Restaurant", "Item"], [[label, n] for label, r in every for n in ins[r.res_id].get("out_of_stock") or []])
    sheet("Menu gaps", ["Restaurant", "Item", "Missing"],
          [[label, n, what] for label, r in every for what, key in (("Photo", "no_photo"), ("Description", "no_desc")) for n in ins[r.res_id].get(key) or []])
    sheet("Full menus", ["Restaurant", "Section", "Category", "Item", "Dish type", "Price (₹)", "Lowest variant (₹)", "Highest variant (₹)", "Veg",
                         "In stock", "Photo", "Tags", "Repeat rate %", "Description"],
          [[label, i["section"], i["category"], i["name"], dishes.classify(i)["label"], i["price"], i["min_price"], i["max_price"], "Veg" if i["veg"] else "Non-veg",
            "Yes" if i["in_stock"] else "No", "Yes" if i["has_photo"] else "No", ", ".join(i["tags"]),
            round(i["reorder_score"] * 100) if i.get("reorder_score") is not None else None, i.get("desc", "")]
           for label, r in every for i in r.items], {14: 60})

    read = max((r.menu_refreshed_at for _, r, _ in rows if r.menu_refreshed_at), default=None)
    spot = (MarketSpot.objects.filter(outlet=outlet, platform=mk.code).values_list("title", flat=True).first() or "the outlet")
    read_at = read.astimezone(IST).strftime("%d %b %Y %H:%M") if read else ""
    add_dashboard(wb, mk.name, outlet.display_name, spot, read_at, rows, ins, kinds)
    add_notes(wb, mk.name, outlet.display_name, spot, read_at, rows, ins)
    wb.properties.title, wb.properties.creator = f"{mk.name} competition · {outlet.display_name}", "Codeonto"

    buf = BytesIO()
    wb.save(buf)
    name = f"{mk.code}-competition-{(outlet.area or outlet.outlet_name).lower().replace(' ', '-')}-{timezone.localdate():%Y-%m-%d}.xlsx"
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp


@api_view(["GET"])
def menu_download(request, brand_id, outlet_id, platform, res_id):
    """One restaurant's menu as read, as an Excel file (or ?as=csv): every item with its category, prices, offer, veg, stock and photo link,
    plus the restaurant's offers and a summary. Reads from the saved menu; nothing is fetched from the app."""
    import csv

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    mk = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    r = MarketRestaurant.objects.filter(platform=mk.code, res_id=res_id).first()
    if not r or not r.items:
        return Response({"detail": "This restaurant's menu hasn't been read yet. Open it, or press Refresh, first."}, status=404)
    head = ["Section", "Category", "Item", "Dish type", "Price (₹)", "Offer price (₹)", "Offer", "Lowest variant (₹)", "Highest variant (₹)", "Veg",
            "In stock", "Photo", "Photo link", "Tags", "Repeat rate %", "Description"]
    rows = [[i.get("section", ""), i.get("category", ""), i.get("name", ""), dishes.classify(i)["label"], i.get("price"), i.get("offer_price"), i.get("offer_text", ""),
             i.get("min_price"), i.get("max_price"), "Veg" if i.get("veg") else "Non-veg", "Yes" if i.get("in_stock") else "No",
             "Yes" if i.get("has_photo") else "No", i.get("image", ""), ", ".join(i.get("tags") or []),
             round(i["reorder_score"] * 100) if i.get("reorder_score") is not None else None, i.get("desc", "")] for i in r.items]
    stamp = timezone.localdate()
    base = f"{mk.code}-menu-{_safe(r.name)}-{stamp:%Y-%m-%d}"
    if request.query_params.get("as") == "csv":
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{base}.csv"'
        resp.write("\ufeff")  # so Excel reads the rupee sign and other characters correctly
        w = csv.writer(resp)
        w.writerow(head)
        w.writerows(rows)
        return resp

    wb = Workbook()

    def sheet(title, header, data, widths=None, first=False):
        ws = wb.active if first else wb.create_sheet()
        ws.title = title
        ws.append(header)
        for row in data:
            ws.append(row)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0B1229")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        if ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
        for n, col in enumerate(ws.columns, 1):
            ws.column_dimensions[get_column_letter(n)].width = min(max(max(len(str(c.value or "")) for c in col) + 2, 10), (widths or {}).get(n, 40))

    sheet("Menu", head, rows, {16: 60}, first=True)
    try:
        ins = _insights(r)
    except Exception:  # noqa: BLE001  the summary's averages are a courtesy: never lose the menu itself because of them
        ins = {}
    info = r.info or {}
    read = r.menu_refreshed_at.astimezone(IST).strftime("%d %b %Y %H:%M") if r.menu_refreshed_at else ""
    sheet("Summary", ["", ""], [
        ["Restaurant", r.name], ["App", mk.name], ["Rating", r.rating], ["Ratings", r.votes], ["Cost", info.get("cost_text") or info.get("cost_for_two", "")],
        ["Cuisines", ", ".join(info.get("cuisines") or [])], ["Address", info.get("address", "")], ["Items", len(r.items)],
        ["Average price (₹)", ins.get("avg_price")], ["Out of stock now", len(ins.get("out_of_stock") or [])], ["Menu read", read],
        ["Compared from", outlet.display_name], ["Downloaded", f"{stamp:%d %b %Y}"]], {2: 70})
    offers = r.offers or []
    sheet("Offers", ["Offer", "Code"], [[o.get("text", "") if isinstance(o, dict) else str(o), o.get("code", "") if isinstance(o, dict) else ""] for o in offers] or [["No offers running when the menu was read", ""]], {1: 70})
    wb.properties.title, wb.properties.creator = f"{r.name} menu ({mk.name})", "Codeonto"
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{base}.xlsx"'
    return resp


def _safe(name: str) -> str:
    return re.sub(r"[^\w\- ]+", "", name or "").strip()[:80] or "item"


@api_view(["GET"])
def images(request, brand_id, outlet_id, platform, res_id):
    """A zip of one restaurant's menu photos, one folder per category, from the menu as last read."""
    import zipfile
    from concurrent.futures import ThreadPoolExecutor

    import httpx

    mk = _market(platform)
    _outlet(request, brand_id, outlet_id)
    r = MarketRestaurant.objects.filter(platform=mk.code, res_id=res_id).first()
    items = [i for i in (r.items if r else []) if i.get("image")]
    if not items:
        return Response({"detail": "No menu photos saved yet. Open or refresh the restaurant's menu first."}, status=404)

    def get(url):
        # Zomato hands out WebP (?output-format=webp), which many Windows PCs can't open; the same URL without it is JPEG
        if "zmtcdn.com" in url:
            url = url.split("?")[0]
        try:
            resp = httpx.get(url, timeout=20, follow_redirects=True)
            return resp.content if resp.status_code == 200 else None
        except httpx.HTTPError:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        blobs = list(pool.map(get, [i["image"] for i in items]))
    buf, used = BytesIO(), set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for i, data in zip(items, blobs):
            if not data:
                continue
            path = f"{_safe(i.get('category'))}/{_safe(i.get('name'))}"
            n, base = 2, path
            while path in used:
                path, n = f"{base} ({n})", n + 1
            used.add(path)
            ext = ".png" if data[:4] == b"\x89PNG" else ".webp" if data[8:12] == b"WEBP" else ".jpg"
            z.writestr(path + ext, data)
    name = f"{mk.code}-{_safe(r.name).lower().replace(' ', '-')}-photos.zip"
    resp = HttpResponse(buf.getvalue(), content_type="application/zip")
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp


@api_view(["GET"])
def chain_outlets_download(request, brand_id, outlet_id, platform, res_id):
    """Every outlet of a restaurant's brand as an Excel file: area, rating, 12-month orders, monthly average and highly ordered dishes, from what has
    been read so far (nothing is fetched from the app, apart from the outlet list). SocialSpork staff only."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from .market_api import _chain_list, _staff_only, highly_ordered

    if (no := _staff_only(request)):
        return no
    got, err = _chain_list(request, brand_id, outlet_id, platform, res_id)
    if err:
        return err
    outlets = got["outlets"]
    saved = {r.res_id: r for r in MarketRestaurant.objects.filter(platform=_market(platform).code, res_id__in=[o["res_id"] for o in outlets])}
    head_fill, white = PatternFill("solid", fgColor="1F2A44"), Font(bold=True, color="FFFFFF")

    wb = Workbook()
    ws = wb.active
    ws.title = "Outlets"
    ws.append(["Res ID", "Area", "City", "Rating (overall)", "Orders, last 12 months (as shown)", "Orders, last 12 months (number)", "Monthly orders (average)",
               "Highly ordered items", "Top highly ordered items", "Delivers to the selected outlet"])
    for n, o in enumerate(outlets, 2):
        ws.append([o["res_id"], o["area"], o["city"], o.get("overall_rating"), o.get("orders_12m") or None, o.get("orders_num"), f'=IF(F{n}="","",ROUND(F{n}/12,0))',
                   o.get("highly_count") if o.get("read_at") else None, "; ".join(o.get("top_items") or []) or None, o["status"] or "Yes"])
        ws.cell(row=n, column=7).number_format = "#,##0"
        ws.cell(row=n, column=6).number_format = "#,##0"
    for c in ws[1]:
        c.fill, c.font, c.alignment = head_fill, white, Alignment(wrap_text=True, vertical="center")
    for i, w in enumerate([12, 28, 16, 10, 18, 18, 16, 12, 70, 26], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    wi = wb.create_sheet("Highly ordered items")
    wi.append(["Res ID", "Area", "Item", "Category", "Price (₹)", "Veg", "Reorder score", "In stock"])
    for o in outlets:
        for i in highly_ordered(saved[o["res_id"]].items if o["res_id"] in saved else []):
            wi.append([o["res_id"], o["area"], i.get("name"), i.get("category"), i.get("price"), "Veg" if i.get("veg") else "Non-veg",
                       i.get("reorder_score"), "Yes" if i.get("in_stock") else "No"])
    for c in wi[1]:
        c.fill, c.font = head_fill, white
    for i, w in enumerate([12, 28, 40, 24, 10, 10, 14, 10], 1):
        wi.column_dimensions[get_column_letter(i)].width = w
    wi.freeze_panes = "A2"

    wn = wb.create_sheet("Notes")
    read = sum(1 for o in outlets if o.get("read_at"))
    for line in [f"{got.get('name', '')}: {len(outlets)} outlets on {_market(platform).name}, listed {timezone.now().astimezone(IST):%d %b %Y %H:%M} IST.",
                 f"{read} outlets have their menu read; the rest are blank. Use Load orders and top items on the All outlets table to fill them.",
                 "Orders are the delivery orders Zomato shows for the last 12 months, rounded (14K+ means at least 14,000). Dine-in and other apps are not included.",
                 "Monthly orders is the 12-month figure divided by 12: an average with no seasonal pattern.",
                 "Rating is the restaurant's overall rating from its own page."]:
        wn.append([line])
    wn.column_dimensions["A"].width = 140

    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{_safe(got.get("name") or "outlets")}-outlets.xlsx"'
    return resp
