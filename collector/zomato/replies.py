"""Zomato review replies: posts what people queued with Send to Zomato, and writes the automatic replies for outlets staff switched on.

Each run:
  1. posts every reply a person queued with "Send to Zomato" (review_replies.status = 'approved'), for any mapped outlet;
  2. for outlets that staff gave an active AI row in `reply_service` (the Reply service page, by Zomato res ID), writes a reply with
     Gemini for each new unreplied review and posts it, skipping risky reviews (food safety, refunds, legal) when the row says to
     hold them for a person. An outlet with no row never gets an automatic reply.
Posting is POST merchant-gw/web/reviews/post/reply with the account's stored merchant login. Safe to run often: a review gets
one reply, a failed one is retried only after a pause, and per-run, per-day and Gemini caps apply.
It also runs straight after every Zomato reviews fetch that found new reviews (ZOMATO_REPLY_AFTER_FETCH=0 turns that off), and
only one replies run works at a time: a run that starts while another is going leaves the work to it.

    python run.py zomato replies --every 15     # posts what people queued within 15 minutes
"""

import json
import random
import re
import time

from core import config as cfg, db, logins
from core.common import PROJECT_DIR, ConfigError, log, require_env

from .outlets import _cookies

ZOMATO_API = cfg.text("ZOMATO_API_BASE", "https://api.zomato.com/merchant-gw/web")
REPLY_URL = cfg.text("ZOMATO_REPLY_URL", f"{ZOMATO_API}/reviews/post/reply")
CSRF_URL = cfg.text("ZOMATO_CSRF_URL", "https://api.zomato.com/merchant-gw/set-csrf")
ZOMATO_ORIGIN = cfg.text("ZOMATO_ORIGIN", "https://www.zomato.com")
GEMINI_MODEL = cfg.text("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_PER_RUN = cfg.integer("REPLY_MAX_PER_RUN", 40)           # replies posted in one run, all outlets together
PACE_SEC = cfg.integer("REPLY_PACE_SEC", 15)                 # between posts, to stay under Zomato's rate limits
GEMINI_MAX_PER_DAY = cfg.integer("GEMINI_MAX_CALLS_PER_DAY", 700)  # all outlets together: about 1 a day per outlet at 700 outlets
GEMINI_PACE_SEC = float(cfg.text("GEMINI_MIN_SECONDS_BETWEEN_CALLS", "4"))
MAX_REVIEW_AGE_DAYS = cfg.integer("REPLY_MAX_REVIEW_AGE_DAYS", 3)  # older unreplied reviews are left for a person
RETRY_AFTER_HOURS = cfg.integer("REPLY_RETRY_AFTER_HOURS", 6)      # a failed reply is tried again after this long

# reviews an automatic reply must never answer when the row says to hold risky ones
RISKY = re.compile(r"stomach|food poison|vomit|puk(e|ing)|diarrh|hospital|infection|insect|cockroach|hair|worm|fungus|mould|mold|"
                   r"allerg|sick|refund|money back|legal|lawyer|consumer court|fssai|police|complain(t)? to", re.I)
TRANSIT = re.compile(r"(^|[^a-z])(late|delay|cold|took too long|spill|leak|damaged|crushed|squashed|messy|rider|delivery (boy|guy|partner|person)|"
                     r"rough handling|tampered|box (open|damaged))", re.I)  # whole words only: "plates" is not "late"
# the food itself was criticised: then the delivery line is never offered, even if the order was also late or cold
# the customer says it costs too much: the reply stands by the price instead of apologising for it
PRICE = re.compile(r"(^|[^a-z])(price|pricey|cost|costly|expensive|overpriced|over priced|rip ?off|loot|value for money|vfm|bill|charg)", re.I)
PRICE_ANGLES = [  # one per reply, so price replies don't all say the same thing
    "mention that you never cut corners on what goes into the food",
    "say you hope the food itself makes it feel worth it next time",
    "say quality and portions are what the price stands for",
    "say you would love for them to try a few more dishes and judge again",
    "simply note their view on the price and say the team takes pride in every plate",
]
FOOD_FAULT = re.compile(r"(^|[^a-z])(tast|fresh|stale|missing|wrong|quantity|portion|size|raw|oily|burnt|bland|salty|undercook|overcook|smell|rotten)", re.I)
# model replies: each prompt shows a random few, so the AI copies the quality and plain manner, never one fixed wording.
# These are what a good manager writes: thank them, answer what they wrote in plain words, close simply.
HAPPY_EXAMPLES = [
    ('5 stars, "Superb biryani"', "Hi Rahul, thank you for taking the time to write. Good to know the biryani was to your liking, and we will share your words with the kitchen team. We hope to serve you again soon."),
    ('5 stars, "Loved the hazelnut latte and Priya was so sweet"', "Meera, thank you so much. We will pass your kind words on to Priya, and it is good to know the hazelnut latte was to your liking as well. Do come by again whenever you are nearby."),
    ('5 stars, "The croissants are so flaky, and the cold brew is perfect"', "Thanks a lot, Kabir. Our bakers will be happy to hear what you said about the croissants, and we are glad the cold brew was just right for you. We look forward to seeing you again."),
    ('5 stars, "Lovely evening, great music and food"', "Dear Anjali, thank you for the lovely review. We are happy the food and the evening went well for you, and we appreciate you taking a moment to tell us. Hope to have you back soon."),
    ('5 stars, "Hot and well packed" (delivery)', "Thank you, Varun. Arriving hot and well packed is exactly how every order should reach you, and we are glad this one did. We hope you enjoy your next order from us just as much."),
    ('5 stars, "Good"', "Thank you, Neha, for the kind rating and review. We are glad you had a good experience with us, and our team would be happy to serve you again soon."),
    ('5 stars, "Deepak at the counter was very helpful"', "Hi Tanya, thank you for taking the time to write. We will make sure Deepak gets your message, as helpful service is what we want every guest to have. We hope to see you again."),
    ('4 stars, "Nice place but the AC was too cold"', "Sana, thank you for the review. We are happy you liked the place, and we have passed your point about the AC on to the team so that your next visit is more comfortable."),
    ('5 stars, no text', "Thank you for the five-star rating, Harsh. We are glad you had a good experience with us, and our team looks forward to serving you again soon."),
    ('5 stars, "Best dosa in the area, will come again"', "Thank you, Lakshmi. That is a lovely thing to read about our dosa, and we will share it with the kitchen. We will be happy to see you again whenever you are in the area."),
    ('5 stars, "Quick delivery and the paneer tikka was great" (delivery)', "Hi Mohit, thank you for the review. Good to know the paneer tikka was a hit and that the order reached you quickly. We look forward to your next order."),
]
SORRY_EXAMPLES = [
    ('2 stars, "Paneer was rubbery and the gravy too salty"', "Hi Anil, we are sorry about the paneer and the gravy. That is not how the dish should taste, and the kitchen has been told about it. We hope you will give us another chance to serve you better."),
    ('1 star, "Hummus quantity was so less" (delivery)', "Akansha, we are sorry the hummus portion was so small, and we understand the disappointment. We have shared this with the kitchen, and we hope your next order makes up for it."),
    ('3 stars, "Food was average"', "Dear Ishika, thank you for the honest review, and we are sorry the food did not live up to your expectations. We have shared your feedback with the kitchen and would be glad to serve you a better meal next time."),
    ('1 star, "the cake was hard and stale" (delivery)', "Hi Rishi, we are really sorry about the cake. It should reach you soft and fresh, and we are checking with the kitchen how this happened. We hope you will give us another try."),
    ('3 stars, no text', "Thank you for the rating, Pooja. If anything could have been better during your visit, we would really like to know, and we hope to give you a better experience next time."),
    ('2 stars, "Waited 40 minutes for our food"', "Dear Arjun, we are sorry for the long wait. That is not the pace we want for any table, and we have shared it with the floor team. We hope your next visit is a quicker and better one."),
    ('3 stars, "Fries were soggy"', "Thanks for telling us, Ritu, and sorry about the fries. They should be crisp every time, and the kitchen will look into this. We hope to make it up to you on your next order."),
]
# how the reply ends, one picked per reply in code, so they don't all end "we hope to see you again soon"
CLOSINGS = {
    "dine": ["end with a short invitation in your own words, such as asking them to come by again",
             "end by saying the team looks forward to their next visit", "end by saying you hope to serve them again"],
    "delivery": ["end by hoping they order again, in your own words", "end by saying you look forward to their next order",
                 "end by hoping their next order is just as good"],
}
# opening shapes, one picked per reply in code, so replies don't all begin "Thank you, X. We are glad"
OPENING_STYLES = [
    'Begin with "Hi {name}," and go straight to what they wrote',
    'Begin with "Dear {name}, thank you"',
    'Begin with "Thanks a lot, {name}." or "Thank you, {name}."',
    'Begin with "{name}," and go straight to what they wrote',
]
STILTED = re.compile(r"\b(knowing|hearing|learning|reading|seeing)\b (that|you|about|the|how)\b|encourag|motivat|heartening|"
                     r"\bfeedback on\b|\bwriting in\b|short review|brief review|fresh (each|every) day|signature|"
                     r"to your door|are what we aim|are things we are sorry|"
                     r"(brings?|gives?|provides?) (joy|encouragement|happiness)", re.I)
# titles people put before their name on Zomato: the reply uses the name after it, or none
_TITLES = {"dr", "capt", "captain", "mr", "mrs", "ms", "miss", "er", "prof", "col", "maj", "major", "sir", "adv", "ca", "shri", "smt", "lt", "gen"}
# a name someone types as a handle ("user_218144442", "foodie99") is not used: the reply opens without a name
_HANDLE = re.compile(r"\d|_|@|^(guest|anonymous|customer|user|zomato)$", re.I)


def first_name(raw: str) -> str:
    """The customer's first name as a person would write it, or "" when what they typed is a handle or only a title."""
    words = [w.strip(".,") for w in re.split(r"[\s.]+", raw or "")]  # "Amit.training" -> Amit
    while words and words[0].lower() in _TITLES:
        words = words[1:]
    first = words[0] if words else ""
    if len(first) < 2 or _HANDLE.search(first):
        return ""
    return first.capitalize() if first.islower() or first.isupper() else first


BANNED = ("wonderful to hear, so happy to read, made our day, always striving to improve, "
          "is important to us, thank you for sharing your thoughts, always looking to, breaks the heart, with precision, flavor-packed, "
          "flavour-packed, piping-hot, piping hot, welcome you back, very soon, culinary crew, missed the mark, hits the spot, "
          "letting us know about this, this delivery order, this delivery experience, this dine-in experience, notes your feedback, "
          "accept completely, shortcomings, rest of your week, restful week, week ahead, evening ahead, to juicy perfection, from scratch, "
          "for praising, thank you for choosing us, for thanking us, our team will be pleased to hear it, "
          "it is wonderful, worked out for you, good service like, this is not the experience, passed this on to the kitchen and service team, "
          "inconvenience, exceptional, thrilled, delighted, truly appreciate, we value your feedback, your next delivery order, chuffed, mad, we love that you, smiling, made our day, over the moon, hit the spot, hit home, so nice that, "
          "thanks for noting, thank you for noting, we note your, means a lot to our team, stood out for you, hit the mark, take note of, means a great deal, work hard to keep, standards high, stood out, at our tables")
BANNED_RX = re.compile(r"\b(" + "|".join(re.escape(p.strip()) for p in BANNED.split(",")) + r")\b", re.I)  # whole words: "mad" is not "made"
# three or more things listed back ("the food, the service and the smoothie"): the reply should pick one or two
LIST3 = re.compile(r"\b[\w'-]+(?: [\w'-]+){0,3}, (?:and )?[\w'-]+(?: [\w'-]+){0,3},? and\b", re.I)


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


def is_risky(text: str | None) -> bool:
    return bool(RISKY.search(text or ""))


VERDICTS_FILE = PROJECT_DIR / "logs" / "risky_review_verdicts.json"
VERDICTS_KEEP = 3000
SERIOUS_PROMPT = """You check restaurant reviews before an automatic reply is posted. A word in this review matched a list of risky words
(illness, foreign objects, refunds, legal action), but words can be used loosely: "tastes like hospital food" only means bland food.

Answer SERIOUS if the customer says or suggests any of these really happened or is wanted:
- someone fell ill, had a stomach upset, vomited, had an allergic reaction or needed a doctor or hospital;
- something was found in the food (hair, insect, plastic, glass...), or it was stale, rotten, spoiled or unsafe to eat;
- they want a refund or their money back;
- they mention legal action, a lawyer, consumer court, FSSAI, the police or a formal complaint.
Answer OK if it is only about taste, quality, price, portion, delivery or service, with the risky word used loosely.
If you are not sure, answer SERIOUS.

Review ({stars} stars): {body}

Answer with one word: SERIOUS or OK."""


def _load_verdicts() -> dict:
    try:
        return json.loads(VERDICTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_verdicts(verdicts: dict) -> None:
    VERDICTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    keep = dict(list(verdicts.items())[-VERDICTS_KEEP:])
    VERDICTS_FILE.write_text(json.dumps(keep), encoding="utf-8")


def needs_person(review: dict, verdicts: dict) -> bool:
    """A review that must be left for a person. Only reviews with a risky word are asked about: Gemini reads it and says whether
    it is really about illness, something in the food, a refund or legal action, or only uses the word loosely ("like hospital
    food"). Its answer is remembered per review, so a held review is not asked about again every run. No clear answer: held
    (and asked again next run). Raises GeminiStop like the reply call."""
    if not is_risky(review.get("body")):
        return False
    key = str(review["external_review_id"])
    if key in verdicts:
        return verdicts[key] == "serious"
    stars = f"{float(review['rating']):g}" if review.get("rating") is not None else "no"
    answer = (_gemini_raw(SERIOUS_PROMPT.format(stars=stars, body=review["body"].strip()), temperature=0, max_tokens=256) or "").strip().upper()
    if answer.startswith("OK"):
        verdicts[key] = "ok"
    elif answer.startswith("SERIOUS"):
        verdicts[key] = "serious"
    else:
        log.warning("zomato replies: review %s has a risky word and Gemini gave no clear answer (%r): held for now", key, answer[:40])
        return True
    _save_verdicts(verdicts)
    return verdicts[key] == "serious"


def is_dine_in(order_id) -> bool:
    return order_id is None or str(order_id).strip().lower() in ("", "0", "none", "dine in")


def build_prompt(review: dict, instructions: str, recent: str) -> str:
    name = first_name(review.get("author_name") or "")
    dine = is_dine_in(review.get("order_id"))
    shown = random.sample(HAPPY_EXAMPLES, 4) + random.sample(SORRY_EXAMPLES, 3)
    random.shuffle(shown)
    examples = "\n".join(f"{r} -> {reply}" for r, reply in shown)
    closing = random.choice(CLOSINGS["dine" if dine else "delivery"])
    greet = (random.choice(OPENING_STYLES).format(name=name) + ", and use the name only once" if name
             else "Their name is not known: use no name and no greeting like \"Dear customer\"")
    price = ""
    if PRICE.search(review.get("body") or ""):
        price = ("\n- They comment on the PRICE or value. Do NOT apologise for the prices, do NOT agree they are high, a ripoff or "
                 "not worth it, and do NOT say anyone is checking the prices. Stand by the price, politely and confidently, never "
                 f"defensive or sarcastic. For the price, {random.choice(PRICE_ANGLES)}, in one sentence of your own words, and thank them for the feedback in the other. "
                 "If they liked something, say so first. If they ALSO raise a separate problem (taste, cold food, staff, a missing "
                 "item), say sorry for that one only. Never invent a dish.")
    transit = ""
    if not dine and TRANSIT.search(review.get("body") or "") and not FOOD_FAULT.search(review.get("body") or ""):
        transit = ("\n- The review mentions delivery trouble. ONLY IF the problem is the journey itself (late arrival, spilled or leaking, "
                   "cold on arrival, rough handling) and NOT the taste, freshness, missing or wrong items, or the restaurant not "
                   "responding, you may add that the kitchen packs every order securely and transit is handled by Zomato's delivery "
                   "partners. Otherwise do not mention delivery partners.")
    place = ("\n- This was a DELIVERY order: never mention a table, the dining room, visiting, walking in or hosting them."
             if not dine else "")
    no_text = ""
    if not (review.get("body") or "").strip():
        stars = float(review.get("rating") or 0)
        no_text = ("\n- THIS REVIEW HAS NO TEXT, only a star rating. You know nothing about their order or visit, so never mention "
                   "the food, a dish, the delivery, the service, the staff, a wait or any problem, and never say sorry for something "
                   "specific or that you will check what went wrong. "
                   + ("Thank them for the rating and say you hope to serve them again." if stars >= 4 else
                      "Thank them for the rating, say plainly that you would like to know what could have been better, and that you "
                      "hope to give them a better experience next time.")
                   + " This rule comes before every rule below.")
    extra = f"\nExtra rules from the restaurant (follow them exactly):\n{instructions.strip()}\n" if instructions.strip() else ""
    return f"""You are the manager of this restaurant, replying on Zomato to a customer's review of a {'dine-in visit' if dine else 'delivery order'}.
Write the way the replies below are written: plain, warm, polite Indian English, as a real manager would type it. Simple words,
natural sentences. Thanking them plainly ("Thank you, Gaurav." / "Thanks a lot.") is good. Do not copy any sentence from the examples.

Examples:
{examples}

How to reply:{no_text}
- If they raise ANY problem (even with 4 or 5 stars): say sorry for that exact problem in plain words, then say it has been shared
  with the team or kitchen, or that you hope they give you another chance. No arguing or excuses. If they accuse the staff or the
  restaurant (rudeness, favouritism, not responding), do not say it happened: say sorry they had that experience.
- If they only praise: thank them and respond to ONE thing they mentioned (two at most). Never list everything they wrote. If they name someone who served them, say you
  will pass it on to that person. No apology.
- {greet}.
- {closing}. Never say "send another order to your door" or "host you".
- Never name the restaurant (customers often misspell it). Do not start the second sentence with "We are glad" if a recent reply does.
- 3 sentences, 30-50 words: as full as the examples, even for a one-word review. Only what they wrote: never invent dishes, people or details, and never state how the food is
  made or served (not "brewed fresh each day", "made from scratch", "our signature"). Speak as "we", never "I".
- Never write fancy or roundabout lines such as "knowing that ... brings encouragement" or "hearing that ... is heartening";
  no exclamation marks, no slang, no jokes, never describe how anyone feels ("Akshay will be smiling").
- Never offer refunds, discounts or compensation, never ask them to contact you (unless the extra rules give a number), never
  promise a specific change, and no wishes for their day or week. Do not add a sign-off or team name; it is added separately.
- Avoid these phrases: {BANNED}.{place}{transit}{price}
{extra}
Replies we already posted recently (do not start yours the same way):
{recent or "(none)"}

---
Rating: {review.get('rating')} / 5
Customer name: {name or "(not given)"}
Review: "{review.get('body') or '[No review text provided]'}"
---
Reply:"""


def tidy(text: str) -> str:
    """One line, no exclamation marks, and a lower-case word after the greeting ("Hello Deeksha, We are" -> "we are")."""
    text = re.sub(r"\s*\n+\s*", " ", text.strip())
    text = re.sub(r"\s*!+", ".", text)  # no exclamation marks: they read as chatty in a restaurant's reply
    return re.sub(r"^((?:(?:Hi|Hello|Dear|Thank you,?) )?[^,.!?]{1,40}, )(We|Our|Thank|Thanks|It|This|Sorry|Providing|Good|Great|Your|The|Please|Lovely|Nice|Glad|So|That|Sorry|Appreciating|Knowing|Hearing|Stepping|Reading)\b",
                  lambda m: m.group(1) + m.group(2).lower(), text)


def copies_example(text: str) -> bool:
    """True when the reply lifts 9 words in a row from one of the example replies (names aside)."""
    words = lambda t: re.findall(r"[a-z']+", t.lower())
    grams = lambda w: {" ".join(w[i:i + 9]) for i in range(len(w) - 8)}
    mine = grams(words(text))
    return any(mine & grams(words(reply)) for _, reply in HAPPY_EXAMPLES + SORRY_EXAMPLES)


def valid_reply(text: str) -> bool:
    """Complete, the right length, at most 3 sentence ends (a name like "Arjun M." has one), and none of the banned stock phrases."""
    words = len(text.split())
    sentences = len(re.findall(r"[.!?]+(\s|$)", text))
    return bool(text) and text[-1] in ".!?" and 22 <= words <= 80 and sentences <= 3 and not BANNED_RX.search(text) and not STILTED.search(text) and not copies_example(text) and not LIST3.search(text)


_last_gemini = 0.0


class GeminiStop(Exception):
    """Quota, credits or the daily cap: stop the whole run."""


def repeated_phrase(text: str, recent: str, among: int = 10, seen_in: int = 2) -> str:
    """A 4-word phrase of text that already appears in seen_in or more of the last `among` replies, or "" if there is none."""
    words = lambda t: re.findall(r"[a-z']+", t.lower())
    grams = lambda w: {" ".join(w[i:i + 4]) for i in range(len(w) - 3)}
    past = [grams(words(line)) for line in recent.splitlines() if line.strip()][:among]
    for g in sorted(grams(words(text)), key=lambda g: -len(g)):
        if sum(g in p for p in past) >= seen_in:
            return g
    return ""


def gemini(prompt: str, recent: str = "") -> str | None:
    """A reply from Gemini. Asks again if Gemini is busy, the reply breaks the rules, or it reuses a phrase recent replies already
    share (at most 3 calls). None = this review failed (it is tried again next run); raises GeminiStop when no more calls should be made."""
    text, failures = None, 0
    for _ in range(3):
        draft = _gemini_once(prompt)
        if not draft:
            failures += 1
            if failures == 2:
                break
            continue
        text = draft
        same = repeated_phrase(draft, recent)
        if not same:
            return draft
        prompt += f'\n\nYour draft used "{same}", which recent replies already say. Write the reply again with different wording and a different shape.'
    return text  # the last good draft, even if it still repeats a phrase


def _gemini_once(prompt: str) -> str | None:
    text = _gemini_raw(prompt)
    if text is None:
        return None
    text = tidy(text)
    return text if valid_reply(text) else None


def _gemini_raw(prompt: str, temperature: float = 0.9, max_tokens: int = 1024) -> str | None:
    """Gemini's answer as it came, or None. Raises GeminiStop when Gemini refuses (no key, quota, rate limit)."""
    import requests

    global _last_gemini
    key = cfg.text("GEMINI_API_KEY", "")
    if not key:
        raise GeminiStop("GEMINI_API_KEY is not set in the collector's .env")
    wait = GEMINI_PACE_SEC - (time.time() - _last_gemini)
    if wait > 0:
        time.sleep(wait)
    _last_gemini = time.time()
    try:
        resp = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent", params={"key": key},
                             json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": temperature, "topP": 0.95, "maxOutputTokens": max_tokens}},
                             timeout=40)
    except Exception as e:  # noqa: BLE001
        log.warning("zomato replies: Gemini unreachable: %s", re.sub(r"key=[^&\s)'\"]+", "key=…", str(e)))  # never the key in the log
        return None
    if resp.status_code in (401, 403, 429) or "quota" in resp.text[:300].lower():
        raise GeminiStop(f"Gemini refused ({resp.status_code}): {resp.text[:160]}")
    if resp.status_code != 200:
        log.warning("zomato replies: Gemini answered %s", resp.status_code)
        return None
    try:
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:  # noqa: BLE001
        return None


LOW_RATING = 3  # a rating up to this gets the outlet's contact line (its call to action), when it has one


def with_contact(text: str, rating, contact: str) -> str:
    """The reply with the outlet's contact line under it for a rating of 3 or below; unchanged for better ratings, no rating, or no line."""
    contact = " ".join((contact or "").split())
    try:
        low = rating is not None and float(rating) <= LOW_RATING
    except (TypeError, ValueError):
        low = False
    return f"{text}\n\n{contact}" if contact and low else text


def with_sign_off(text: str, sign_off: str, brand: str) -> str:
    """The reply with the outlet's sign-off on its own lines ({brand} = the brand name); Zomato keeps line breaks."""
    sign_off = sign_off.replace("{brand}", (brand or "").strip()).strip()
    return f"{text}\n\n{sign_off}" if sign_off else text


def _session(cookies: dict):
    """A requests session carrying the account's merchant login, with a fresh CSRF token from Zomato's gateway."""
    import requests

    s = requests.Session()
    for k, v in cookies.items():
        s.cookies.set(str(k), str(v), domain=".zomato.com")
    s.headers.update({
        "accept": "application/json, text/plain, */*", "content-type": "application/json", "origin": ZOMATO_ORIGIN, "referer": ZOMATO_ORIGIN + "/",
        "user-agent": cfg.user_agent(), "x-client-id": cfg.text("ZOMATO_CLIENT_ID", "zomato_web_merchant"),
        "x-zomato-app-version": cfg.text("ZOMATO_APP_VERSION", "2"), "x-zomato-source-identifier": cfg.text("ZOMATO_SOURCE_ID", "merchant-dashboard"),
        "x-zomato-csrft": cookies.get("csrf", ""), "x-zomato-mx-csrf-token": cookies.get("__Host-zmxcsrft", ""),
    })
    try:
        r = s.post(CSRF_URL, json={}, timeout=10)
        token = r.json().get("csrf") if r.ok else None
        if token:
            s.headers["x-zomato-csrft"] = s.headers["x-zomato-mx-csrf-token"] = token
    except Exception:  # noqa: BLE001  the stored tokens may still work
        pass
    return s


def post_reply(session, res_id: str, review_id: str, text: str) -> tuple[bool, str]:
    """(posted, error). 401/403 raises PermissionError: the login is dead, so every other post this run would fail too."""
    try:
        resp = session.post(REPLY_URL, json={"comment": text, "res_id": str(res_id), "review_id": str(review_id)}, timeout=cfg.http_timeout())
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {str(e)[:150]}"
    if resp.status_code in (401, 403):
        raise PermissionError("Zomato session expired; refresh it on the Sessions page")
    if resp.status_code == 200:
        return True, ""
    return False, f"Zomato answered {resp.status_code}: {resp.text[:160]}"


def _rule_for(rules: list[dict], res_id) -> dict | None:
    """The outlet's row, by Zomato res ID. No row = no replies."""
    return next((r for r in rules if r["res_id"] == str(res_id)), None)


def _mark(cur, reply_id: int, review_id: int, ok: bool, error: str) -> None:
    if ok:
        cur.execute("UPDATE review_replies SET status = 'published', published_at = now(), error = '' WHERE id = %s", (reply_id,))
        cur.execute("UPDATE reviews SET reply_status = 'replied', updated_at = now() WHERE id = %s", (review_id,))
    else:
        cur.execute("UPDATE review_replies SET status = 'failed', error = %s WHERE id = %s", (error[:500], reply_id))


LOCK_KEY = 7301  # Postgres advisory lock: one replies run at a time, across every process and machine


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    """Runs only if no other replies run is going (the 15-minute job and the run after a reviews fetch can meet); two at once
    could both pick the same new review and reply to it twice."""
    import psycopg

    try:
        url = config("")["CODEONTO_DATABASE_URL"]
    except ConfigError as e:
        log.error("zomato replies: %s", e)
        return False
    with psycopg.connect(url, autocommit=True) as lock:
        if not lock.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
            log.info("zomato replies: another replies run is going; leaving it to that one")
            return True
        try:
            return _run(accounts)
        finally:
            lock.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))


