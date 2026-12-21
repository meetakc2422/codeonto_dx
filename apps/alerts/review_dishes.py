"""Which dishes a low review or a complaint is about, for the daily report. A dish is named only when something says so; when
that is unclear the answer is no dish, so the report never blames the wrong one.

A complaint: the items the platform records on it. A 1-2 star review: the dishes the customer rated 1-2 (Zomato), else the
dishes their words name, else the only dish of the order. What was ordered comes with a Swiggy review; for Zomato it is looked up
in the order history by the review's order number."""

import re

from apps.complaints.models import Complaint
from apps.orders.models import OrderLine
from apps.reviews.models import Review
from apps.reviews.topics import topics_of

VOCAB_DAYS = 90  # dish names are learnt from the brand's own orders and complaints of the last this many days
NOT_FOOD = {"service", "price"}  # a review only about these says nothing against the one dish ordered
# Words that do not tell one dish from another
GENERIC = {"with", "the", "and", "add", "addon", "regular", "large", "small", "medium", "half", "full", "combo", "meal", "box", "food", "extra", "pcs",
           "piece", "pc", "fresh", "classic", "special", "signature", "new", "good", "bad", "hot", "cold", "taste", "serve", "single", "double",
           "side", "dish", "style", "house", "original", "from", "for", "your", "own", "make", "of", "in",
           "spicy", "crispy", "fried", "sweet"}  # these say how it tasted more often than which dish
REASON = re.compile(r"(food|spilled)$", re.I)  # Swiggy writes "Cold food | Dish name"


def key(name: str) -> str:
    return " ".join(name.casefold().split())


def _tidy(name: str) -> str:
    """"1 x Pad Thai (Pad Thai) with Addons: Add Chicken" -> "Pad Thai". A problem with an add-on or side is marked, not put on
    the dish itself."""
    name = " ".join(name.split())
    part = re.match(r"^(?:add-?ons?\b|side-?dish).*? in (?:\d+ x )?(.+)$", name, re.I)
    if part:
        return f"{_tidy(part[1])} (add-on or side)"
    name = re.sub(r"^\d+\s*x\s+", "", name)
    name = re.sub(r"\s+with (addons?:|other side).*$", "", name, flags=re.I)
    same = re.match(r"^(.+?) \((.+)\)$", name)
    return same[1] if same and key(same[1]) == key(same[2]) else name


def _unique(names) -> list[str]:
    seen = {}
    for n in names:
        if n:
            seen.setdefault(key(n), n)
    return list(seen.values())


def complaint_dishes(items: str) -> list[str]:
    parts = [p.strip() for p in (items or "").split(" | ")]
    if len(parts) > 1:
        parts = [p for p in parts if p and not REASON.search(p)]
    return _unique(_tidy(x) for p in parts for x in re.split(r",\s*(?=\d+\s*x )", p))


def _words(text: str) -> list[str]:
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z]+", (text or "").casefold())]


def _ordered(raw: dict) -> list[str]:
    return _unique(_tidy(i.get("name") or "") for i in raw.get("itemsInfo") or [])


def zomato_orders(reviews) -> dict[str, dict[str, int]]:
    """{order number: {dish: quantity}} for the Zomato reviews that carry an order number we hold."""
    ids = {str((r.raw or {}).get("order_id") or "") for r in reviews if r.platform_id == "zomato"} - {"", "0"}
    out = {}
    for order_id, name, n in OrderLine.objects.filter(platform_id="zomato", order_id__in=ids).order_by("id").values_list("order_id", "item_name", "quantity"):
        items = out.setdefault(order_id, {})
        items[_tidy(name)] = items.get(_tidy(name), 0) + n
    return out


def order_of(review, orders: dict) -> tuple[str, str]:
    """(order number, "1 × Dish, 2 × Other") for a review; either is "" when the app did not say and we do not hold it."""
    raw = review.raw or {}
    if review.platform_id == "swiggy" or raw.get("itemsInfo"):
        items = {}
        for i in raw.get("itemsInfo") or []:
            name = _tidy(i.get("name") or "")
            if name:
                items[name] = items.get(name, 0) + int(i.get("quantity") or 1)
        number = str(raw.get("orderID") or "")
    else:
        number = str(raw.get("order_id") or "")
        number = "" if number == "0" else number
        items = orders.get(number) or {}
    return number, ", ".join(f"{n} × {name}" for name, n in items.items())


def _rated(raw: dict) -> list[tuple[str, float]]:
    out = []
    for f in raw.get("dish_feedbacks") or []:
        try:
            out.append((_tidy(f.get("title") or ""), float(f.get("rating"))))
        except (TypeError, ValueError):
            continue
    return [(n, r) for n, r in out if n]


def vocabulary(brand, start, end) -> list[str]:
    """Dish names this brand's customers have ordered or complained about."""
    names = []
    for items in Complaint.objects.filter(outlet__brand=brand, raised_at__gte=start, raised_at__lt=end).values_list("items", flat=True):
        names += complaint_dishes(items)
    for raw in Review.objects.filter(outlet__brand=brand, reviewed_at__gte=start, reviewed_at__lt=end, platform_id__in=("swiggy", "zomato")).values_list("raw", flat=True):
        names += _ordered(raw or {}) + [n for n, _ in _rated(raw or {})]
    return _unique(n for n in names if not n.endswith("(add-on or side)"))


def _named_in_full(text: str, names: list[str]) -> list[str]:
    """The known dishes the text spells out; "Chicken Burger" is not also counted inside "Korean Chicken Burger"."""
    said = f" {' '.join(_words(text))} "
    found = {}
    for n in names:
        words = _words(re.sub(r"\(.*?\)", "", n))
        phrase = " ".join(words)
        if len(phrase) >= 4 and any(w not in GENERIC for w in words) and f" {phrase} " in said:
            found[n] = phrase
    return [n for n, p in found.items() if not any(p != q and f" {p} " in f" {q} " for q in found.values())]


def _named_from_order(text: str, ordered: list[str]) -> list[str]:
    """The ordered dishes a word of the text points to. A word shared by two of them ("chicken") points to neither."""
    said = set(_words(text)) - GENERIC
    words = {n: set(_words(n)) - GENERIC for n in ordered}
    return [n for n in ordered if any(w in said and len(w) > 2 and sum(w in other for other in words.values()) == 1 for w in words[n])]


def review_dishes(review, names: list[str], orders: dict | None = None) -> tuple[list[str], list[str]]:
    """(dishes the review is about, everything ordered). The first is empty when it is unclear."""
    raw, body = review.raw or {}, review.body or ""
    ordered = _ordered(raw) or list((orders or {}).get(str(raw.get("order_id") or ""), []))
    rated = [n for n, r in _rated(raw) if r <= 2]
    if rated:
        return _unique(rated), ordered
    named = _named_from_order(body, ordered) if ordered else []
    named = named or _named_in_full(body, ordered or names)
    if named:
        return named, ordered
    topics = set(topics_of(body))
    if len(ordered) == 1 and not (topics and topics <= NOT_FOOD):
        return ordered, ordered
    return [], ordered
