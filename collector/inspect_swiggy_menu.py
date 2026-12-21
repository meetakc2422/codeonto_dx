"""Show how one store's Swiggy partner menu splits into in stock, out of stock, and switched off, to see what the stock-out
rule counts and what it ignores.

    .venv\\Scripts\\python inspect_swiggy_menu.py <swiggy_id> ["Farm House"] [login]

Without an item name: counts, plus the names of items that are switched off the menu (enabled 0), which the rule ignores.
With a name: that item's entry as Swiggy sends it (only that item). Read only: nothing is saved."""

import json
import sys

import requests

from core import config as cfg, db
from core.common import setup_logging
from swiggy import stockouts


def _menu(token: str, swiggy_id: str) -> dict:
    resp = requests.get(stockouts.MENU_URL.format(id=swiggy_id), params={"disabled": "true", "item_slots": "true", "tickets": "true"},
                        headers={"accesstoken": token, "Accept": "*/*", "Origin": stockouts.ORIGIN, "Referer": stockouts.ORIGIN + "/",
                                 "User-Agent": cfg.user_agent()}, timeout=30)
    if resp.status_code in (401, 403):
        raise PermissionError(f"login refused ({resp.status_code})")
    resp.raise_for_status()
    menu = (resp.json().get("data") or {}).get("menu")
    if menu is None:
        raise RuntimeError("no menu in the answer")
    return menu


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    swiggy_id, wanted = sys.argv[1], (sys.argv[2].strip().lower() if len(sys.argv) > 2 else "")
    labels = [sys.argv[3]] if len(sys.argv) > 3 else ["mn", "ggn", "main"]
    setup_logging()
    menu, used = None, None
    for label in labels:
        try:
            with db.transaction() as cur:
                acc = db.get_account(cur, "swiggy", label)
            menu = _menu(db.load_credentials(acc).get("access_token"), swiggy_id)
            used = label
            break
        except Exception as e:  # noqa: BLE001
            print(f"login '{label}': {type(e).__name__}: {str(e)[:100]}")
    if menu is None:
        sys.exit("No login could read this store's menu. Pass the login name as the third argument.")
    items = [w.get("item") or {} for w in menu.get("items_vo") or []]
    on = [i for i in items if i.get("enabled") and i.get("active") is not False]
    off = [i for i in items if not (i.get("enabled") and i.get("active") is not False)]
    out = [i for i in on if i.get("in_stock") in (0, False)]
    if not wanted:
        print(f"store {swiggy_id} (login {used}): {len(items)} items in the menu answer")
        print(f"  on the menu and in stock : {len(on) - len(out)}")
        print(f"  on the menu, OUT of stock: {len(out)}   <- counted as stock-outs")
        print(f"  switched off the menu    : {len(off)}   <- ignored by the rule")
        for i in off[:60]:
            print(f"     off: {(i.get('name') or '')[:60]}")
        return
    found = [i for i in items if (i.get("name") or "").strip().lower() == wanted]
    print(f"{len(found)} listing(s) named '{sys.argv[2]}' at store {swiggy_id}")
    for n, i in enumerate(found, 1):
        keep = {k: i.get(k) for k in ("name", "enabled", "active", "in_stock", "availability", "category", "price") if k in i}
        print(f"\n--- listing {n} ---\n" + json.dumps(keep, indent=1, ensure_ascii=False)[:3000])
        state = "switched OFF the menu (ignored by the rule)" if i in off else "OUT of stock (counted)" if i in out else "in stock"
        print("The rule treats it as:", state)


if __name__ == "__main__":
    main()