def _run(accounts: list[str]) -> bool:
    with db.transaction() as cur:
        cur.execute("SELECT id, res_id, mode, hold_risky, instructions, max_per_day, sign_off, low_rating_contact FROM reply_service WHERE is_active AND platform = 'zomato'")
        rules = cur.fetchall()
        cur.execute("SELECT count(*) AS n FROM review_replies rp JOIN reviews r ON r.id = rp.review_id WHERE rp.status = 'approved' AND r.platform = 'zomato'")
        waiting = cur.fetchone()["n"]
        if not rules and not waiting:
            log.info("zomato replies: no queued replies and no outlet in automatic mode: nothing to do")
            return True
        accs = {a: db.get_account(cur, "zomato", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, z.account_id, b.client_id, b.name AS brand
                       FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id JOIN brands b ON b.id = bo.brand_id
                       WHERE bo.is_active AND z.is_active""")
        stores = {s["outlet_id"]: s for s in logins.keep_mine(cur, "zomato", accs.values(), cur.fetchall(), "zomato replies")}
    if not stores:
        log.info("zomato replies: no Zomato outlets are mapped yet")
        return True
    by_id = {a["id"]: a for a in accs.values()}
    default = next(iter(by_id))
    sessions: dict[int, object] = {}
    posted = failed = 0
    dead: set[int] = set()

    def send(reply_id, review_id, store, ext_review_id, text) -> bool:
        """Post one reply. Each database write commits on its own, so a crash can never lose the record of a reply that
        was posted: it is marked 'sending' first, and a reply stuck in that state is never posted a second time."""
        nonlocal posted, failed
        acc = store["account_id"] if store["account_id"] in by_id else default
        if acc in dead:
            return False
        with db.transaction() as cur:
            cur.execute("UPDATE review_replies SET status = 'failed', error = 'sending (if this stays, check Zomato for the reply)' WHERE id = %s", (reply_id,))
        try:
            if acc not in sessions:
                sessions[acc] = _session(_cookies(db.load_credentials(by_id[acc])))
            ok, err = post_reply(sessions[acc], store["res_id"], ext_review_id, text)
        except PermissionError as e:
            dead.add(acc)
            with db.transaction() as cur:
                cur.execute("UPDATE review_replies SET status = 'approved', error = '' WHERE id = %s", (reply_id,))  # not sent: try again after the login is fixed
            db.mark_session_expired(acc, f"zomato replies: {e}")
            log.error("zomato replies: login %s refused: %s", by_id[acc]["label"], e)
            return False
        with db.transaction() as cur:
            _mark(cur, reply_id, review_id, ok, err)
        posted, failed = posted + ok, failed + (not ok)
        log.info("zomato replies: review %s %s%s", ext_review_id, "posted" if ok else "failed", f": {err}" if err else "")
        time.sleep(PACE_SEC)
        return ok

    # 1. replies a person queued with Send to Zomato, for any mapped outlet
    with db.transaction() as cur:
        cur.execute("""SELECT rp.id, rp.body, r.id AS review_id, r.external_review_id, r.outlet_id
                       FROM review_replies rp JOIN reviews r ON r.id = rp.review_id
                       WHERE rp.status = 'approved' AND r.platform = 'zomato' ORDER BY rp.created_at LIMIT %s""",
                    (MAX_PER_RUN,))
        queued = cur.fetchall()
    for q in queued:
        if posted + failed >= MAX_PER_RUN:
            break
        store = stores.get(q["outlet_id"])
        if not store:  # not a mapped Zomato outlet: leave the reply queued
            continue
        send(q["id"], q["review_id"], store, q["external_review_id"], q["body"])

    # 2. automatic replies, only for outlets in AI mode
    ai_outlets = [oid for oid, s in stores.items() if (_rule_for(rules, s["res_id"]) or {}).get("mode") == "ai"]
    gemini_stopped = False
    verdicts = _load_verdicts()  # reviews with a risky word Gemini already judged: serious (held) or not
    for oid in ai_outlets:
        if posted + failed >= MAX_PER_RUN or gemini_stopped:
            break
        store = stores[oid]
        rule = _rule_for(rules, store["res_id"])
        with db.transaction() as cur:
            cur.execute("SELECT count(*) AS n FROM review_replies rp JOIN reviews r ON r.id = rp.review_id WHERE r.outlet_id = %s AND rp.source = 'ai' "
                        "AND rp.created_at > date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'", (oid,))
            done_today = cur.fetchone()["n"]
            cur.execute("SELECT count(*) AS n FROM review_replies WHERE source = 'ai' AND created_at > date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'")
            gemini_today = cur.fetchone()["n"]
            room = min(rule["max_per_day"] - done_today, GEMINI_MAX_PER_DAY - gemini_today, MAX_PER_RUN - posted - failed)
            if room <= 0:
                continue
            cur.execute("""SELECT r.id, r.external_review_id, r.author_name, r.rating, r.body, r.raw->>'order_id' AS order_id FROM reviews r
                           WHERE r.outlet_id = %s AND r.platform = 'zomato' AND r.reply_status = 'pending'
                             AND r.reviewed_at > now() - make_interval(days => %s)
                             AND NOT EXISTS (SELECT 1 FROM review_replies x WHERE x.review_id = r.id AND (x.status IN ('approved', 'published')
                                             OR (x.status = 'failed' AND x.created_at > now() - make_interval(hours => %s))))
                           ORDER BY r.reviewed_at LIMIT %s""", (oid, MAX_REVIEW_AGE_DAYS, RETRY_AFTER_HOURS, room))
            reviews = cur.fetchall()
            cur.execute("""SELECT rp.body FROM review_replies rp JOIN reviews r ON r.id = rp.review_id JOIN brand_outlets bo ON bo.id = r.outlet_id
                           JOIN brands b ON b.id = bo.brand_id WHERE rp.source = 'ai' AND b.client_id = %s ORDER BY rp.created_at DESC LIMIT 30""",
                        (store["client_id"],))
            recent = "\n".join(f"- {x['body']}" for x in cur.fetchall())
        for rv in reviews:
            try:
                if rule["hold_risky"] and needs_person(rv, verdicts):
                    log.info("zomato replies: review %s held for a person (illness, something in the food, a refund or legal action)", rv["external_review_id"])
                    continue
                if rule["hold_risky"] and is_risky(rv["body"]):
                    log.info("zomato replies: review %s has a risky word, but Gemini read it as not serious: replying", rv["external_review_id"])
                text = gemini(build_prompt(rv, rule["instructions"], recent), recent)
            except GeminiStop as e:
                log.error("zomato replies: stopping automatic replies: %s", e)
                gemini_stopped = True
                break
            if not text:
                continue
            body = with_sign_off(with_contact(text, rv.get("rating"), rule.get("low_rating_contact") or ""), rule.get("sign_off") or "", store["brand"])
            with db.transaction() as cur:
                cur.execute("INSERT INTO review_replies (review_id, body, source, status, error, created_at) VALUES (%s, %s, 'ai', 'approved', '', now()) RETURNING id",
                            (rv["id"], body))
                reply_id = cur.fetchone()["id"]
            if send(reply_id, rv["id"], store, rv["external_review_id"], body):
                recent = f"- {text}\n{recent}"
            if posted + failed >= MAX_PER_RUN:
                break
    log.info("zomato replies: %s posted, %s failed", posted, failed)
    return failed == 0
