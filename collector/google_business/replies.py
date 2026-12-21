"""Google review replies: posts what people queued with "Send to Google" on the dashboard (review_replies.status = 'approved').

Posting is PUT <review name>/reply with {"comment": ...} (Business Profile v4), using the login that owns the location. Safe to run
often: a reply is marked 'sending' before the request goes out and is never posted twice; a reply that Google could not take right now
(rate limit, server error, no connection) goes back to the queue and is tried again on the next run; a refusal (for example the
login may only read the listing) is shown on the reply as failed. Replies for locations this run has no login for stay queued.

    python run.py google replies --every 10
"""

import time

import requests

from core import config as cfg, db
from core.common import ConfigError, log, require_env

from .session import credentials_from, known_accounts

REPLY_URL = cfg.text("GOOGLE_REVIEW_REPLY_URL", "https://mybusiness.googleapis.com/v4/{review_name}/reply")
MAX_PER_RUN = cfg.integer("GOOGLE_REPLY_MAX_PER_RUN", 40)
PACE_SEC = cfg.integer("GOOGLE_REPLY_PACE_SEC", 2)
SENDING = "sending (if this stays, check Google for the reply)"


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


def review_name(row: dict) -> str:
    """accounts/<a>/locations/<l>/reviews/<id>: the name Google gave the review (kept in `raw`), else rebuilt from the location."""
    if row.get("name"):
        return row["name"]
    return f"{row['business_account']}/locations/{row['location_id']}/reviews/{row['external_review_id']}"


def post_reply(session, row: dict, text: str) -> tuple[str, str]:
    """('ok' | 'retry' | 'failed', message). 'retry' = nothing was posted and trying again later is safe."""
    try:
        resp = session.put(REPLY_URL.format(review_name=review_name(row)), json={"comment": text}, timeout=cfg.http_timeout())
    except (requests.ConnectionError, requests.exceptions.ConnectTimeout) as e:  # never reached Google
        return "retry", type(e).__name__
    except requests.RequestException as e:  # may or may not have gone through: do not retry
        return "failed", f"{SENDING} ({type(e).__name__})"
    if resp.status_code == 200:
        return "ok", ""
    if resp.status_code in (429, 500, 502, 503, 504):
        return "retry", f"Google answered {resp.status_code}"
    detail = ""
    try:
        detail = resp.json().get("error", {}).get("message", "")
    except ValueError:
        detail = resp.text
    return "failed", f"Google answered {resp.status_code}: {detail}"[:500]


def _mark(cur, reply_id: int, review_id: int, outcome: str, error: str) -> None:
    if outcome == "ok":
        cur.execute("UPDATE review_replies SET status = 'published', published_at = now(), error = '' WHERE id = %s", (reply_id,))
        cur.execute("UPDATE reviews SET reply_status = 'replied', updated_at = now() WHERE id = %s", (review_id,))
    elif outcome == "retry":
        cur.execute("UPDATE review_replies SET status = 'approved', error = '' WHERE id = %s", (reply_id,))
    else:
        cur.execute("UPDATE review_replies SET status = 'failed', error = %s WHERE id = %s", (error[:500], reply_id))


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    try:
        config("")
    except ConfigError as e:
        log.error("google replies: %s", e)
        return False
    with db.transaction() as cur:
        cur.execute("""SELECT rp.id, rp.body, r.id AS review_id, r.external_review_id, r.raw->>'name' AS name,
                              g.business_account, g.location_id, g.account_id
                       FROM review_replies rp JOIN reviews r ON r.id = rp.review_id
                       JOIN brand_outlets bo ON bo.id = r.outlet_id
                       JOIN google_locations g ON g.location_id = bo.google_location_id
                       WHERE rp.status = 'approved' AND r.platform = 'google' ORDER BY rp.created_at LIMIT %s""", (MAX_PER_RUN,))
        queued = cur.fetchall()
        if not queued:
            log.info("google replies: nothing queued")
            return True
    accs = known_accounts("google replies", accounts)
    from google.auth.transport.requests import AuthorizedSession

    by_id = accs
    sessions: dict[int, object] = {}
    posted = failed = 0
    for q in queued:
        acc = q["account_id"] if q["account_id"] in by_id else None
        if acc is None:  # the login that owns this location is not in this run: leave it queued
            continue
        if acc not in sessions:
            try:
                sessions[acc] = AuthorizedSession(credentials_from(db.load_credentials(by_id[acc])))
            except (PermissionError, ConfigError) as e:
                log.error("google replies: account %s: %s", by_id[acc]["label"], e)
                sessions[acc] = None
        if sessions[acc] is None:
            continue
        with db.transaction() as cur:  # recorded first: a reply that may have gone out is never posted twice
            cur.execute("UPDATE review_replies SET status = 'failed', error = %s WHERE id = %s", (SENDING, q["id"]))
        outcome, error = post_reply(sessions[acc], q, q["body"])
        with db.transaction() as cur:
            _mark(cur, q["id"], q["review_id"], outcome, error)
        posted, failed = posted + (outcome == "ok"), failed + (outcome == "failed")
        log.info("google replies: review %s %s%s", q["external_review_id"], outcome, f": {error}" if error else "")
        time.sleep(PACE_SEC)
    log.info("google replies: %s posted, %s failed", posted, failed)
    return failed == 0
