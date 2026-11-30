"""Phone push notifications (the app's own opt-in), sent through Expo's push service.

A phone gets pushes only if it registered itself (push_devices: the app does it after login, once the person allowed
notifications) and the person switched that alert on. What a phone is told is limited to what its login may see: its
client, and for a manager only the assigned outlets. Three alerts: an outlet went offline in opening hours, it is back
online, and one of its best-selling items went out of stock (not every item: the top PUSH_BEST_SELLERS by quantity sold
in the last PUSH_BEST_SELLER_DAYS days at that outlet and platform).

Each (phone, thing) is logged in alert_deliveries with channel 'push', so nothing is sent twice. A phone Expo says no longer
exists is switched off. Called from notify.send(), so it runs right after the uptime / stock-out jobs find something.
"""

from collections import defaultdict

from . import config as cfg
from .common import log

EXPO_URL = "https://exp.host/--/api/v2/push/send"
BATCH = 100  # Expo accepts at most 100 messages per request
KIND_FIELD = {"offline": "offline_alerts", "online": "online_alerts", "oos": "best_seller_alerts"}
TITLE = {"offline": "Outlet offline", "online": "Back online", "oos": "Best seller out of stock"}
MAX_TRIES = 3


def _item_key(name) -> str:
    return " ".join(str(name or "").lower().split())


def best_sellers(cur, outlet_ids) -> set[tuple]:
    """{(outlet_id, platform, item key)} of each outlet's top sellers on each platform."""
    if not outlet_ids:
        return set()
    cur.execute("""SELECT outlet_id, platform, item_name FROM (
                       SELECT outlet_id, platform, item_name,
                              row_number() OVER (PARTITION BY outlet_id, platform ORDER BY sum(quantity) DESC) AS rn
                       FROM item_sales_daily WHERE outlet_id = ANY(%s) AND day >= current_date - %s
                       GROUP BY outlet_id, platform, item_name HAVING sum(quantity) > 0) t
                   WHERE rn <= %s""", (list(outlet_ids), cfg.integer("PUSH_BEST_SELLER_DAYS", 30), cfg.integer("PUSH_BEST_SELLERS", 10)))
    return {(r["outlet_id"], r["platform"], _item_key(r["item_name"])) for r in cur.fetchall()}


def sees(device: dict, outlet_id: int, client_id: int) -> bool:
    """Whether this phone's login may see this outlet."""
    if device["client_id"] != client_id:
        return False
    return device["role"] != "manager" or outlet_id in (device["outlet_ids"] or [])


def expo_send(messages: list[dict], post=None) -> list[dict]:
    """Send in batches of 100; one ticket per message, in order: {'status': 'ok'} or {'status': 'error', 'message', 'details'}."""
    import requests

    post = post or requests.post
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    token = cfg.text("EXPO_ACCESS_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    tickets = []
    for i in range(0, len(messages), BATCH):
        chunk = messages[i:i + BATCH]
        try:
            resp = post(EXPO_URL, json=chunk, headers=headers, timeout=cfg.integer("PUSH_TIMEOUT_SEC", 15))
            resp.raise_for_status()
            data = resp.json().get("data") or []
            tickets += data if len(data) == len(chunk) else [{"status": "error", "message": "unexpected answer from Expo"}] * len(chunk)
        except Exception as e:  # the whole batch failed: each message is retried on a later run
            tickets += [{"status": "error", "message": f"{type(e).__name__}: {str(e)[:150]}"}] * len(chunk)
    return tickets


def deliver(cur, events: list[dict], outlets: dict, now, compose, dry_run: bool = False, post=None) -> dict:
    """Push the new offline / online / best-seller events to every phone that should hear of them.
    compose(kind, events, outlets) -> (title, body) is notify's own wording, so push says what WhatsApp and email say."""
    stats = {"push_messages": 0, "push_sent": 0, "push_failed": 0}
    events = [e for e in events if e["kind"] in KIND_FIELD]
    if not events:
        return stats
    if any(e["kind"] == "oos" for e in events):
        top = best_sellers(cur, {e["outlet_id"] for e in events if e["kind"] == "oos"})
        events = [e for e in events if e["kind"] != "oos" or (e["outlet_id"], e["platform"], _item_key(e.get("item"))) in top]
    if not events:
        return stats
    client_ids = {outlets[e["outlet_id"]]["client_id"] for e in events}
    cur.execute("""SELECT d.id, d.token, d.offline_alerts, d.online_alerts, d.best_seller_alerts, cu.client_id, cu.role,
                          ARRAY(SELECT brandoutlet_id FROM client_user_outlets WHERE clientuser_id = cu.id) AS outlet_ids
                   FROM push_devices d JOIN client_users cu ON cu.user_id = d.user_id JOIN auth_user u ON u.id = d.user_id
                   WHERE d.is_active AND u.is_active AND cu.client_id = ANY(%s)""", (list(client_ids),))
    devices = cur.fetchall()
    if not devices:
        return stats
    cur.execute("SELECT address, ref, status, count(*) AS n FROM alert_deliveries WHERE channel = 'push' AND ref = ANY(%s) GROUP BY 1, 2, 3",
                ([e["ref"] for e in events],))
    done = {(x["address"], x["ref"], x["status"]): x["n"] for x in cur.fetchall()}
    outbox = []  # (device, kind, events, message)
    for d in devices:
        for kind, field in KIND_FIELD.items():
            if not d[field]:
                continue
            todo = [e for e in events if e["kind"] == kind and sees(d, e["outlet_id"], outlets[e["outlet_id"]]["client_id"])
                    and not done.get((d["token"], e["ref"], "sent")) and done.get((d["token"], e["ref"], "failed"), 0) < MAX_TRIES]
            if todo:
                title, body = compose(kind, todo, outlets)
                outbox.append((d, kind, todo, {"to": d["token"], "title": title, "body": body, "sound": "default", "channelId": "alerts",
                                                "data": {"kind": kind, "outlet_ids": sorted({e["outlet_id"] for e in todo})}}))
    stats["push_messages"] = len(outbox)
    if dry_run or not outbox:
        for d, kind, todo, m in outbox if dry_run else []:
            log.info("push (dry run) %s: %s · %s", d["token"][:24], m["title"], m["body"])
        return stats
    tickets = expo_send([m for _, _, _, m in outbox], post=post)
    for (d, kind, todo, m), t in zip(outbox, tickets):
        ok = t.get("status") == "ok"
        error = "" if ok else f"{t.get('message', 'error')}"[:300]
        if not ok and (t.get("details") or {}).get("error") == "DeviceNotRegistered":
            cur.execute("UPDATE push_devices SET is_active = false WHERE id = %s", (d["id"],))  # uninstalled or permission withdrawn
        for e in todo:
            cur.execute("""INSERT INTO alert_deliveries (recipient_id, client_id, kind, ref, channel, address, status, summary, error, created_at)
                           VALUES (NULL, %s, %s, %s, 'push', %s, %s, %s, %s, now())""",
                        (d["client_id"], kind, e["ref"], d["token"], "sent" if ok else "failed", m["title"][:200], error))
        stats["push_sent" if ok else "push_failed"] += 1
        log.info("push %s to %s: %s%s", kind, d["token"][:24], m["title"], "" if ok else f" FAILED {error}")
    return stats
