"""Head to head: one competitor's menu against ours, as the numbers a picture needs. Everything comes from the menus already saved (nothing is fetched
from the app unless a menu was never read): the key figures side by side, our dishes against the most alike dish on their menu with the price gap,
the mix of dish types, offers, and a few plain sentences saying who is ahead on what."""
from collections import Counter
from statistics import median

from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import dishes
from .api import _outlet
from .errors import upstream_error
from .market_api import _insights, _market, price_number
from .market_export import _match, _restaurants

MAX_PAIRS = 80
MAX_RIVALS = 6  # one colour each in the picture


def _hygiene(items: list, ins: dict) -> dict:
    """How tidy the listing is: share of dishes with a photo, a real description and in stock, repeated dish names, and one score (their average).
    The score is a rough guide for comparing menus, not a platform figure."""
    n = len(items)
    if not n:
        return {}
    photo, desc = ins.get("photo_pct") or 0, ins.get("desc_pct") or 0
    oos = len(ins.get("out_of_stock") or [])
    stock = round(100 * (n - oos) / n)
    names = Counter((i.get("name") or "").strip().lower() for i in items if i.get("name"))
    dup = sum(c - 1 for c in names.values() if c > 1)
    return {"score": round((photo + desc + stock) / 3), "stock_pct": stock, "duplicates": dup,
            "no_photo": len(ins.get("no_photo") or []), "no_desc": len(ins.get("no_desc") or []),
            "fix_photo": (ins.get("no_photo") or [])[:5], "fix_desc": (ins.get("no_desc") or [])[:5], "fix_stock": (ins.get("out_of_stock") or [])[:5]}


def _side(r, ins: dict) -> dict:
    info = r.info or {}
    cost_text = info.get("cost_text") or info.get("cost_for_two", "")
    offers = [(o.get("text") if isinstance(o, dict) else str(o)) for o in (r.offers or [])]
    return {"name": r.name, "rating": r.rating, "votes": r.votes, "cost_text": cost_text, "cost": price_number(cost_text), "items": ins.get("items"),
            "categories": ins.get("categories"), "avg_price": ins.get("avg_price"), "veg_pct": ins.get("veg_pct"), "photo_pct": ins.get("photo_pct"),
            "desc_pct": ins.get("desc_pct"), "out_of_stock": len(ins.get("out_of_stock") or []), "offers": len(offers), "offer_list": offers[:6],
            "top_sellers": (ins.get("top_sellers") or [])[:5], "hygiene": _hygiene(r.items or [], ins)}


def _pairs(us_items: list, their_items: list) -> list[dict]:
    """Our dishes against the most alike dish on their menu, only where both have a price and the sizes agree."""
    out = []
    for item in us_items:
        m, basis = dishes.match(item, their_items)
        if not m:
            m, _score = _match(item, their_items)
            basis = "similar name" if m else ""
        if not m or not m.get("price") or not item.get("price") or "other size" in basis:
            continue
        diff = m["price"] - item["price"]
        out.append({"dish": item["name"], "type": dishes.classify(item)["label"], "ours": item["price"], "theirs": m["price"], "their_dish": m["name"],
                    "diff": diff, "pct": round(100 * diff / item["price"], 1)})
    out.sort(key=lambda p: -abs(p["diff"]))
    return out


def _mix(us_items: list, their_items: list, top: int = 8) -> list[dict]:
    label = lambda i: dishes.classify(i)["label"] or "Other"
    a, b = Counter(label(i) for i in us_items), Counter(label(i) for i in their_items)
    return [{"type": t, "ours": a.get(t, 0), "theirs": b.get(t, 0)} for t, _ in (a + b).most_common(top)]


