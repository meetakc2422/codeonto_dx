"""Menu & Discounts, "Zomato vs Swiggy prices": the same outlet's two menus side by side, and the dishes priced differently.

It reads the menus the collector already keeps (OutletMenu, 8 am and 8 pm), so nothing extra is asked of the apps. Two prices are
compared: the MRP (the menu price before any offer; for a dish with sizes the starting price, which is what both apps show) and the price
with the dish's own offer, when it has one. GST, packing and delivery charges, and coupons for the whole order, are left out.

Dishes are paired by name. Only an identical name (ignoring capitals, punctuation and "&"/"and") counts as the same dish; a name that
is merely spelt a little differently is listed apart, to be checked by a person, and never counted."""

import io
import re
import unicodedata
from difflib import SequenceMatcher

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff

from .menu_report import _sheet
from .models import MenuWatch, OutletMenu

APPS = ("zomato", "swiggy")
SAME_WORD = 0.83  # "panner" and "paneer", "momo" and "momos"; not "veg" and "egg", nor "half" and "full"


def key(name: str) -> str:
    """'Chilli-Paneer  (8pcs) & Rice' -> 'chilli paneer 8 pcs and rice'. Sizes and counts stay: they make it another dish."""
    text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    text = re.sub(r"(\d)([a-z])", r"\1 \2", text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split()) or " ".join(str(name or "").lower().split())  # a name in Hindi stays as it is


def _num(v):
    v = round(float(v), 2)
    return int(v) if v == int(v) else v


def _menu(items: dict) -> dict:
    """{key: {"name", "prices": {MRP: offer price or None}}} of the dishes that are showing and have a price."""
    out = {}
    for item in (items or {}).values():
        price, k = item.get("price"), key(item.get("name"))
        if not k or not price or "gone" in (item.get("pending") or {}):
            continue
        price, offer = _num(price), item.get("offer")
        offer = _num(offer) if offer and offer < price else None
        prices = out.setdefault(k, {"name": item["name"].strip(), "prices": {}})["prices"]
        prices[price] = min(filter(None, (offer, prices.get(price))), default=None)
    return out


def _row(z: dict, s: dict) -> dict:
    """One dish: the MRP on each app and the gap (Swiggy minus Zomato), and the same for what it costs with its offer. offer_diff is None
    when neither app has an offer on it; an app without one is taken at its MRP."""
    same = z["prices"].keys() & s["prices"].keys()  # a dish listed twice on an app is the same if any price is
    a, b = (min(same),) * 2 if same else (min(z["prices"]), min(s["prices"]))
    x, y = z["prices"][a], s["prices"][b]
    return {"dish": z["name"], "swiggy_name": s["name"], "zomato": a, "swiggy": b, "diff": round(b - a, 2), "pct": round(100 * (b - a) / a, 1),
            "zomato_offer": x, "swiggy_offer": y, "offer_diff": round((y or b) - (x or a), 2) if x or y else None}


def _spelt_alike(a: str, b: str) -> bool:
    """The same words in the same order, some with a small spelling difference; numbers must be equal."""
    x, y = a.split(), b.split()
    return len(x) == len(y) and all(p == q or (not (p + q).isdigit() and SequenceMatcher(None, p, q).ratio() >= SAME_WORD) for p, q in zip(x, y))


def compare(zomato: dict, swiggy: dict, full: bool = False) -> dict:
    """Two menus as the collector keeps them -> how many dishes are on both, and those with another MRP or
    another offer price, biggest gap first. full also gives the near-same names and the dishes on one app only."""
    z, s = _menu(zomato), _menu(swiggy)
    both = z.keys() & s.keys()
    big = lambda r: (-abs(r["diff"]), -abs(r["offer_diff"] or 0), r["dish"].lower())
    out = {"both": len(both), "differ": sorted((r for r in (_row(z[k], s[k]) for k in both) if r["diff"] or r["offer_diff"]), key=big)}
    if full:
        left, right, close = sorted(z.keys() - both), sorted(s.keys() - both), []
        for k in left:
            alike = [x for x in right if _spelt_alike(k, x)]
            if len(alike) == 1 and sum(_spelt_alike(x, alike[0]) for x in left) == 1:  # one candidate each way, else it is a guess
                close.append((k, alike[0]))
        paired = {x for pair in close for x in pair}
        alone = lambda menu, keys: sorted(({"dish": menu[k]["name"], "price": min(menu[k]["prices"])} for k in keys if k not in paired), key=lambda d: d["dish"].lower())
        out |= {"close": sorted((_row(z[a], s[b]) for a, b in close), key=big), "only_zomato": alone(z, left), "only_swiggy": alone(s, right)}
    return out


