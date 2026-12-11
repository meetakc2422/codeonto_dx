"""See the replies the automatic Zomato reply service WOULD write for some outlets, without posting or saving anything.

    python preview_replies.py 21074908 22286349            # newest 20 reviews of each outlet
    python preview_replies.py 21074908 --reviews 40

It reads each outlet's latest reviews from Zomato with the outlet's own login (or, if none is linked, the first active Zomato
login that can read it), writes a reply for every review with text using exactly the live prompt, the outlet's wording rules
and sign-off from the Reply service page (the default sign-off when the outlet is not listed there), and marks the reviews the
live job would hold for a person or leave alone. Nothing is sent to Zomato and nothing is written to the database. The result
is printed and saved to collector/reports/reply-preview-<time>.md. It uses Gemini (GEMINI_API_KEY), one call per review."""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

from core import db
from core.common import log, setup_logging
from zomato import replies, reviews
from zomato.outlets import _cookies

DEFAULT_SIGN_OFF = "Warm regards,\nTeam {brand}"


def _outlet(cur, res_id: str) -> dict | None:
    cur.execute("""SELECT bo.zomato_res_id AS res_id, z.account_id, b.name AS brand, coalesce(nullif(bo.area, ''), bo.outlet_name) AS place
                   FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id JOIN brands b ON b.id = bo.brand_id
                   WHERE bo.zomato_res_id = %s AND bo.is_active""", (res_id,))
    return cur.fetchone()


def _logins(cur, first_id) -> list[dict]:
    """The outlet's own login first, then every other active Zomato login."""
    cur.execute("SELECT id, label FROM platform_accounts WHERE platform_id = 'zomato' AND is_active ORDER BY (id = %s) DESC, id", (first_id,))
    return [db.get_account(cur, "zomato", r["label"]) for r in cur.fetchall()]


def _read(logins: list[dict], res_id: str, count: int) -> tuple[list[dict], str]:
    """(reviews, login label). Tries each login until one can read the outlet."""
    for acc in logins:
        try:
            cookies = _cookies(db.load_credentials(acc))
            items = []
            for offset in range(0, count, reviews.PAGE_SIZE):
                page = reviews._fetch_page(cookies, res_id, offset)
                items += page
                if len(page) < reviews.PAGE_SIZE:
                    break
            return items[:count], acc["label"]
        except Exception as e:  # noqa: BLE001  (expired session or no access to this outlet: try the next login)
            log.info("preview: login %s cannot read %s (%s)", acc["label"], res_id, str(e)[:120])
    return [], ""


def preview(res_ids: list[str], count: int) -> list[dict]:
    with db.transaction() as cur:
        cur.execute("SELECT res_id, mode, is_active, hold_risky, instructions, sign_off FROM reply_service WHERE platform = 'zomato' AND res_id = ANY(%s)",
                    (res_ids,))
        rules = {r["res_id"]: r for r in cur.fetchall()}
        outlets = {r: _outlet(cur, r) for r in res_ids}
        logins = {r: _logins(cur, (o or {}).get("account_id")) for r, o in outlets.items()}
    out, recent = [], ""
    for res_id in res_ids:
        o = outlets[res_id]
        if not o:
            print(f"{res_id}: not mapped to an active outlet on Brands & Outlets, skipped")
            continue
        rule = rules.get(res_id) or {}
        items, login = _read(logins[res_id], res_id, count)
        if not login:
            print(f"{res_id} {o['brand']} · {o['place']}: no Zomato login could read it (sessions expired or no access)")
            continue
        status = ("ON (automatic AI replies)" if rule.get("mode") == "ai" and rule.get("is_active") else
                  "listed but not in automatic mode" if rule else "not on the Reply service page (default settings used)")
        print(f"{res_id} {o['brand']} · {o['place']}: {len(items)} reviews read with login '{login}'; reply service: {status}")
        for it in items:
            r = reviews._row(it, 0)
            if not r["body"].strip():
                continue
            raw = json.loads(r["raw"])
            rv = {"author_name": r["author"], "rating": r["rating"], "body": r["body"], "order_id": raw.get("order_id")}
            held = rule.get("hold_risky", True) and replies.is_risky(r["body"])
            text = None if held else replies.gemini(replies.build_prompt(rv, rule.get("instructions") or "", recent), recent)
            if text:
                recent = f"- {text}\n{recent}"
            sign_off = rule["sign_off"] if "sign_off" in rule else DEFAULT_SIGN_OFF
            fresh = bool(r["at"]) and r["at"] >= datetime.now(timezone.utc) - timedelta(days=replies.MAX_REVIEW_AGE_DAYS)
            live = ("already replied on Zomato" if r["status"] == "replied" else
                    f"older than {replies.MAX_REVIEW_AGE_DAYS} days: left for a person" if not fresh else "would be answered")
            out.append({"res_id": res_id, "outlet": f"{o['brand']} · {o['place']}", "date": r["at"].strftime("%d %b %Y") if r["at"] else "no date", "name": r["author"],
                        "rating": r["rating"], "order": "dine-in" if replies.is_dine_in(rv["order_id"]) else "delivery", "review": r["body"].strip(),
                        "held": held, "live_job": live,
                        "reply": replies.with_sign_off(text, sign_off, o["brand"]) if text else None})
    return out


def _markdown(rows: list[dict]) -> str:
    lines = ["# Reply preview (nothing was posted or saved)", ""]
    for r in rows:
        stars = f"{r['rating']:g}★" if r["rating"] is not None else "no rating"
        reply = ("_Held for a person (food safety, refund or legal wording)_" if r["held"] else
                 (r["reply"] or "_No reply: Gemini was busy or broke the rules twice; the live job tries again next run_"))
        lines += [f"### {r['outlet']} · {stars} · {r['order']} · {r['date']} · live job: {r['live_job']}",
                  f"**Review ({r['name']}):** {r['review']}", "", "**Reply:**  ", reply.replace("\n", "  \n"), ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview automatic Zomato replies without posting or saving anything")
    parser.add_argument("res_ids", nargs="+", help="Zomato res IDs")
    parser.add_argument("--reviews", type=int, default=20, help="newest reviews to read per outlet (default 20)")
    args = parser.parse_args()
    setup_logging()
    rows = preview([str(r).strip() for r in args.res_ids], max(1, min(args.reviews, 100)))
    if not rows:
        print("Nothing to preview.")
        return 1
    from core.common import PROJECT_DIR
    folder = PROJECT_DIR / "reports"
    folder.mkdir(exist_ok=True)
    path = folder / f"reply-preview-{datetime.now():%Y%m%d-%H%M}.md"
    path.write_text(_markdown(rows), encoding="utf-8")
    for r in rows:
        print(f"\n[{r['outlet']} · {r['rating']}★ · {r['order']} · {r['live_job']}] {r['review'][:200]}")
        print("  HELD for a person" if r["held"] else "  " + (r["reply"] or "(no reply)").replace("\n", "\n  "))
    print(f"\n{len(rows)} reviews; saved to {path}. Nothing was posted to Zomato or saved in the database.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
