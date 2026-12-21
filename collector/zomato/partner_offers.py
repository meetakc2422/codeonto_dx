"""Zomato partner-app offers (the discounts each outlet has SET UP) for every Zomato id mapped to a store.

Step 1, this file: ask the merchant app's offers screen (merchant-gw/app/offers/child/track, tab "active") for a few mapped outlets with the
merchant-app login saved on the Sessions page, and PRINT what came back, saving nothing. The reply has not been seen yet, so how to read it
(code, percentage, dates) is decided from this printout.
    python run.py zomato partner_offers --dry-run                 (first 3 mapped outlets)
    python run.py zomato partner_offers --dry-run --res-id 12345  (one outlet)
"""

import json
import os

import requests

from core import config as cfg, db
from core.common import ConfigError, log, require_env

URL = cfg.text("ZOMATO_PARTNER_OFFERS_URL", "https://api.zomato.com/merchant-gw/app/offers/child/track")
TAB = cfg.text("ZOMATO_PARTNER_OFFERS_TAB", "active")
DRY_OUTLETS = cfg.integer("ZOMATO_PARTNER_OFFERS_DRY_OUTLETS", 3)
MAX_PRINT = 12000


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


def fetch(headers: dict, res_id: str, all_ids: list[str] | None = None) -> dict:
    """The offers screen as the app asks for it. The screen lists campaigns for at most 10 restaurants ("Please select up to 10
    restaurants to view campaign performance"), so it is asked about the one outlet it is opened from, or the few given."""
    ids = [str(x) for x in (all_ids or [res_id])][:10]
    body = {"res_filters": [{"category_name": "restaurant", "selected_values": ids}], "campaign_tab": TAB, "res_id": str(res_id)}
    r = requests.post(URL, headers={**headers, "content-type": "application/json; charset=UTF-8"}, json=body, timeout=cfg.http_timeout())
    if r.status_code in (401, 403):
        raise PermissionError(f"Zomato merchant-app login rejected ({r.status_code}): paste a fresh request in the Merchant app column on the Sessions page")
    r.raise_for_status()
    return r.json()


def _texts(o, out):
    if isinstance(o, dict):
        if isinstance(o.get("text"), str) and o["text"].strip():
            out.append(o["text"].strip())
        for v in o.values():
            _texts(v, out)
    elif isinstance(o, list):
        for v in o:
            _texts(v, out)
    return out


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    require_env("SOCIALSPORK_DATABASE_URL")
    if os.getenv("SWIGGY_T1_DRY_RUN", "").strip() != "1":
        log.error("zomato partner offers: only --dry-run exists so far (it prints the reply so it can be read); nothing is saved yet")
        return False
    ok = True
    for label in accounts:
        with db.transaction() as cur:
            acc = db.get_account(cur, "zomato", label)
            cur.execute("""SELECT bo.zomato_res_id AS res_id FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id
                           WHERE bo.is_active AND z.is_active AND z.account_id = %s ORDER BY bo.id""", (acc["id"],))
            ids = [str(r["res_id"]) for r in cur.fetchall()]
        saved = db.load_session(acc, "merchant_app")
        if not saved or not saved.get("headers"):
            log.warning("zomato partner offers %s: no merchant-app login saved (Sessions page, Merchant app column); skipped", label)
            continue
        mine = cfg.keep_stores([{"res_id": i} for i in ids])
        picked = [s["res_id"] for s in mine][: (len(mine) if os.getenv("ONLY_RES_IDS") else DRY_OUTLETS)]
        if not picked:
            log.info("zomato partner offers %s: no mapped outlets%s", label, " matching --res-id" if os.getenv("ONLY_RES_IDS") else "")
            continue
        for rid in picked:
            try:
                resp = fetch(saved["headers"], rid)
            except PermissionError as e:
                log.error("zomato partner offers %s: %s", label, e)
                ok = False
                break
            except Exception as e:
                log.warning("zomato partner offers %s %s: %s", label, rid, e)
                continue
            text = json.dumps(resp, ensure_ascii=False, indent=1)
            print(f"\n===== {label} · {rid} ({len(text)} chars) =====\n{text[:MAX_PRINT]}{' …cut' if len(text) > MAX_PRINT else ''}")
            print("----- every text in it:", *_texts(resp, []), sep="\n  ")
    return ok
