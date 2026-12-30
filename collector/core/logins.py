"""Which login, and so which server, reads an outlet.

Every catalog outlet belongs to one platform login (its account_id). A server works on the outlets of the logins in its own
ACCOUNTS line and leaves the rest to the server that has theirs, so two servers can run the same jobs, one team each:

    server 1   ACCOUNTS=zomato:main,zomato:third,...   SHARED_ACCOUNTS=zomato:second
    server 2   ACCOUNTS=zomato:second

SHARED_ACCOUNTS: logins another server runs the jobs for, but which this server still logs in (`session`) and lists (`outlets`).
The outlets job must read every login in one go to know which outlets are really gone.

Each scheduled pass leaves a line in collector_runs (server, job, login), so the daily health check can say when a login's
outlets are read by no server, or by two."""

import platform as _host
from datetime import timedelta

from . import config as cfg, db
from .common import log

SHARED_TASKS = ("session", "outlets")  # the only jobs SHARED_ACCOUNTS adds logins to
# jobs that read each outlet through its own login: with two servers, every one of them must run for every login
PER_LOGIN = ("business", "complaints", "item_sales", "menu_score", "offline_hours", "orders", "payouts", "rejected_orders", "replies",
             "reviews", "stockouts", "timings", "today_sales", "uptime")
SEEN_HOURS = 30  # a daily job, plus time for a late run
IN_USE_HOURS = 72


def keep_mine(cur, platform: str, accs, stores: list, what: str) -> list:
    """The stores this run should read: those of its own logins (`accs`: account rows). An outlet no working login owns (new, or
    its login was switched off) goes to the run that has the platform's first login, so exactly one server tries it."""
    mine = {a["id"] for a in accs}
    if cfg.only_res_ids():  # someone named the outlets: run.py already picked their logins, or --account did
        return stores
    if all(s["account_id"] in mine for s in stores):
        return stores
    cur.execute("SELECT id, label, client_id FROM platform_accounts WHERE platform_id = %s AND is_active ORDER BY id", (platform,))
    rows = cur.fetchall()
    active = {r["id"]: r["label"] for r in rows}
    first = next((r["id"] for r in rows if not r["client_id"]), None)  # ours, not a client's own login
    has_first = first is None or first in mine
    kept, left = [], {}
    for s in stores:
        owner = s["account_id"]
        if owner in mine or (owner not in active and has_first):
            kept.append(s)
        else:
            name = active.get(owner, "no login")
            left[name] = left.get(name, 0) + 1
    if left:
        log.info("%s: %s outlet(s) left to the server that has their login (%s)", what, sum(left.values()),
                 ", ".join(f"{k} {n}" for k, n in sorted(left.items())))
    return kept


def owners(platform: str, res_ids: set[str]) -> list[str]:
    """The logins these outlets belong to, for a run that names its outlets (--res-id, Sync past data): it can come from any
    server, as sessions are in the database. Zomato only; logins whose session is a file on some machine are left out."""
    if platform != "zomato" or not res_ids:
        return []
    with db.transaction() as cur:
        cur.execute("""SELECT DISTINCT a.id, a.label FROM zomato_outlets z JOIN platform_accounts a ON a.id = z.account_id
                       WHERE z.res_id = ANY(%s) AND a.is_active AND a.credentials_ref LIKE 'db:session%%' ORDER BY a.id""", (sorted(res_ids),))
        return [r["label"] for r in cur.fetchall()]


def record(platform: str, task: str, accounts: list[str]) -> None:
    """Note that this server runs this job for these logins. Never lets a job fail."""
    if platform != "zomato" or task not in PER_LOGIN or not accounts:
        return
    try:
        with db.transaction() as cur:
            for label in accounts:
                cur.execute("""INSERT INTO collector_runs (server, platform, task, label, ran_at) VALUES (%s, %s, %s, %s, now())
                               ON CONFLICT (server, platform, task, label) DO UPDATE SET ran_at = now()""", (_host.node()[:100], platform, task, label))
    except Exception as e:  # noqa: BLE001  e.g. the site has not made the table yet
        log.warning("could not note this run of %s %s: %s", platform, task, str(e).splitlines()[0])


def problems(cur, now) -> list[str]:
    """What is wrong with who reads what, in plain words: a login whose outlets no server reads for some job, or two servers do."""
    cur.execute("""SELECT server, task, label, ran_at FROM collector_runs WHERE platform = 'zomato' AND ran_at > %s""", (now - timedelta(days=14),))
    runs = cur.fetchall()
    cur.execute("""SELECT a.label, count(DISTINCT bo.id) AS n FROM platform_accounts a JOIN zomato_outlets z ON z.account_id = a.id AND z.is_active
                   JOIN brand_outlets bo ON bo.zomato_res_id = z.res_id AND bo.is_active
                   WHERE a.platform_id = 'zomato' AND a.is_active GROUP BY a.label ORDER BY a.label""")
    outlets = {r["label"]: r["n"] for r in cur.fetchall()}
    recent = [r for r in runs if r["ran_at"] > now - timedelta(hours=SEEN_HOURS)]
    out = []
    for task in sorted({r["task"] for r in runs}):  # a job nobody has run for two weeks is switched off, not broken
        for label, n in outlets.items():
            servers = sorted({r["server"] for r in recent if r["task"] == task and r["label"] == label})
            if not servers:
                out.append(f"Zomato {task}: no server read login '{label}' in the last {SEEN_HOURS} hours ({n} outlets)")
            elif len(servers) > 1:
                out.append(f"Zomato {task}: login '{label}' is read by {len(servers)} servers ({', '.join(servers)}); keep one")
    return out


def in_use(cur, account_id: int) -> bool:
    """Whether some server runs jobs for this login. True when that cannot be told (nothing noted yet for any login)."""
    cur.execute("SELECT to_regclass('collector_runs') IS NOT NULL AS ok")
    if not cur.fetchone()["ok"]:
        return True
    cur.execute("""SELECT count(*) AS any_run, count(*) FILTER (WHERE r.label = a.label) AS its FROM collector_runs r, platform_accounts a
                   WHERE a.id = %s AND r.platform = a.platform_id AND r.ran_at > now() - make_interval(hours => %s)""", (account_id, IN_USE_HOURS))
    r = cur.fetchone()
    return not r["any_run"] or bool(r["its"])
