"""Write outlet catalogs (zomato_outlets / swiggy_outlets / google_locations)."""

from dataclasses import dataclass

from .common import log
from .logins import in_use

# platform -> (table, primary key column, optional text columns besides name/city)
CATALOG_TABLES = {
    "zomato": ("zomato_outlets", "res_id", ["area"]),
    "swiggy": ("swiggy_outlets", "swiggy_id", ["area"]),
    "google": ("google_locations", "location_id", ["address", "business_account"]),
}

# Refuse to deactivate more than this share of a catalog in one run (truncated / partial API responses)
MAX_DEACTIVATE_RATIO = 0.2


@dataclass
class Outlet:
    external_id: str
    name: str
    area: str = ""
    city: str = ""
    address: str = ""
    business_account: str = ""


def _kept_by_other(cur, table: str, pk: str, ids: list[str], account_id: int, read: dict[int, set[str]]) -> set[str]:
    """Outlets several logins can see: the ids that stay with the login that has them now. A login takes an outlet from another
    working one only with a priority as high (admin, Platform accounts), and with a higher one only once a server runs its jobs,
    or nobody would read the outlet. An outlet is free when its login is off, expired, or was read in this run without it."""
    cur.execute("SELECT priority FROM platform_accounts WHERE id = %s", (account_id,))
    mine = cur.fetchone()["priority"]
    cur.execute(f"""SELECT t.{pk} AS id, t.account_id, a.priority FROM {table} t JOIN platform_accounts a ON a.id = t.account_id
                    WHERE t.{pk} = ANY(%s) AND t.account_id <> %s AND t.is_active AND a.is_active AND a.session_expired_at IS NULL""", (ids, account_id))
    held = [r for r in cur.fetchall() if r["account_id"] not in read or r["id"] in read[r["account_id"]]]
    keep = {r["id"] for r in held if r["priority"] > mine}
    wanted = {r["id"] for r in held if r["priority"] < mine}
    if wanted and not in_use(cur, account_id):
        log.warning("%s: %s outlet(s) stay with their present login: no server runs jobs for this one yet (ACCOUNTS)", table, len(wanted))
        keep |= wanted
    return keep


def upsert(cur, platform: str, outlets: list[Outlet], account_id: int, client_id: int | None = None, read: dict[int, set[str]] | None = None) -> dict:
    """Insert new ids, refresh existing ones, link all to the account.
    Empty values never overwrite known ones (e.g. Swiggy sends no city).

    read: what the logins read earlier in this run can see, {account id: ids}; see _kept_by_other.

    client_id: the account is a client's own login, so every id it can access becomes that
    client's, unless another client already owns it (left as is and reported)."""
    table, pk, extra = CATALOG_TABLES[platform]
    cols = ["name", "city", *extra]
    cur.execute(f"SELECT {pk}, client_id FROM {table} WHERE {pk} = ANY(%s)", ([o.external_id for o in outlets],))
    owners = {r[pk]: r["client_id"] for r in cur.fetchall()}
    existing = set(owners)
    keep = _kept_by_other(cur, table, pk, list(existing), account_id, read or {})
    for o in outlets:
        values = {c: (getattr(o, c) or "").strip() for c in cols}
        cur.execute(
            f"""INSERT INTO {table} ({pk}, {", ".join(cols)}, account_id, is_active, first_seen_at, last_seen_at)
                VALUES (%(id)s, {", ".join(f"%({c})s" for c in cols)}, %(acc)s, true, now(), now())
                ON CONFLICT ({pk}) DO UPDATE SET
                  {", ".join(f"{c} = COALESCE(NULLIF(EXCLUDED.{c}, ''), {table}.{c})" for c in cols)},
                  account_id = CASE WHEN %(keep)s THEN {table}.account_id ELSE EXCLUDED.account_id END, is_active = true, last_seen_at = now()""",
            {"id": o.external_id, "acc": account_id, "keep": o.external_id in keep, **values},
        )
    stats = {"outlets": len(outlets), "new": len({o.external_id for o in outlets} - existing)}
    if client_id:
        ids = [o.external_id for o in outlets]
        cur.execute(f"UPDATE {table} SET client_id = %s WHERE {pk} = ANY(%s) AND client_id IS NULL", (client_id, ids))
        stats["assigned_to_client"] = cur.rowcount
        taken = [i for i in ids if owners.get(i) not in (None, client_id)]
        if taken:
            stats["owned_by_other_client"] = len(taken)
            log.warning("%s: %s ids from this client's login already belong to another client (left unchanged): %s",
                        platform, len(taken), ", ".join(taken[:10]) + (" …" if len(taken) > 10 else ""))
    return stats


def deactivate_missing(cur, platform: str, seen: set[str], force: bool) -> dict:
    """Mark ids no account returned as inactive, within the safety limit unless forced.

    Zomato dine-in listings (is_dining) are District's: the delivery merchant login never lists them, so being "missing" from
    it says nothing about them. They are left alone; switch one off by hand in the admin if it is really gone."""
    table, pk, _ = CATALOG_TABLES[platform]
    keep = " AND NOT is_dining" if platform == "zomato" else ""
    cur.execute(f"SELECT count(*) AS n FROM {table} WHERE is_active{keep}", ())
    active = cur.fetchone()["n"]
    cur.execute(f"SELECT count(*) AS n FROM {table} WHERE is_active{keep} AND NOT ({pk} = ANY(%s))", (list(seen),))
    missing = cur.fetchone()["n"]
    if not missing:
        return {"deactivated": 0}
    if not force and missing > MAX_DEACTIVATE_RATIO * active:
        log.warning("%s: %s ids not returned by any account were left active (over %.0f%% of the catalog). "
                    "Check the accounts, then re-run with --force to deactivate them.",
                    platform, missing, MAX_DEACTIVATE_RATIO * 100)
        return {"deactivated": 0, "held_back": missing}
    cur.execute(f"UPDATE {table} SET is_active = false WHERE is_active{keep} AND NOT ({pk} = ANY(%s))", (list(seen),))
    return {"deactivated": cur.rowcount}
