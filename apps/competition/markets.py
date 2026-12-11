"""One adapter per delivery app, so the competition pages work the same for Zomato and Swiggy. Each turns the app's
own calls into: find a spot to stand at, search around it, and read a restaurant's menu (all in the same shapes)."""

import re

from . import swiggy, zomato

INDIA = (20.5937, 78.9629)  # where to search from before an outlet has a spot or a Google listing


class Zomato:
    code, name = "zomato", "Zomato"
    Error = zomato.ZomatoAppError
    configured = staticmethod(zomato.configured)
    SPOT_KEYS = {"lat", "lng", "city_id", "entity_id", "entity_type", "delivery_subzone_id", "cell_id", "poi_id", "place_type"}

    @staticmethod
    def linked_id(outlet):
        return outlet.zomato_id

    chain_outlets = staticmethod(zomato.chain_outlets)

    @staticmethod
    def spot_from_pin(lat, lng, title="", address=""):
        raw = {"entity_latitude": lat, "entity_longitude": lng, "user_defined_latitude": lat, "user_defined_longitude": lng,
               "entity_id": 0, "entity_type": "", "location_type": "geocode", "entity_title": "", "entity_subtitle": "", "place": {}}
        return zomato.location_details({"raw": raw, "lat": lat, "lng": lng})

    @staticmethod
    def locations(q, lat, lng):
        return [{"title": f["title"], "address": f["address"], "distance": f["distance"], "pick": {"raw": f["raw"], "lat": f["lat"], "lng": f["lng"]}}
                for f in zomato.location_search(q, lat, lng)[:12]]

    @staticmethod
    def confirm(pick):
        return zomato.location_details(pick)

    @staticmethod
    def _listing(spot, q, search, want=10, max_pages=3, cursor=None):
        """{total, restaurants, cursor}: up to `want` restaurants for a search. Zomato sends about 6 a page; the next page needs the previous
        page's token. cursor is where the list stopped (None at its end): pass it back to get the ones after these."""
        c = cursor or {"q": q, "search": search, "page": 1, "postback": None, "has_more": True, "total": None, "left": [], "seen": []}
        out, seen = list(c["left"]), set(c["seen"])
        page, pb, has_more, total = c["page"], c["postback"], c["has_more"], c["total"]
        for _ in range(max_pages):
            if len(out) >= want or not has_more:
                break
            got = zomato.search_restaurants(spot, c["q"], page=page, search=c["search"], postback=pb)
            total, pb = got.get("total") if total is None else total, got.get("postback")
            page, has_more = page + 1, bool(got.get("has_more") and pb)
            for r in got["restaurants"]:
                if r["res_id"] and r["res_id"] not in seen:
                    seen.add(r["res_id"])
                    out.append(r)
        left = out[want:]
        after = {**c, "page": page, "postback": pb, "has_more": has_more, "total": total, "left": left, "seen": sorted(seen)} if left or has_more else None
        return {"total": total, "restaurants": out[:want], "cursor": after}

    @staticmethod
    def more(spot, cursor):
        """(restaurants, cursor): the next ones of a search, from where `cursor` stopped."""
        listed = Zomato._listing(spot, cursor["q"], cursor["search"], cursor=cursor)
        return listed["restaurants"], listed["cursor"]

    @staticmethod
    def search(spot, q, kind=None, after=None):
        """kind: None works out what was typed; "restaurant", "dish" or "cuisine" asks for only that. Zomato's own suggestions tell them
        apart: a restaurant has a res_id, a dish is marked "Dish", and a cuisine or category is marked "See all restaurants".
        after: a dict that gets the cursor for `more` when the list goes on (restaurant name matches have no more)."""
        hints = zomato.suggest(spot, q)
        # a restaurant in the typing dropdown is a name match. The dropdown does not say whether it delivers here, and a check through Zomato's own search
        # turned out to be unreliable (the customer app shows restaurants that check missed), so it is never hidden: it is listed after the real results, marked
        named = [{"res_id": h["res_id"], "name": h["name"].strip(), "rating": None, "offers": [], "is_ad": False,
                  "distance_km": None, "delivery_time": "", "area": "", "suggested": True} for h in hints if h["res_id"]][:5]
        if kind == "restaurant":
            return q, None, named
        if kind in ("dish", "cuisine"):
            want = "Dish" if kind == "dish" else "See all restaurants"
            hit = next((h for h in hints if h["search"] and not h["res_id"] and (h.get("kind") or "").strip() == want), None)
            if not hit:
                return q, 0, []
            listed = Zomato._listing(spot, q, hit["search"])
            if after is not None and listed["cursor"]:
                after.update(listed["cursor"])
            return hit["name"], None, listed["restaurants"]
        dish = next((h for h in hints if h["search"] and not h["res_id"]), None)
        listed = Zomato._listing(spot, q, dish["search"]) if dish else {"total": None, "restaurants": [], "cursor": None}
        label = dish["name"] if dish else q
        if "|{" in label or label.startswith("<"):  # Zomato's own styling markup, not text to show
            label = q
        # the list is the app's own order, but a restaurant the dropdown named is never pushed off the end by it: those take the last places
        real = {r["res_id"] for r in listed["restaurants"]}
        extra = [n for n in named if n["res_id"] not in real]
        keep = max(10 - len(extra), 0)
        rows = listed["restaurants"][:keep] + extra
        if after is not None and dish:
            # the ones the name matches pushed off open the next batch, and a name match already shown is not listed again
            cursor, pushed = listed["cursor"], listed["restaurants"][keep:]
            if cursor or pushed:
                cursor = cursor or {"q": q, "search": dish["search"], "page": 1, "postback": None, "has_more": False, "total": listed["total"], "left": [], "seen": []}
                shown = {n["res_id"] for n in extra}
                after.update({**cursor, "left": pushed + [r for r in cursor["left"] if r["res_id"] not in shown], "seen": sorted(set(cursor["seen"]) | shown)})
        return label, listed.get("total"), rows[:10]

    @staticmethod
    def ranked(spot, q, pages=5):
        """What the app lists for a cuisine, in the app's order: (total, [{res_id, name, rating, distance_km, delivery_time, is_ad, offer}]). Up to `pages` pages of ~6; Zomato's
        paging needs the previous page's postback token."""
        dish = next((h for h in zomato.suggest(spot, q) if h["search"] and not h["res_id"]), None)
        if not dish:
            return None, []
        out, seen, total, pb = [], set(), None, None
        for page in range(1, pages + 1):
            got = zomato.search_restaurants(spot, q, page=page, search=dish["search"], postback=pb)
            total, pb = got.get("total"), got.get("postback")
            for r in got["restaurants"]:
                if r["res_id"] and r["res_id"] not in seen:
                    seen.add(r["res_id"])
                    out.append({"res_id": r["res_id"], "name": r["name"], "rating": r.get("rating"), "distance_km": r.get("distance_km"),
                                "delivery_time": r.get("delivery_time", ""), "is_ad": r.get("is_ad", False),
                                "offer": ((r.get("offers") or [{}])[0].get("text") or "")})
            if not got.get("has_more") or not pb:
                break
        return total, out

    @staticmethod
    def names(spot, text):
        return [(h["res_id"], h["name"].strip()) for h in zomato.suggest(spot, text) if h["res_id"]]

    @staticmethod
    def menu(spot, res_id):
        got = zomato.menu(spot, res_id)
        return {**got, "info": {"orders_12m": got.get("orders_12m", "")}}

    @staticmethod
    def profile(spot, res_id):
        """Cuisines, price, address and opening hours from the restaurant's info page (one light call, no menu)."""
        return zomato.res_info(spot, res_id)


