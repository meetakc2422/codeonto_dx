"""What a review is about: from its words, plus the local model's tags where a review has them (see topic_sentiments). A review can be in several topics; one with none is "other".
Patterns are lower-case regular expressions that work both in Python and in a database regex match (no \\b or \\w), and
each only matches at the start of a word. Add a word here and the buckets, counts and filter all follow.

A problem word that is denied does not count: "wasn't cold", "no complaints", "never late", "thanda nahi tha". Only words in
DENIABLE can be denied: for the rest a denial is still the topic ("not tasty", "not worth it", "not helpful", "no quality"). The database
regex cannot see that, so the list filter (topic_filter) narrows with the regex first and then checks each review here,
which keeps the list and the counts in agreement."""
import hashlib
import re

from django.db.models import Q

TOPICS = [
    ("food_safety", "Food safety", r"stomach|food poison|vomit|puk(e|ing)|diarrh|hospital|infection|insect|cockroach|hair|worm|fungus|mould|mold|gagg|nause|sick|illness|allerg"
                                   r"|baal |keed(a|e)|kid(a|e) |pet (dard|kharab|kharaab|kharb)|ult(i|ee) |bimar|beemar|bemar"),
    ("cold", "Cold food", r"cold|not hot|wasn.?t hot|not warm|lukewarm|didn.?t heat|not heated|refrigerat|not served hot|thand(a|i|e)"),
    ("freshness", "Freshness", r"stale|rotten|spoil|not fresh|wasn.?t fresh|old (food|chicken|oil|fries|burger|patty|bread|meat)|(tast|look|seem|smell|feel)[a-z]* (like )?old|smell|stink|reheat|left.?over|expired|frozen|gandi"
                               r"|baasi|basi (khana|food|roti|tha|thi|hai)|badbu|sad(a|i|e) hu(a|i|e)"),
    ("taste", "Taste", r"tast|bland|flavo|salty|salt|spic|season|bitter|sour|chemical|masala|sweet|testy|testless|test (nahi|nhi|acha|achha|accha|bekar|bekaar|kharab|ok|nice|good|bad)"
                       r"|swad|swaad|zayka|jayka|namak|teekh|tikh|feeka|fika|phika"),
    ("quality", "Overall quality", r"quality|standard|expectation|disappoint|degrad|dropped|deteriorat|not (the )?same|not like (before|earlier|previous)|used to be|worse|downhill|letdown|let down"
                                   r"|bekar|bekaar|bakwas|bakwaas|ghatiya|faltu"),
    ("cooking", "Cooking and texture", r"undercook|uncook|half.?(fried|cooked|baked)|raw|burn|over.?(fried|cook)|dry|greas|oil|soggy|chewy|hard|stiff|gristl|tough|rubber|not (baked|cooked)|double fried|dripping"
                                       r"|kach(c)?h?a |jal(a|i|e) hu|teliya|(bahut|zyada|jyada) tel|geela|gila "),
    ("items", "Wrong or missing items", r"wrong|missing|missed|not (delivered|received|given|provided|sent|there|put)|didn.?t (give|provide|send|get|receive|add|put)|did not (give|provide|send|add|receive)|did not get (?!cooked|done|fried|heated|baked|warm|hot|cold|crisp|a refund|any refund|my refund|refund|response|reply|call)|no (sauce|ketchup|drink|coke|cutlery|spoon|fork|napkin|mayo|dip|tissue|cheese)|instead of|instead|received (chicken|a |some|fried)|ordered.*(but|and|n) (got|received)|different|add.?on|forgot|only (bun|the)|removed the"
                                        r"|galat|gayab|(nahi|nhi|nahin) (mila|mili|mile|diya|di |bheja|bheji)"),
    ("quantity", "Quantity", r"quantity|quatity|portion|small|tiny|less (chicken|patty|filling|sauce|cheese|quantity)|very less|too less|not enough|barely|skimp|little (chicken|patty|filling)|half (a |of )?(patty|burger)|shrunk"
                             r"|bahut kam|kam (quantity|matra|tha|thi|hai|diya|mila)|matra"),
    ("price", "Price and value", r"pric|expensive|costly|overpriced|worth|waste of money|money|rupee|rupay|rs\.? ?[0-9]|₹|value|paise|paisa|cost"
                                 r"|meh(e)?nga|mah(e)?nga|keemat|kimat|daam"),
    ("packaging", "Packaging", r"packag|packing|box|container|spill|leak|seal|tamper|wrapper|butter paper|plastic|branding|crushed|squash|messy"
                               r"|dabb(a|e)|dibb(a|e)|bikhr|bikhar|phail|fail(a|i) hu"),
    ("service", "Delivery and service", r"delay|late|slow|waiting|took (too )?long|hours|rider|delivery (boy|guy|man|partner|executive)|not on time|support|refund|respond|response|rude|behav|staff|customer (care|service)|executive|helpful|helping|complain|attitude|ignore|chatbot"
                                        r"|der se|deri|badtameez|batameez|bad tameez"),
]
TOPIC_LABELS = {slug: label for slug, label, _ in TOPICS}
_PATTERNS = {slug: r"(^|[^a-z])(" + pat.replace(r"\b", "") + ")" for slug, _, pat in TOPICS}
_COMPILED = {slug: re.compile(p, re.I) for slug, p in _PATTERNS.items()}

