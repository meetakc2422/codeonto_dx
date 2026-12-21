"""The menu report: a score out of 100 for one outlet's menu on one delivery app, the three fixes worth the most points, and whether
the outlet should spend more on ads before making them. Pure functions: the menu is the list of dishes as the app shows it.

The weights are our judgement, not a measured link to orders, so the report never promises a sales gain. Price against similar
restaurants is not scored yet, so the other parts are scaled to 100."""

from statistics import median

GOOD_SCORE = 70   # under this, the menu needs work before more ad money
LOW_CART = 0.85   # adding to cart under this share of the comparison is "low"
SMALL, BIG = 3, 25  # a category with fewer or more dishes than this is hard to use
SKIP_CATEGORIES = ("recommended", "most ordered", "bestseller", "order again", "previously ordered")
SHOWN = 50        # dish names listed under a fix
WEIGHTS = {"photos": 30, "desc": 20, "stock": 15, "layout": 10, "marked": 5, "combos": 5, "prices": 5}


def score(items: list, combos: list | None = None, platform: str = "zomato") -> dict | None:
    """{score, dishes, parts: [{key, name, got, of}], fixes: [{key, points, title, why, dishes}]} or None for an empty menu."""
    if not items:
        return None
    n = len(items)
    names = lambda xs: [x.get("name", "") for x in xs][:SHOWN]
    no_photo = [i for i in items if not i.get("has_photo")]
    no_desc = [i for i in items if not (i.get("desc") or "").strip()]
    out = [i for i in items if i.get("in_stock") is False]
    cats = {}
    for i in items:
        c = (i.get("category") or "").strip()
        if c and not c.lower().startswith(SKIP_CATEGORIES):
            cats.setdefault(c, []).append(i)
    odd = {c: len(xs) for c, xs in cats.items() if not SMALL <= len(xs) <= BIG}
    marked = any(i.get("reorder_score") or any("best" in t.lower() or "must" in t.lower() for t in i.get("tags") or []) for i in items)
    has_combo = bool(combos) or any("combo" in f"{i.get('name', '')} {i.get('category', '')}".lower() or "meal" in (i.get("category") or "").lower() for i in items)
    prices = [float(i["price"]) for i in items if i.get("price")]
    mid = median(prices) if prices else 0
    spread = bool(mid) and min(prices) <= 0.7 * mid and max(prices) >= 1.3 * mid

    share = {"photos": 1 - len(no_photo) / n, "desc": 1 - len(no_desc) / n, "stock": 1 - len(out) / n,
             "layout": 1 - len(odd) / len(cats) if cats else 0.0, "marked": 1.0 if marked else 0.0, "combos": 1.0 if has_combo else 0.0,
             "prices": 1.0 if spread else 0.0}
    weights = dict(WEIGHTS)
    if platform != "zomato":  # the Swiggy app does not tell us about bestseller marks reliably, so it is not held against the menu
        weights.pop("marked")
    total = sum(weights.values())
    got = {k: share[k] * w * 100 / total for k, w in weights.items()}
    label = {"photos": "Dish photos", "desc": "Descriptions", "stock": "Dishes available", "layout": "Menu sections",
             "marked": "Bestsellers marked", "combos": "Meal combos", "prices": "Range of prices"}
    s = round(sum(got.values()))
    text = {
        "photos": (f"Add photos to {len(no_photo)} dish{'es' if len(no_photo) != 1 else ''}", "Start with your best-selling dishes.", names(no_photo)),
        "desc": (f"Describe {len(no_desc)} dish{'es' if len(no_desc) != 1 else ''}", "One line each: what is in it and how much.", names(no_desc)),
        "stock": (f"{len(out)} dish{'es are' if len(out) != 1 else ' is'} switched off", "Switch them back on, or remove the ones you no longer make.", names(out)),
        "layout": (f"Tidy {len(odd)} menu section{'s' if len(odd) != 1 else ''}", f"Keep {SMALL} to {BIG} dishes in a section.", [f"{c} ({k})" for c, k in odd.items()][:SHOWN]),
        "marked": ("Mark your bestsellers", "Show people what to pick first.", []),
        "combos": ("Add meal combos", "A main with a side and a drink at one price.", []),
        "prices": ("Offer a low and a high priced choice", "Add something affordable and something special around your usual price.", []),
    }
    fixes = [{"key": k, "points": round(weights[k] * 100 / total - got[k]), "title": text[k][0], "why": text[k][1], "dishes": text[k][2]} for k in weights]
    fixes = sorted([f for f in fixes if f["points"] >= 1], key=lambda f: -f["points"])[:3]
    return {"score": s, "dishes": n, "parts": [{"key": k, "name": label[k], "got": round(got[k]), "of": round(w * 100 / total)} for k, w in weights.items()],
            "fixes": fixes}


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
