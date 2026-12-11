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

from core import config as cfg, db
from core.common import ConfigError, log, require_env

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
PRICE = re.compile(r"(^|[^a-z])(price|pricey|cost|costly|expensive|overpriced|over priced|rip ?off|loot|not worth|value for money|vfm|bill|charg)", re.I)
PRICE_ANGLES = [  # one per reply, so price replies don't all say the same thing
    "mention that you never cut corners on what goes into the food",
    "say you hope the food itself makes it feel worth it next time",
    "say quality and portions are what the price stands for",
    "say you would love for them to try a few more dishes and judge again",
    "simply note their view on the price and say the team takes pride in every plate",
]
FOOD_FAULT = re.compile(r"(^|[^a-z])(tast|fresh|stale|missing|wrong|quantity|portion|size|raw|oily|burnt|bland|salty|undercook|overcook|smell|rotten)", re.I)
# each reply gets one opening move and one closing idea at random, worded by the model, so no two replies share a shape
OPEN_HAPPY = [
    "react to the most specific thing they liked (a dish, a drink, a person, the place), as someone pleased to read it",
    "thank them simply, then say something about the ONE thing they liked most",
    "start with the thing they liked, in a short warm line",
    "if they named someone who served them, say you will tell that person; otherwise react to what they liked most",
]
OPEN_SORRY = [
    "say sorry plainly for the exact problem, in their words",
    "say that what they describe is not how it should be, then say sorry",
    "name the specific problem first, then apologise for it",
    "thank them for being honest about it, then say sorry for the specific problem",
]
CLOSE_HAPPY = {
    "dine": ["hope to see them again soon", "invite them to try something new next time (never name a dish they did not write)",
             "say the team looks forward to their next visit", "say the team would be glad to serve them again"],
    "delivery": ["hope they order again soon", "invite them to try something new next time (never name a dish they did not write)",
                 "say you look forward to their next order", "say the team would be glad to serve them again"],
}
CLOSE_SORRY = [
    "say the team has been told and you hope they will give you another try",
    "say you would like their next meal to make up for this",
    "say it is being looked into with the kitchen",
    "ask them, simply, to give you another chance",
]
# tone only: short, specific, like a person who runs the place. The model is told not to copy these sentences
EXAMPLES = """5 stars, "Loved the hazelnut latte and Priya was so sweet" -> "Hi Meera, we will pass your kind words on to Priya. Glad the hazelnut latte was to your liking as well."
5 stars, "Good" -> "Thank you, Rohan. We hope to see you again soon."
4 stars, "Nice place but the music was too loud" -> "Glad you liked the place, Sana, and point taken on the music. We will keep it in mind for your next visit."
2 stars, "Paneer was rubbery and the gravy too salty" -> "Hi Anil, sorry about this. Rubbery paneer and a salty gravy is not what we want on any plate, and the kitchen has been told."
1 star, "Hummus quantity was so less" (delivery) -> "Akansha, that is too little hummus and we understand why you are disappointed. Sorry, and we hope your next order feels worth it."
3 stars, no text -> "Thanks for the rating, Neha. If something could have been better, we would love to get it right next time."
"""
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


BANNED = ("glad you enjoyed, glad to hear, wonderful to hear, so happy to read, made our day, your kind words, always striving to improve, "
          "is important to us, thank you for sharing your thoughts, always looking to, breaks the heart, with precision, flavor-packed, "
          "flavour-packed, piping-hot, piping hot, welcome you back, very soon, culinary crew, missed the mark, hits the spot, much better, "
          "letting us know about this, this delivery order, this delivery experience, this dine-in experience, notes your feedback, "
          "accept completely, shortcomings, rest of your week, restful week, week ahead, evening ahead, to juicy perfection, from scratch, "
          "for praising, thank you for choosing us, for thanking us, our team will be pleased to hear it, it is great to hear, "
          "it is wonderful, worked out for you, good service like, this is not the experience, passed this on to the kitchen and service team, "
          "inconvenience, exceptional, thrilled, delighted, truly appreciate, we value your feedback, your next delivery order, chuffed, mad, we love that you, smiling, made our day, over the moon, hit the spot, hit home, so nice that, thank you for mentioning, thanks for mentioning, "
          "thanks for noting, thank you for noting, we note your, means a lot to our team, stood out for you, hit the mark, take note of, means a great deal, work hard to keep, standards high, dine-in visit, dining room, stood out")
BANNED_RX = re.compile("|".join(re.escape(p.strip()) for p in BANNED.split(",")), re.I)


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


def is_risky(text: str | None) -> bool:
    return bool(RISKY.search(text or ""))


def is_dine_in(order_id) -> bool:
    return order_id is None or str(order_id).strip().lower() in ("", "0", "none", "dine in")


