"""Zomato's own menu score per outlet -> zomato_menu_scores, for every Zomato id mapped to a store.

The partner dashboard's Menu Manager asks `php/online_ordering/menu_score` for one outlet's score (0 to 100), what top restaurants
nearby score, and what Zomato suggests improving. One call per outlet, with a pause between; a row per outlet and day, so a change
after a menu fix can be seen. Runs every morning (Task Scheduler: "Zomato menu score").

    python run.py zomato menu_score [--res-id 22728061]
"""

import json
import random
import re
import time
from datetime import datetime, timedelta, timezone

from core import alerts, config as cfg, db, logins, retry
from core.common import ConfigError, log, require_env

from .outlets import _cookies
from .reviews import _headers

URL = cfg.text("ZOMATO_MENU_SCORE_URL", "https://www.zomato.com/php/online_ordering/menu_score")
IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
PACE_SEC = cfg.numbers("MENU_SCORE_PACE_SEC", "2,5")


class RateLimited(Exception):
    pass


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


def parse(body: dict) -> dict | None:
    """{score, area_top, updated_text, opportunities} from the reply, or None when it carries no score."""
    data = body.get("data") or {}
    hero = data.get("heroSection") or {}
    score = hero.get("menuScore")
    if not body.get("success") or not isinstance(score, (int, float)):
        return None
    top = re.search(r"menu score of (\d+)", hero.get("subtitle") or "")
    todo = [{"slug": f.get("slug", ""), "title": f["title"]} for s in data.get("featuresSection") or []
            for f in s.get("featuresList") or [] if f.get("title")]
    return {"score": round(score), "area_top": int(top.group(1)) if top else None,
            "updated_text": (hero.get("lastUpdatedAt") or "")[:80], "opportunities": todo}


def _fetch(cookies: dict, res_id: str) -> dict | None:
    import requests

    headers = {**_headers(cookies), "user-agent": cfg.user_agent(),
               "referer": f"https://www.zomato.com/partners/onlineordering/menu/?resId={res_id}"}
    resp = requests.get(URL, params={"action": "get_menu_score_v2", "res_id": res_id}, headers=headers, cookies=cookies,
                        timeout=cfg.http_timeout())
    if resp.status_code in (401, 403):
        raise PermissionError("Zomato refused; the session may have expired (`run.py zomato session`) or this login can't see the outlet")
    if resp.status_code == 429:
        raise RateLimited("Zomato rate limit (429) on the menu score")
    resp.raise_for_status()
    return parse(resp.json())


def run_all(accounts: list[str], headless: bool = True, force: bool = False) -> bool:
    try:
        config("")
    except ConfigError as e:
        log.error("zomato menu_score: %s", e)
        return False
    with db.transaction() as cur:
        accs = {a: db.get_account(cur, "zomato", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, z.account_id, b.name AS brand, bo.outlet_name
                       FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id
                       JOIN brands b ON b.id = bo.brand_id WHERE bo.is_active AND z.is_active""")
        stores = logins.keep_mine(cur, "zomato", accs.values(), cfg.keep_stores(cur.fetchall()), "zomato menu_score")  # --res-id limits the run
    if not stores:
        log.info("zomato menu_score: no Zomato ids are mapped to stores")
        return True
    by_id = {a["id"]: a for a in accs.values()}
    creds = {a["id"]: _cookies(db.load_credentials(a)) for a in accs.values()}
    default = next(iter(by_id))
    today = datetime.now(IST).date()
    saved, refused, ok = 0, 0, True
    for s in stores:
        label = f"{s['brand']} {s['outlet_name']} ({s['res_id']})"
        try:
            got = retry.call(lambda: _fetch(creds[s["account_id"] if s["account_id"] in by_id else default], str(s["res_id"])),
                             f"zomato menu_score {s['res_id']}", slow=(RateLimited,))
            refused = 0
            if not got:
                log.info("zomato menu_score %s: no score given", label)
                continue
            with db.transaction() as cur:
                cur.execute("""INSERT INTO zomato_menu_scores (outlet_id, day, score, area_top, updated_text, opportunities, fetched_at)
                               VALUES (%s, %s, %s, %s, %s, %s, now())
                               ON CONFLICT (outlet_id, day) DO UPDATE SET score = EXCLUDED.score, area_top = EXCLUDED.area_top,
                               updated_text = EXCLUDED.updated_text, opportunities = EXCLUDED.opportunities, fetched_at = now()""",
                            (s["outlet_id"], today, got["score"], got["area_top"], got["updated_text"], json.dumps(got["opportunities"])))
            saved += 1
            log.info("zomato menu_score %s: %s%%", label, got["score"])
        except PermissionError as e:
            log.warning("zomato menu_score %s: %s", label, e)
            refused, ok = refused + 1, False
            if refused >= 3:  # several in a row means the login, not one outlet
                alerts.incident("Zomato menu score refused", str(e), "Use Log in again on the Sessions page, then run `python run.py zomato menu_score`.")
                break
        except Exception as e:  # noqa: BLE001
            log.exception("zomato menu_score %s failed: %s", label, e)
            ok = False
        time.sleep(random.uniform(*PACE_SEC))
    log.info("zomato menu_score: %s of %s outlets saved", saved, len(stores))
    return ok