def _read(outlet: str = "", brand: str = "", full: bool = False) -> list[dict]:
    """Every watched outlet with its comparison, most differences first. "missing" names the app without a menu, and why."""
    qs = BrandOutlet.objects.filter(is_active=True, id__in=MenuWatch.objects.values("outlet_id")).select_related("brand")
    if outlet:
        qs = qs.filter(id=outlet)
    if brand:
        qs = qs.filter(brand_id=brand)
    outlets, menus = list(qs), {}
    for m in OutletMenu.objects.filter(outlet_id__in=[o.id for o in outlets], platform__in=APPS):
        menus[(m.outlet_id, m.platform)] = m
    rows = []
    for o in outlets:
        got = {p: menus.get((o.id, p)) for p in APPS}
        ids = {"zomato": o.zomato_id, "swiggy": o.swiggy_id}
        row = {"id": o.id, "brand_id": o.brand_id, "brand": o.brand.name, "name": o.display_name,
               "checked": {p: m.checked_at if m else None for p, m in got.items()},
               "missing": {p: "not read yet" if ids[p] else "not listed" for p, m in got.items() if not m}, "both": 0, "differ": [],
               # menus read before the collector kept offer prices say nothing about offers: not the same as having none
               "offers_read": all(m and any("offer" in i for i in m.items.values()) for m in got.values())}
        if all(got.values()):
            row |= compare(got["zomato"].items, got["swiggy"].items, full)
        rows.append(row)
    return sorted(rows, key=lambda r: (bool(r["missing"]), -sum(bool(d["diff"]) for d in r["differ"]), -len(r["differ"]), r["brand"].lower(), r["name"].lower()))


@api_view(["GET"])
@permission_classes([IsStaff])
def menu_prices(request):
    """GET: every watched outlet with its counts. GET ?outlet=ID: that outlet dish by dish."""
    outlet = request.query_params.get("outlet", "")
    if outlet.isdigit():
        found = _read(outlet=outlet, full=True)
        return Response(found[0] if found else {"detail": "This outlet is not being watched"}, status=200 if found else 404)
    rows = _read()
    for r in rows:
        found = r.pop("differ")
        up, down = sum(d["diff"] > 0 for d in found), sum(d["diff"] < 0 for d in found)
        r |= {"differ": up + down, "zomato_higher": down, "swiggy_higher": up, "offer_differ": sum(bool(d["offer_diff"]) for d in found)}
    return Response({"outlets": rows})


@api_view(["GET"])
@permission_classes([IsStaff])
def menu_prices_xlsx(request):
    """The price differences of every watched outlet (or ?brand=ID's) as Excel."""
    brand = request.query_params.get("brand", "")
    rows = _read(brand=brand if brand.isdigit() else "", full=True)
    when = lambda t: timezone.localtime(t).replace(tzinfo=None) if t else None
    wb = Workbook()
    wb.remove(wb.active)
    more = lambda diff: None if diff is None else "Same" if not diff else "Swiggy" if diff > 0 else "Zomato"
    prices = lambda d: [d["zomato"], d["swiggy"], d["diff"], d["pct"], more(d["diff"]), d["zomato_offer"], d["swiggy_offer"], d["offer_diff"], more(d["offer_diff"])]
    head = ["Zomato MRP", "Swiggy MRP", "MRP difference (Swiggy - Zomato)", "MRP difference %", "MRP higher on",
            "Zomato offer price", "Swiggy offer price", "Offer price difference (Swiggy - Zomato)", "Costs more after offer on"]
    wide = (12, 12, 18, 12, 14, 14, 14, 20, 16)
    _sheet(wb, "Price differences", ["Brand", "Outlet", "Dish", *head], [[r["brand"], r["name"], d["dish"], *prices(d)] for r in rows for d in r["differ"]], (24, 34, 44, *wide))
    note = lambda r: ", ".join(f"{p.title()} {why}" for p, why in r["missing"].items()) or ("" if r["offers_read"] else "Offer prices not read yet")
    _sheet(wb, "Outlets", ["Brand", "Outlet", "Dishes on both", "MRP differs", "Offer price differs", "Zomato menu read", "Swiggy menu read", "Note"],
           [[r["brand"], r["name"], r["both"], sum(bool(d["diff"]) for d in r["differ"]), sum(bool(d["offer_diff"]) for d in r["differ"]) if r["offers_read"] else None,
             when(r["checked"]["zomato"]), when(r["checked"]["swiggy"]), note(r)] for r in rows], (24, 34, 14, 12, 17, 19, 19, 30))
    close = [[r["brand"], r["name"], d["dish"], d["swiggy_name"], *prices(d)] for r in rows for d in r.get("close", []) if d["diff"] or d["offer_diff"]]
    _sheet(wb, "Similar names to check", ["Brand", "Outlet", "Name on Zomato", "Name on Swiggy", *head], close, (24, 34, 40, 40, *wide))
    for ws in wb:  # a dish name that starts with "=" is words, never a formula
        for cells in ws.iter_rows(min_row=2):
            for c in cells:
                if c.data_type == "f":
                    c.data_type = "s"
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="zomato-vs-swiggy-prices_{timezone.localdate().isoformat()}.xlsx"'
    return resp