def build_prompt(review: dict, instructions: str, recent: str) -> str:
    name = first_name(review.get("author_name") or "")
    dine = is_dine_in(review.get("order_id"))
    happy_open, sorry_open = random.choice(OPEN_HAPPY), random.choice(OPEN_SORRY)
    happy_close, sorry_close = random.choice(CLOSE_HAPPY["dine" if dine else "delivery"]), random.choice(CLOSE_SORRY)
    greet = (random.choice([f'Open with "Hi {name},"', f'Open with "Dear {name},"', f'Open with "{name},"',
                            f"Use the name {name} once, naturally, in the first sentence (not as a separate greeting)"])
             if name else "Their name is not known: do not use a name or a greeting like \"Dear customer\"")
    price = ""
    if PRICE.search(review.get("body") or ""):
        price = ("\n- They comment on the PRICE or value. Do NOT apologise for the prices, do NOT agree they are high, a ripoff or "
                 "not worth it, and do NOT say anyone is checking the prices. Stand by the price, politely and confidently, never "
                 f"defensive or sarcastic. For the price, {random.choice(PRICE_ANGLES)}, in your own words and in a few words only. "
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
    extra = f"\nExtra rules from the restaurant (follow them exactly):\n{instructions.strip()}\n" if instructions.strip() else ""
    return f"""You run this restaurant and you are replying yourself, on Zomato, to a review of a {'dine-in visit' if dine else 'delivery order'}.
Write like the polite, professional manager of a good restaurant who actually read the review: warm, specific and short. Not a
company template, not a bot, and not chatty or cute either. Plain, respectful Indian English. No slang, no jokes, no exclamation
marks, and never guess anyone's feelings or reactions (not "Akshay will be smiling", "made our day", "over the moon", "chuffed").

Decide from what they WROTE, not only the stars:
- They raise ANY problem (even with 4 or 5 stars): {sorry_open}. If they also liked something, you may say so briefly. Then {sorry_close}.
  No arguing, no excuses, no describing how the kitchen cooks. If they accuse the staff or the restaurant (favouritism, rudeness, not
  answering, not responding), do NOT say it happened: say sorry that they had that experience.
- They only praise: {happy_open}. Then {happy_close}. No apology. Mention at most TWO things they liked, never the whole list.
  If they name someone who served them, mention that person by name (only a person, never a dish).
- No text, only a rating: two sentences about the rating.

Rules:
- {greet}. Use the name at most once.
- 2 or 3 sentences, about 30-50 words: a proper, complete reply even when the review is one line. Thank them, respond to what they
  wrote with a little warmth (what it means to the team, what you aim for), then the closing idea. Add no new facts and no filler:
  never mention "dine-in visit", "dining room" or "standards", and do not reuse any sentence idea from RECENT REPLIES.
- Only what they actually wrote: never invent dishes, people or details.
- Speak as the restaurant ("we", "our team"), never "I".
- Never offer refunds, discounts or compensation, never ask them to contact you (unless the extra rules give a number), and never promise a specific change.
- Do not wish them a good day, week or evening. Do not add a sign-off or team name; it is added separately.
- Banned phrases: {BANNED}.
- Every reply must read differently from the ones under RECENT REPLIES: a different first word, a different shape.{place}{transit}{price}
{extra}
These show the TONE only; never copy their sentences:
{EXAMPLES}

---
Rating: {review.get('rating')} / 5
Customer name: {name or "(not given)"}
Review: "{review.get('body') or '[No review text provided]'}"
---

RECENT REPLIES:
{recent}"""


def tidy(text: str) -> str:
    """One line, no exclamation marks, and a lower-case word after the greeting ("Hello Deeksha, We are" -> "we are")."""
    text = re.sub(r"\s*\n+\s*", " ", text.strip())
    text = re.sub(r"\s*!+", ".", text)  # no exclamation marks: they read as chatty in a restaurant's reply
    return re.sub(r"^((?:(?:Hi|Hello|Dear|Thank you,?) )?[^,.!?]{1,40}, )(We|Our|Thank|Thanks|It|This|Sorry|Providing|Good|Great|Your|The|Please|Lovely|Nice|Glad|So|That|Sorry|Appreciating|Knowing|Hearing|Stepping|Reading)\b",
                  lambda m: m.group(1) + m.group(2).lower(), text)


def valid_reply(text: str) -> bool:
    """Complete, the right length, at most 3 sentence ends (a name like "Arjun M." has one), and none of the banned stock phrases."""
    words = len(text.split())
    sentences = len(re.findall(r"[.!?]+(\s|$)", text))
    return bool(text) and text[-1] in ".!?" and 8 <= words <= 80 and sentences <= 3 and not BANNED_RX.search(text)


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
                             json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.9, "topP": 0.95, "maxOutputTokens": 1024}},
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
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:  # noqa: BLE001
        return None
    text = tidy(text)
    return text if valid_reply(text) else None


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
        url = config("")["SOCIALSPORK_DATABASE_URL"]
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
        cur.execute("SELECT id, res_id, mode, hold_risky, instructions, max_per_day, sign_off FROM reply_service WHERE is_active AND platform = 'zomato'")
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
        stores = {s["outlet_id"]: s for s in cur.fetchall()}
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
            if rule["hold_risky"] and is_risky(rv["body"]):
                log.info("zomato replies: review %s held for a person (risky wording)", rv["external_review_id"])
                continue
            try:
                text = gemini(build_prompt(rv, rule["instructions"], recent), recent)
            except GeminiStop as e:
                log.error("zomato replies: stopping automatic replies: %s", e)
                gemini_stopped = True
                break
            if not text:
                continue
            body = with_sign_off(text, rule.get("sign_off") or "", store["brand"])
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
