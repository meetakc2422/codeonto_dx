"""Swiggy review replies: Swiggy's own thank-you for 4 and 5 star ratings, sent for outlets staff switched on.

Swiggy only lets a restaurant answer a good rating (4 or 5 stars) through its partner app's one-tap reply, which sends Swiggy's
ready-made thank-you to the customer: no AI is involved. Each run, for every outlet that has an active, automatic row in `reply_service`
(platform 'swiggy', by Swiggy restaurant id; no row = nothing is ever sent), it replies to each new 4-5 star rating that is still open on
Swiggy. A rating whose text sounds like a complaint, or mentions illness, a refund or legal action, is left for a person.

Posting is POST vhc-composer.swiggy.com/query?mutation=resolveOrderFeedback with the login's access_token. The reply never carries a
refund or coupon (resolutionAmount is always 0). Safe to run often: a reply is marked 'sending' before the request goes out and is
never sent twice; a request that may have gone through is not repeated; one run at a time, with per-run and per-outlet-per-day caps.

    python run.py swiggy replies --every 15
"""

import json
import time

import requests

from core import config as cfg, db
from core.common import ConfigError, log, require_env
from zomato.replies import FOOD_FAULT, TRANSIT, is_risky

from .reviews import _headers

REPLY_URL = cfg.text("SWIGGY_REPLY_URL", "https://vhc-composer.swiggy.com/query?mutation=resolveOrderFeedback")
REPLY_TEXT = cfg.text("SWIGGY_REPLY_TEXT", "We are glad to know that you enjoyed our food and would like to thank you for supporting us with a "
                      "positive rating. We look forward to having you back.")
MIN_RATING = 4
MAX_PER_RUN = cfg.integer("SWIGGY_REPLY_MAX_PER_RUN", 40)
PACE_SEC = cfg.integer("SWIGGY_REPLY_PACE_SEC", 3)
MAX_REVIEW_AGE_DAYS = cfg.integer("SWIGGY_REPLY_MAX_REVIEW_AGE_DAYS", 6)  # Swiggy accepts a reply for 7 days after the rating
RETRY_AFTER_HOURS = cfg.integer("SWIGGY_REPLY_RETRY_AFTER_HOURS", 6)
SENDING = "sending (if this stays, check Swiggy for the reply)"
LOCK_KEY = 7302  # Postgres advisory lock: one Swiggy replies run at a time


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


def mutation(res_id: str, order_id: str, text: str = REPLY_TEXT) -> str:
    """The reply request. json.dumps writes each value as a safe quoted string, so nothing typed anywhere can change the request."""
    return ("mutation { resolveOrderFeedback(requestInput: {vendorId: %s orderId: %s feedbackType: \"ORDER_RATING\" responseMessage: %s "
            "resolutionAmount: 0 commEventName: \"ORDER_RESOLUTION\"}) { offerId couponCode validityStartEpoch validityEndEpoch } }"
            % (json.dumps(str(res_id)), json.dumps(str(order_id)), json.dumps(text)))


def needs_person(body: str | None) -> bool:
    """A good rating whose words complain, or mention illness, money or the law, is not answered with a thank-you."""
    return bool(body) and bool(is_risky(body) or TRANSIT.search(body) or FOOD_FAULT.search(body))


def post_reply(token: str, res_id: str, order_id: str, text: str = REPLY_TEXT) -> tuple[str, str]:
    """('ok' | 'retry' | 'failed' | 'expired', message). 'retry' = nothing was sent; 'failed' may have been sent, so it is not repeated."""
    try:
        resp = requests.post(REPLY_URL, headers=_headers(token), json={"query": mutation(res_id, order_id, text), "variables": {}},
                             timeout=cfg.http_timeout())
    except (requests.ConnectionError, requests.exceptions.ConnectTimeout) as e:  # never reached Swiggy
        return "retry", type(e).__name__
    except requests.RequestException as e:  # may or may not have gone through
        return "failed", f"{SENDING} ({type(e).__name__})"
    if resp.status_code in (401, 403):
        return "expired", f"Swiggy answered {resp.status_code}"
    if resp.status_code == 429:
        return "retry", "Swiggy answered 429 (too many requests)"
    if resp.status_code >= 500:
        return "failed", f"{SENDING} (Swiggy answered {resp.status_code})"
    try:
        data = resp.json()
    except ValueError:
        return "failed", f"Swiggy answered {resp.status_code} with something unreadable"
    if data.get("errors"):
        return "failed", f"Swiggy: {data['errors'][0].get('message')}"[:500]
    if resp.status_code == 200 and (data.get("data") or {}).get("resolveOrderFeedback") is not None:
        return "ok", ""
    return "failed", f"Swiggy answered {resp.status_code} without confirming the reply"


def _mark(cur, reply_id: int, review_id: int, outcome: str, error: str) -> None:
    if outcome == "ok":
        cur.execute("UPDATE review_replies SET status = 'published', published_at = now(), error = '' WHERE id = %s", (reply_id,))
        cur.execute("UPDATE reviews SET reply_status = 'replied', updated_at = now() WHERE id = %s", (review_id,))
    elif outcome in ("retry", "expired"):
        cur.execute("DELETE FROM review_replies WHERE id = %s", (reply_id,))  # nothing was sent: the next run picks the rating up again
    else:
        cur.execute("UPDATE review_replies SET status = 'failed', error = %s WHERE id = %s", (error[:500], reply_id))


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    import psycopg

    try:
        url = config("")["SOCIALSPORK_DATABASE_URL"]
    except ConfigError as e:
        log.error("swiggy replies: %s", e)
        return False
    with psycopg.connect(url, autocommit=True) as lock:
        if not lock.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
            log.info("swiggy replies: another replies run is going; leaving it to that one")
            return True
        try:
            return _run(accounts)
        finally:
            lock.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))