class Swiggy:
    code, name = "swiggy", "Swiggy"
    Error = swiggy.SwiggyAppError
    configured = staticmethod(swiggy.configured)
    SPOT_KEYS = {"lat", "lng", "city_id", "city"}

    @staticmethod
    def linked_id(outlet):
        return outlet.swiggy_id

    @staticmethod
    def spot_from_pin(lat, lng, title="", address=""):
        s = swiggy.spot(lat, lng)
        return {**s, "title": title or s["city"], "address": address, "serviceable": bool(s["city_id"])}

    @staticmethod
    def locations(q, lat, lng):
        return [{"title": f["title"], "address": f["address"], "distance": "", "pick": {"place_id": f["place_id"]}}
                for f in swiggy.location_search(q, lat, lng)[:12]]

    @staticmethod
    def confirm(pick):
        d = swiggy.place_details(pick["place_id"], *INDIA)
        s = swiggy.spot(d["lat"], d["lng"])
        return {**s, "title": d["title"], "address": d["address"], "serviceable": bool(s["city_id"])}

    @staticmethod
    def _nearby(spot, q, suggestion=None):
        """What the app lists after pressing search (the branches that deliver to this spot), or after tapping a dropdown restaurant (suggestion =
        its data); [] when that isn't readable."""
        try:
            return swiggy.search_restaurants(spot, q, suggestion=suggestion)
        except swiggy.SwiggyAppError:
            return []

    @staticmethod
    def similar(spot, q):
        """The restaurants Swiggy lists with a tapped restaurant, in the app's own order: after the tapped brand's branches come the places it shows
        alongside them. Same search the Swiggy tab runs when a dropdown restaurant is tapped; [] when nothing is readable."""
        hints = [h for h in swiggy.suggest(spot, q) if h["res_id"] and (h.get("type") or "RESTAURANT").upper() == "RESTAURANT"]
        meta = hints[0].get("metadata") if hints else None
        return [Swiggy._row(r) for r in Swiggy._nearby(spot, hints[0]["name"] if hints else q, meta)]

    @staticmethod
    def _row(r):
        return {"res_id": r["res_id"], "name": r["name"], "rating": r["rating"], "offers": [], "is_ad": False,
                "distance_km": r["distance_km"], "delivery_time": r["delivery_time"], "area": r["area"],
                "image": r.get("image", ""), "cuisines": r.get("cuisines") or [], "cost_for_two": r.get("cost_for_two", ""),
                "votes": (r.get("ratings") or "").replace(" ratings", "").strip()}

    @staticmethod
    def search(spot, q, kind=None):  # Swiggy lists by one search; the type option is Zomato's
        """Like the customer app: the restaurants its dropdown names for what was typed come first (that is where a restaurant a few km away
        is found), then what pressing search lists. The dropdown carries only a name and rating, so each restaurant it names that the list
        does not hold is looked up once by its own name to get the same card (photo, distance, cuisines) as everything else."""
        listed = Swiggy._nearby(spot, q)
        try:
            hints = [h for h in swiggy.suggest(spot, q) if h["res_id"] and (h.get("type") or "RESTAURANT").upper() == "RESTAURANT"]
        except swiggy.SwiggyAppError:
            hints = []
        cards = {r["res_id"]: r for r in listed}
        looked_up, named = set(), []
        for h in hints[:5]:
            card = cards.get(h["res_id"])
            if not card and h["name"] not in looked_up and len(looked_up) < 3:
                looked_up.add(h["name"])
                # tapping it, as the app does: Swiggy answers with the branch near the spot, which can be a different id than the dropdown's
                tapped = Swiggy._nearby(spot, h["name"], h.get("metadata") or None)
                card = next((r for r in tapped if r["name"].strip().lower() == h["name"].strip().lower()), None)
                cards.update({r["res_id"]: r for r in tapped})
                if card:
                    cards[h["res_id"]] = card
            card = card or cards.get(h["res_id"])
            named.append(Swiggy._row(card) if card else {"res_id": h["res_id"], "name": h["name"], "rating": h["rating"], "offers": [], "is_ad": False,
                                                          "distance_km": None, "delivery_time": h["delivery_time"], "area": h["area"], "votes": h.get("votes", "")})
        if listed or named:
            seen = {r["res_id"] for r in named}
            rows = named + [Swiggy._row(r) for r in listed if r["res_id"] not in seen]
            return q, None, rows[:40]
        rows = [{"res_id": h["res_id"], "name": h["name"], "rating": h["rating"], "offers": [], "is_ad": False, "distance_km": None,
                 "delivery_time": h["delivery_time"], "area": h["area"]} for h in swiggy.suggest(spot, q) if h["res_id"]]
        return q, None, rows

    @staticmethod
    def names(spot, text):
        listed = Swiggy._nearby(spot, text)
        if listed:  # nearest branch first, so "us" is the branch next to the spot, not the chain's default one
            want = set(re.findall(r"[a-z0-9]+", text.lower()))
            listed.sort(key=lambda r: (not want <= set(re.findall(r"[a-z0-9]+", r["name"].lower())),
                                       r["distance_km"] if r["distance_km"] is not None else 1e9))
            return [(r["res_id"], r["name"]) for r in listed]
        return [(h["res_id"], h["name"]) for h in swiggy.suggest(spot, text) if h["res_id"]]

    @staticmethod
    def menu(spot, res_id):
        mn = swiggy.menu(spot, res_id)
        return {**mn, "info": {k: mn.get(k) for k in ("cost_for_two", "area", "address", "lat_lng", "cuisines", "delivery_time", "distance_km", "is_open")}}


MARKETS = {m.code: m for m in (Zomato, Swiggy)}