# per topic, the words for which "not X" means the problem was not there
DENIABLE = {
    "food_safety": r".",
    "cold": r"cold|thand",
    "freshness": r"stale|rotten|spoil|smell|stink|reheat|left.?over|expired|frozen|gandi|baasi|basi|badbu|sad",
    "quality": r"disappoint|degrad|deteriorat|worse|downhill|letdown|let down|bekar|bekaar|bakwas|bakwaas|ghatiya|faltu",
    "cooking": r"undercook|uncook|half|raw|burn|over|dry|greas|oil|soggy|chewy|hard|stiff|gristl|tough|rubber|dripping|kach|jal|teliya|geela|gila",
    "items": r"wrong|missing|missed|different|forgot|galat|gayab",
    "quantity": r"small|tiny|barely|skimp|shrunk",
    "price": r"expensive|costly|overpriced|meh|mah",
    "packaging": r"spill|leak|tamper|crushed|squash|messy|bikhr|bikhar|phail|fail",
    "service": r"delay|late|slow|waiting|took|hours|rude|complain|attitude|ignore|der se|deri|badtameez|batameez|bad tameez",
}
_DENIABLE = {slug: re.compile(r"(" + pat + ")", re.I) for slug, pat in DENIABLE.items()}

# a denial right before the word, with at most two softeners between: "not cold", "wasn't too cold", "no issue at all with the ..." does
# not count (only words in FILLER may sit between, so "not good taste" still counts as taste)
_NEG = r"(not|no|never|wasn.?t|weren.?t|isn.?t|aren.?t|didn.?t|don.?t|doesn.?t|without|zero|nothing|nahi|nhi|nahin|na)"
_FILLER = r"(very|too|so|that|even|really|at|all|any|a|the|much|bit|single|one|of|in|to|be|been|was|were|felt|feel|tasted|seem(ed)?|ever|bhi|to|toh)"
_BEFORE = re.compile(r"(^|[^a-z'’])" + _NEG + r"(\s+" + _FILLER + r"){0,2}\s+$", re.I)
# Hindi puts the denial after the word: "thanda nahi tha", "late nahi hua"
_AFTER = re.compile(r"^[a-z]*(\s+(bhi|to|toh|tha|thi|the|hai|hua|hui))?\s+(nahi|nhi|nahin)([^a-z]|$)", re.I)


# "not cold" about a drink is a complaint; "never been disappointed so much" is not a denial
_DRINK = re.compile(r"(sprite|coke|pepsi|thums|fanta|limca|soda|drink|beverage|shake|cold coffee|coffee|juice|lassi|mojito|chaas|water|bottle|chilled)", re.I)
_STRONGER = re.compile(r"^[a-z]*\s+(so|this|that) (much|bad|badly)|^[a-z]*\s+(like this|more than|before)", re.I)


def _denied(text: str, m: re.Match, slug: str) -> bool:
    word = m.group(2)
    if slug not in _DENIABLE or not _DENIABLE[slug].match(word):
        return False
    if slug == "cold" and _DRINK.search(text[max(0, m.start(2) - 50):m.end(2) + 30]):
        return False
    if _STRONGER.match(text[m.start(2):m.start(2) + 40]):
        return False
    if re.search(r"(^|[^a-z])" + _NEG + r"([^a-z]|$)", word, re.I):  # the pattern names the denial itself ("not hot", "no sauce")
        return False
    return bool(_BEFORE.search(text[max(0, m.start(2) - 60):m.start(2)]) or _AFTER.match(text[m.start(2):m.start(2) + 40]))


def _touches(text: str, slug: str) -> bool:
    return any(not _denied(text, m, slug) for m in _COMPILED[slug].finditer(text))


def topics_of(text: str) -> list[str]:
    """The topics a review's words touch: [] when none do (the "other" bucket)."""
    text = text or ""
    return [slug for slug in _COMPILED if _touches(text, slug)]


def topic_sentiments(body: str, rating, tags) -> dict[str, bool]:
    """{topic: is it a complaint} for one review; {} = the "other" bucket.

    The keyword rules' topics count as complaints on a 1-2 star review. `tags` (Review.topic_tags), when the local model made
    it from the text as it is now, adds its topics and decides praise or complaint for every topic it names: together they
    find far more than either alone."""
    body = body or ""
    low = rating is not None and rating <= 2
    found = {slug: low for slug in topics_of(body)}
    if tags and isinstance(tags.get("t"), dict) and tags.get("h") == hashlib.md5(body.encode()).hexdigest():
        found.update({slug: v == "negative" for slug, v in tags["t"].items() if slug in TOPIC_LABELS})
    return found


def topic_q(slug: str) -> Q:
    """A database filter that keeps every review of the topic and maybe a few more (it cannot see denials); see topic_filter."""
    if slug == "other":
        return ~Q(body="")
    if slug not in _PATTERNS:
        return Q(pk__in=[])
    return Q(body__iregex=_PATTERNS[slug])


def topic_filter(qs, slug: str):
    """The reviews in qs about this topic ("other" = text but no topic), exactly as topic_sentiments sorts them."""
    if slug not in _PATTERNS and slug != "other":
        return qs.none()
    # prefetch_related(None): the review list pre-loads replies, which .iterator() refuses (and only pk and text are read here)
    narrowed = topic_q(slug) if slug == "other" else topic_q(slug) | Q(topic_tags__t__has_key=slug)
    rows = qs.filter(narrowed).prefetch_related(None).values_list("pk", "body", "rating", "topic_tags").iterator(chunk_size=2000)
    ids = []
    for pk, body, rating, tags in rows:
        found = topic_sentiments(body, rating, tags)
        if (not found) if slug == "other" else (slug in found):
            ids.append(pk)
    return qs.filter(pk__in=ids)