def _run(accounts: list[str]) -> bool:
    with db.transaction() as cur:
        cur.execute("SELECT res_id, max_per_day, hold_risky FROM reply_service WHERE is_active AND platform = 'swiggy' AND mode = 'ai'")
        rules = {r["res_id"]: r for r in cur.fetchall()}
        if not rules:
            log.info("swiggy replies: no outlet is switched on for automatic replies: nothing to do")
            return True
        accs = {a: db.get_account(cur, "swiggy", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.swiggy_id AS res_id, s.account_id
                       FROM brand_outlets bo JOIN swiggy_outlets s ON s.swiggy_id = bo.swiggy_id WHERE bo.is_active AND s.is_active""")
        stores = [s for s in cur.fetchall() if str(s["res_id"]) in rules]
    if not stores:
        log.info("swiggy replies: none of the switched-on outlets is mapped to a Swiggy store")
        return True
    log.info("swiggy replies: %s outlets switched on, %s of them mapped to a Swiggy store; logins in this run: %s", len(rules), len(stores),
             ", ".join(a["label"] for a in accs.values()) or "none")
    by_id = {a["id"]: a for a in accs.values()}
    creds = {i: db.load_credentials(a) for i, a in by_id.items()}
    visible = {i: {str(x) for x in c.get("outlets") or []} for i, c in creds.items()}
    posted = failed = 0
    dead: set[int] = set()
    for store in stores:
        if posted + failed >= MAX_PER_RUN:
            break
        res_id, rule = str(store["res_id"]), rules[str(store["res_id"])]
        acc = next((i for i, ids in visible.items() if res_id in ids), None)
        if acc is None:
            acc = store["account_id"] if store["account_id"] in by_id else None
        if acc is None or acc in dead:
            log.warning("swiggy replies: outlet %s skipped: %s", res_id, "its login was refused earlier in this run" if acc else
                        "no login in this run owns it (add that Swiggy account to ACCOUNTS, or run with --account)")
            continue
        token = creds[acc].get("access_token")
        if not token:
            log.error("swiggy replies: login %s has no access_token; run `run.py swiggy session` for it", by_id[acc]["label"])
            dead.add(acc)
            continue
        with db.transaction() as cur:
            cur.execute("""SELECT count(*) AS n FROM review_replies rp JOIN reviews r ON r.id = rp.review_id
                           WHERE r.outlet_id = %s AND r.platform = 'swiggy' AND rp.source = 'template' AND rp.status IN ('published', 'failed')
                             AND rp.created_at > date_trunc('day', now() at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'""",
                        (store["outlet_id"],))
            room = min(rule["max_per_day"] - cur.fetchone()["n"], MAX_PER_RUN - posted - failed)
            if room <= 0:
                log.info("swiggy replies: outlet %s has reached its daily cap", res_id)
                continue
            cur.execute("""SELECT r.id, r.external_review_id, r.body FROM reviews r
                           WHERE r.outlet_id = %s AND r.platform = 'swiggy' AND r.reply_status = 'pending' AND r.rating >= %s
                             AND r.raw->>'ratingState' = 'VENDOR_ACTION_PENDING'
                             AND (r.raw->>'feedbackExpiryTimeEpoch' IS NULL OR (r.raw->>'feedbackExpiryTimeEpoch')::numeric > extract(epoch from now()) * 1000)
                             AND r.reviewed_at > now() - make_interval(days => %s)
                             AND NOT EXISTS (SELECT 1 FROM review_replies x WHERE x.review_id = r.id AND (x.status IN ('approved', 'published')
                                             OR (x.status = 'failed' AND (x.error LIKE 'sending%%' OR x.created_at > now() - make_interval(hours => %s)))))
                           ORDER BY r.reviewed_at LIMIT %s""", (store["outlet_id"], MIN_RATING, MAX_REVIEW_AGE_DAYS, RETRY_AFTER_HOURS, room))
            reviews = cur.fetchall()
        log.info("swiggy replies: outlet %s: %s rating(s) open for a reply", res_id, len(reviews))
        for rv in reviews:
            if rule["hold_risky"] and needs_person(rv["body"]):
                log.info("swiggy replies: order %s held for a person (the text is not plain praise)", rv["external_review_id"])
                continue
            with db.transaction() as cur:  # recorded first: a reply that may have gone out is never sent twice
                cur.execute("INSERT INTO review_replies (review_id, body, source, status, error, created_at) "
                            "VALUES (%s, %s, 'template', 'failed', %s, now()) RETURNING id", (rv["id"], REPLY_TEXT, SENDING))
                reply_id = cur.fetchone()["id"]
            outcome, error = post_reply(token, res_id, rv["external_review_id"])
            with db.transaction() as cur:
                _mark(cur, reply_id, rv["id"], outcome, error)
            if outcome == "expired":
                dead.add(acc)
                db.mark_session_expired(acc, f"swiggy replies: {error}")
                log.error("swiggy replies: login %s refused: %s", by_id[acc]["label"], error)
                break
            posted, failed = posted + (outcome == "ok"), failed + (outcome == "failed")
            log.info("swiggy replies: order %s %s%s", rv["external_review_id"], outcome, f": {error}" if error else "")
            time.sleep(PACE_SEC)
            if posted + failed >= MAX_PER_RUN:
                break
    log.info("swiggy replies: %s posted, %s failed", posted, failed)
    return failed == 0
