"""The plain figures of a menu as the app shows it, for comparing an outlet with its competitors. Counted, never estimated."""

from statistics import median

from apps.competition.dishes import TYPES

PERSONAL = ("recommended", "most ordered", "order again", "previously")
MIN_DISHES = 10  # fewer than this is usually a half-read menu or a closed outlet


def _own(items: list) -> list:
    """The menu without the sections the app makes up for the person looking."""
    return [i for i in items or [] if not str(i.get("section") or "").lower().startswith(PERSONAL)]


def facts(items: list) -> dict | None:
    """{dishes, photo, desc, addon (shares 0 to 1), price (middle dish price)}. None for a menu too short to judge, or one read before
    add-ons were kept (read it again)."""
    items = _own(items)
    n = len(items)
    if n < MIN_DISHES or not any("addon" in i for i in items):
        return None
    share = lambda f: sum(1 for i in items if f(i)) / n
    prices = [float(i["price"]) for i in items if i.get("price")]
    return {"dishes": n, "photo": share(lambda i: i.get("has_photo")), "desc": share(lambda i: (i.get("desc") or "").strip()),
            "addon": share(lambda i: i.get("addon")), "price": round(median(prices)) if prices else None}


def kinds(items: list) -> set:
    """The kinds of dish on a menu (Biryani, Burger...), by name."""
    out = set()
    for i in _own(items):
        name = (i.get("name") or "").lower()
        out.update([next((t for t, words in TYPES if any(w in name for w in words)), None)])
    return out - {None}


def missing(ours: list, rivals: list, top: int = 8) -> list:
    """[{kind, at}]: kinds of dish that at least two competitors sell (or the only one) and we don't, most widely sold first."""
    mine, seen = kinds(ours), {}
    menus = [kinds(r) for r in rivals if _own(r)]
    for m in menus:
        for k in m - mine:
            seen[k] = seen.get(k, 0) + 1
    need = min(2, len(menus))
    return [{"kind": k, "at": n} for k, n in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0])) if need and n >= need][:top]