def _verdict(us: dict, them: dict, pairs: list[dict]) -> list[dict]:
    """A few plain sentences, each tagged good / bad / neutral from OUR point of view."""
    out = []
    if len(pairs) >= 3:
        cheaper, pricier = sum(p["diff"] < 0 for p in pairs), sum(p["diff"] > 0 for p in pairs)
        typical = median(p["pct"] for p in pairs)
        word = "lower" if typical < 0 else "higher"
        out.append({"tone": "bad" if cheaper > pricier else "good" if pricier > cheaper else "neutral",
                    "text": f"On {len(pairs)} dishes that match, they are cheaper on {cheaper} and pricier on {pricier}. Typically {abs(typical):.0f}% {word} than you."})
    if us["rating"] is not None and them["rating"] is not None:
        d = round(them["rating"] - us["rating"], 1)
        out.append({"tone": "bad" if d > 0 else "good" if d < 0 else "neutral",
                    "text": f"Their rating is {them['rating']:.1f}★ against your {us['rating']:.1f}★" + (f" ({abs(d):.1f} {'above' if d > 0 else 'below'} you)." if d else ", level.")})
    if us["photo_pct"] is not None and them["photo_pct"] is not None and abs(us["photo_pct"] - them["photo_pct"]) >= 5:
        better = them["photo_pct"] > us["photo_pct"]
        out.append({"tone": "bad" if better else "good", "text": f"{them['photo_pct']}% of their items have a photo; yours {us['photo_pct']}%."})
    if us["desc_pct"] is not None and them["desc_pct"] is not None and abs(us["desc_pct"] - them["desc_pct"]) >= 10:
        better = them["desc_pct"] > us["desc_pct"]
        out.append({"tone": "bad" if better else "good", "text": f"{them['desc_pct']}% of their items have a description; yours {us['desc_pct']}%."})
    uh, th = us.get("hygiene") or {}, them.get("hygiene") or {}
    if uh and th and abs(uh["score"] - th["score"]) >= 5:
        better = th["score"] > uh["score"]
        out.append({"tone": "bad" if better else "good", "text": f"Menu hygiene: theirs scores {th['score']} against your {uh['score']}."})
    if them["offers"] or us["offers"]:
        out.append({"tone": "neutral", "text": f"They run {them['offers']} offer{'s' if them['offers'] != 1 else ''}" + (f" (best: {them['offer_list'][0]})" if them["offer_list"] else "")
                    + f"; you run {us['offers']}."})
    return out


def build(us_r, us_ins: dict, them_r, them_ins: dict) -> dict:
    us, them = _side(us_r, us_ins), _side(them_r, them_ins)
    pairs = _pairs(us_r.items, them_r.items)
    return {"us": us, "them": them, "pairs": pairs[:MAX_PAIRS], "pair_count": len(pairs), "mix": _mix(us_r.items, them_r.items), "verdict": _verdict(us, them, pairs)}


@api_view(["GET"])
def head_to_head(request, brand_id, outlet_id, platform, res_id):
    mk = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    try:
        rows = _restaurants(mk, outlet, [res_id], with_us=True)
    except mk.Error as e:
        return upstream_error(e)
    us = next((r for _, r, is_us in rows if is_us), None)
    them = next((r for _, r, is_us in rows if not is_us and r.res_id == str(res_id)), None)
    if not us or not us.items:
        return Response({"detail": f"We can't compare yet: this outlet's own {mk.name} menu isn't known. Mark which restaurant is yours first (\"This is us\")."}, status=404)
    if not them or not them.items:
        return Response({"detail": "That restaurant's menu hasn't been read yet. Open it or press Refresh first."}, status=404)
    return Response(build(us, _insights(us), them, _insights(them)))


@api_view(["GET"])
def head_to_head_many(request, brand_id, outlet_id, platform):
    """?res_ids=a,b,c: you against several competitors at once. {us, rivals: [{them, pairs, pair_count, mix, verdict}], skipped: [names], truncated: bool}."""
    mk = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    ids = [x.strip() for x in (request.query_params.get("res_ids") or "").split(",") if x.strip()]
    if not ids:
        return Response({"detail": "Pick at least one competitor."}, status=400)
    try:
        rows = _restaurants(mk, outlet, ids[:MAX_RIVALS], with_us=True)
    except mk.Error as e:
        return upstream_error(e)
    us = next((r for _, r, is_us in rows if is_us), None)
    if not us or not us.items:
        return Response({"detail": f"We can't compare yet: this outlet's own {mk.name} menu isn't known. Mark which restaurant is yours first (\"This is us\")."}, status=404)
    us_ins = _insights(us)
    rivals, skipped = [], []
    for _, r, is_us in rows:
        if is_us:
            continue
        if not r.items:
            skipped.append(r.name)
            continue
        b = build(us, us_ins, r, _insights(r))
        b.pop("us")
        rivals.append(b)
    if not rivals:
        return Response({"detail": "None of those restaurants' menus has been read yet. Open one or press Refresh first."}, status=404)
    return Response({"us": _side(us, us_ins), "rivals": rivals, "skipped": skipped, "truncated": len(ids) > MAX_RIVALS})
