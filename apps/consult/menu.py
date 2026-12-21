"""The menu report: a score out of 100 for one outlet's menu on one delivery app, the things most worth fixing, and whether the
outlet should spend more on ads before making them. Pure functions: the menu is the list of dishes as the app shows it.

The score is START plus points for dish photos, descriptions and add-ons, set against Zomato's own menu scores for 274 outlets
(17 Dec 2026). Zomato judges each in steps, not evenly: photos and descriptions count in full once about 9 dishes in 10 have them,
and add-ons count mostly for being there at all (1 dish in 7). On brands left out of the fit it is about 6 points off on average.
It is what goes with a higher score, not Zomato's formula and not a link to orders, so the report never promises a gain.
Zomato also judges menu structure and packaging charges; neither could be worked out from the app. The best it gives is 89."""

from statistics import median

from . import menu_facts

GOOD_SCORE = 70   # under this, the menu needs work before more ad money
LOW_CART = 0.85   # adding to cart under this share of the comparison is "low"
SHOWN = 50        # dish names listed under a fix
START = 18
WEIGHTS = {"photos": 32, "desc": 15, "addon": 24}
ENOUGH = 0.9          # this share of dishes with photos, or descriptions, earns all their points
SOME_ADDONS = 0.14    # this share of dishes with add-ons earns ADDONS_THERE of the add-on points; the rest grow with the share
ADDONS_THERE = 2 / 3


def score(items: list, combos: list | None = None, platform: str = "zomato") -> dict | None:
    """{score, dishes, parts: [{key, name, got, of}], fixes: [{key, points, title, why, dishes}]} or None for an empty menu."""
    if not items:
        return None
    items = menu_facts._own(items) or items  # the app's made-up "recommended" sections are not the menu
    n = len(items)
    names = lambda xs: [x.get("name", "") for x in xs][:SHOWN]
    no_photo = [i for i in items if not i.get("has_photo")]
    no_desc = [i for i in items if not (i.get("desc") or "").strip()]
    out = [i for i in items if i.get("in_stock") is False]
    no_addon = [i for i in items if not i.get("addon")]
    knows_addons = any("addon" in i for i in items)  # menus read before add-ons were kept don't say
    marked = any(i.get("reorder_score") or any("best" in t.lower() or "must" in t.lower() for t in i.get("tags") or []) for i in items)
    has_combo = bool(combos) or any("combo" in f"{i.get('name', '')} {i.get('category', '')}".lower() or "meal" in (i.get("category") or "").lower() for i in items)
    prices = [float(i["price"]) for i in items if i.get("price")]
    mid = median(prices) if prices else 0
    spread = bool(mid) and min(prices) <= 0.7 * mid and max(prices) >= 1.3 * mid

    addons = 1 - len(no_addon) / n
    share = {"photos": min((1 - len(no_photo) / n) / ENOUGH, 1), "desc": min((1 - len(no_desc) / n) / ENOUGH, 1),
             "addon": ADDONS_THERE * min(addons / SOME_ADDONS, 1) + (1 - ADDONS_THERE) * addons}
    weights = dict(WEIGHTS)
    if not knows_addons:
        weights.pop("addon")
    scale = sum(WEIGHTS.values()) / sum(weights.values())  # an unknown part counts as the others do, not as missing
    got = {k: share[k] * w * scale for k, w in weights.items()}
    label = {"photos": "Dish photos", "desc": "Descriptions", "addon": "Add-ons"}
    s = round(START + sum(got.values()))
    text = {
        "photos": (f"Add photos to {len(no_photo)} dish{'es' if len(no_photo) != 1 else ''}", "Start with your best-selling dishes.", names(no_photo)),
        "desc": (f"Describe {len(no_desc)} dish{'es' if len(no_desc) != 1 else ''}", "One line each: what is in it and how much.", names(no_desc)),
        "stock": (f"{len(out)} dish{'es are' if len(out) != 1 else ' is'} switched off", "Switch them back on, or remove the ones you no longer make.", names(out)),
        "addon": (f"Add add-ons to {len(no_addon)} dish{'es' if len(no_addon) != 1 else ''}", "Extra toppings, sides or a drink that go with the dish.", names(no_addon)),
        "marked": ("Mark your bestsellers", "Show people what to pick first.", []),
        "combos": ("Add meal combos", "A main with a side and a drink at one price.", []),
        "prices": ("Offer a low and a high priced choice", "Add something affordable and something special around your usual price.", []),
    }
    fix = lambda k, points: {"key": k, "points": points, "title": text[k][0], "why": text[k][1], "dishes": text[k][2]}
    # first what the score was fitted on, by the points it would add
    fixes = [fix(k, round(weights[k] * scale - got[k])) for k in weights]
    fixes = sorted([f for f in fixes if f["points"] >= 1], key=lambda f: -f["points"])
    # then plain good practice, which the score does not count
    other = {"stock": bool(out), "combos": not has_combo, "marked": not marked and platform == "zomato", "prices": not spread}
    fixes += [fix(k, 0) for k, wanted in other.items() if wanted]
    return {"score": s, "dishes": n, "parts": [{"key": k, "name": label[k], "got": round(got[k]), "of": round(w * scale)} for k, w in weights.items()],
            "fixes": fixes[:3]}


def ad_advice(menu_score: int, cart: float | None, usual: float | None, fixes: int) -> dict:
    """{tone, title, why}: whether to add ad money now. cart is the share of menu opens that added to cart; usual is what to compare it
    with (the client's other outlets, or this outlet earlier). Without them only the menu score speaks."""
    low_menu = menu_score < GOOD_SCORE
    low_cart = None if cart is None or not usual else cart < LOW_CART * usual
    things = f"the {fixes} thing{'s' if fixes != 1 else ''} above" if fixes else "the menu"
    if low_menu and low_cart is not False:
        return {"tone": "bad", "title": "Don't increase your ads yet", "why": f"Ads bring people to your menu. Fix {things} first, so more of them order."}
    if low_menu:
        return {"tone": "warn", "title": "Keep ads where they are", "why": f"People are adding to cart as usual, but the menu can be better. Fix {things} before spending more."}
    if low_cart:
        return {"tone": "warn", "title": "Check before adding ads", "why": "The menu looks fine, but fewer people add to cart. Check prices, delivery time and discounts first."}
    if low_cart is None:
        return {"tone": "warn", "title": "Menu looks ready", "why": "We don't have enough cart figures to be sure. If you add ad money, add a little and watch the orders."}
    return {"tone": "good", "title": "Your menu is ready for ads", "why": "You can try a small increase and watch whether orders rise."}
