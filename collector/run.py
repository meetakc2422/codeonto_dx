"""Codeonto collector: every job that talks to an external platform.

    python run.py zomato session --account codeonto
    python run.py swiggy session --account mn --account ggn
    python run.py swiggy outlets --account mn --account ggn   # accessible outlets -> swiggy_outlets
    python run.py all session                      # every account in ACCOUNTS
    python run.py all outlets                      # every account in ACCOUNTS
    python run.py all session --daily-at 06:00     # keep running, repeat daily
    python run.py all session --check              # validate .env only, no external calls
    python run.py worker                           # keep running: do login refreshes staff ask for on the Sessions page
    python run.py zomato rejected_orders --every 3   # rejected / timed-out orders -> alert (only for clients that ticked it)
    python run.py alerts send --every 15           # WhatsApp/email: low reviews, payout problems, ad spikes
    python run.py all offers --seed               # once: save the coupons running now as the expected list (then edit it in admin)
    python run.py all offers --every 120          # live coupons on both apps, mails ops when an expected one is missing
    python run.py all menus                       # menus of the restaurants picked on the site, mails ops what was lost
    python run.py alerts health                    # daily: email ops the outlets whose data stopped arriving
    python run.py swiggy payouts --start 2026-10-01 --end 2026-11-09   # one-off: these dates instead of the usual window
    python run.py zomato business --res-id 22222916 --start 2026-06-01 # one-off: only these outlets
                                                   # (offline and stock-out alerts go out from those jobs)
"""

import argparse
import importlib
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

# Always run inside the collector's own virtualenv (it has Playwright, Google auth, psycopg),
# even when started with some other `python`.
_VENV = Path(__file__).resolve().parent / ".venv"
_VENV_PYTHON = _VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if _VENV_PYTHON.exists() and Path(sys.prefix).resolve() != _VENV.resolve():
    if os.name == "nt":  # Windows has no real exec: run the venv's python as a child and pass its exit code on
        import subprocess
        sys.exit(subprocess.call([str(_VENV_PYTHON), *sys.argv]))
    os.execv(str(_VENV_PYTHON), [str(_VENV_PYTHON), *sys.argv])

from core.common import ConfigError, log, session_path, setup_logging  # noqa: E402

# platform -> task -> module with config(account) and either run(account, headless) for
# per-account jobs or run_all(accounts, headless, force) for jobs that need every account
# at once (e.g. outlets, to know what disappeared). Add a job: one module + one line here.
TASKS = {
    "zomato": {"session": "zomato.session", "outlets": "zomato.outlets", "reviews": "zomato.reviews", "stockouts": "zomato.stockouts", "uptime": "zomato.uptime", "payouts": "zomato.payouts", "business": "zomato.business", "timings": "zomato.timings", "replies": "zomato.replies", "complaints": "zomato.complaints", "item_sales": "zomato.item_sales", "ratings": "zomato.ratings", "orders": "zomato.orders", "offline_hours": "zomato.offline_hours", "today_sales": "zomato.today_sales", "rejected_orders": "zomato.rejected_orders", "menu_score": "zomato.menu_score", "dining": "zomato.dining", "dining_reviews": "zomato.dining_reviews", "dining_payouts": "zomato.dining_payouts", "dining_menu": "zomato.dining_menu", "dining_cycles": "zomato.dining_cycles", "offers": "zomato.offers", "menus": "zomato.menus", "partner_offers": "zomato.partner_offers"},
    "swiggy": {"session": "swiggy.session", "outlets": "swiggy.outlets", "reviews": "swiggy.reviews", "stockouts": "swiggy.stockouts", "orders": "swiggy.orders", "business": "swiggy.business", "business_yesterday": "swiggy.business_yesterday", "today_sales": "swiggy.today_sales", "payouts": "swiggy.payouts", "complaints": "swiggy.complaints", "ratings": "swiggy.ratings", "replies": "swiggy.replies", "offers": "swiggy.offers", "menus": "swiggy.menus", "partner_offers": "swiggy.partner_offers", "cart_offers": "swiggy.cart_offers"},
    "alerts": {"send": "core.notify", "health": "core.health", "odd": "core.odd_data", "tags": "core.review_tags"},
    "google": {"session": "google_business.session", "outlets": "google_business.outlets", "reviews": "google_business.reviews", "replies": "google_business.replies", "performance": "google_business.performance", "profile": "google_business.profile"},
}


def configured_accounts(task: str = "") -> list[tuple[str, str]]:
    """ACCOUNTS=zomato:main,swiggy:mn,swiggy:ggn,google:agency
    A star takes every active account of that platform from the database (google:* includes clients who connected
    Google from the dashboard).
    `session` and `outlets` also take SHARED_ACCOUNTS: logins whose other jobs run on another server (see core/logins.py)."""
    from core.logins import SHARED_TASKS

    pairs = []
    shared = os.getenv("SHARED_ACCOUNTS", "") if task in SHARED_TASKS else ""
    for item in f"{os.getenv('ACCOUNTS', '')},{shared}".split(","):
        if ":" in item:
            platform, account = (s.strip() for s in item.split(":", 1))
            if platform not in TASKS:
                raise ConfigError(f"Unknown platform '{platform}' in ACCOUNTS")
            if account == "*":
                from core import db
                with db.transaction() as cur:
                    cur.execute("SELECT label FROM platform_accounts WHERE platform_id = %s AND is_active ORDER BY label", (platform,))
                    pairs += [(platform, r["label"]) for r in cur.fetchall()]
            else:
                pairs.append((platform, account))
    if not pairs:
        raise ConfigError("ACCOUNTS is empty, e.g. ACCOUNTS=zomato:main,swiggy:mn")
    return list(dict.fromkeys(pairs))


def _module(platform: str, task: str):
    return importlib.import_module(TASKS[platform][task])


def _crash_alert(what: str, e: Exception) -> None:
    """Email ops that a job crashed (at most once an hour per job, via ALERT_OPS_EMAILS); never let the alert itself fail."""
    try:
        from core import alerts
        alerts.incident(f"{what} crashed", f"{type(e).__name__}: {str(e)[:400]}",
                        "Check this job's window or log on the collector server; it retries on its next cycle.")
    except Exception:
        log.exception("could not send the crash alert for %s", what)


class _ErrorWatch:
    """Collects the ERROR lines a job logs while it runs. Jobs catch most problems themselves (one store, one
    account) and carry on, so without this a job could fail every run and nobody would hear about it. On exit,
    if the job logged errors and did not already send its own alert, ops get one mail (once an hour per job)."""

    def __init__(self, what: str):
        import logging

        self.what, self.lines = what, []
        handler = logging.Handler(logging.ERROR)
        handler.emit = lambda record: self.lines.append(record.getMessage().splitlines()[0][:300])
        self.handler = handler

    def __enter__(self):
        from core import alerts

        self.before = alerts.incident_calls
        log.addHandler(self.handler)
        return self

    def __exit__(self, *exc):
        log.removeHandler(self.handler)
        try:
            from core import alerts

            if self.lines and alerts.incident_calls == self.before:
                shown = list(dict.fromkeys(self.lines))[:5]
                alerts.incident(f"{self.what} had errors", f"{len(self.lines)} error(s) this run: " + " | ".join(shown),
                                "Check this job's window or log on the collector server; it runs again on its next cycle.")
        except Exception:
            log.exception("could not send the error alert for %s", self.what)
        return False


RATE_LIMITED = {"last_run": False}  # whether the last run_jobs() had requests a platform kept refusing with 429


def run_jobs(jobs: list[tuple[str, str]], task: str, headless: bool, force: bool = False) -> bool:
    ok, RATE_LIMITED["last_run"] = True, False
    for platform in dict.fromkeys(p for p, _ in jobs):
        with _ErrorWatch(f"{platform} {task}"):
            ok = _run_platform(platform, task, [a for p, a in jobs if p == platform], headless, force) and ok
            if _rate_limit_report(f"{platform} {task}"):
                RATE_LIMITED["last_run"] = True
    return ok


def _rate_limit_report(what: str) -> bool:
    """After a job: True when a platform kept refusing with 429 (too many requests) even after core.net waited it out.
    Jobs skip the refused outlet and carry on, so this is where it gets loud: one ERROR line and one email to ops, with
    the job's name in the subject (at most once an hour per job)."""
    from core import alerts, net

    gave_up, seen = net.take_gave_up()
    if not gave_up:
        if seen:
            log.info("%s: %s rate limit answer(s) (429) this run, all got past by waiting", what, seen)
        return False
    platforms = sorted({g["platform"] for g in gave_up})
    first = next((g for g in gave_up if not g["message"].startswith("skipped")), gave_up[0])
    rerun = cfg_rerun_minutes()
    log.error("RATE LIMIT %s: %s request(s) still refused after waiting (%s 429 answers in all); data for them is missing "
              "until a later run gets it", what, len(gave_up), seen)
    try:
        alerts.incident(f"{' / '.join(p.title() for p in platforms)} rate limit (429): {what}",
                        f"{len(gave_up)} request(s) were still refused with 429 (too many requests) after waiting and asking "
                        f"again ({seen} 429 answers in all this run). First: {first['what']}: {first['message']}. "
                        "The job skipped what was refused, so those outlets' numbers are missing until a later run fetches them.",
                        (f"Nothing, if it clears: a one-off run tries again by itself in {rerun} minutes, and every job runs again "
                         "on its schedule. " if rerun else "") +
                        "If this mail keeps coming, the job asks too often: space its runs out or lower its workers.")
    except Exception:
        log.exception("could not send the rate limit alert for %s", what)
    return True


def cfg_rerun_minutes() -> int:
    from core import config as cfg

    return cfg.integer("RATE_LIMIT_RERUN_MIN", 15)


NOTE_RUNS = {"on": False}  # main() switches it on for a server's own scheduled logins, not for --account or named outlets


def _run_platform(platform: str, task: str, accounts: list[str], headless: bool, force: bool) -> bool:
    module = _module(platform, task)
    if NOTE_RUNS["on"]:
        from core import logins
        logins.record(platform, task, accounts)
    if hasattr(module, "run_all"):
        try:
            return module.run_all(accounts, headless=headless, force=force)
        except Exception as e:
            log.exception("%s %s crashed: %s", task, platform, e)
            _crash_alert(f"{platform} {task}", e)
            return False
    ok = True
    for account in accounts:
        try:
            ok = module.run(account, headless=headless) and ok
        except Exception as e:  # one account failing must not stop the rest
            log.exception("%s %s/%s crashed: %s", task, platform, account, e)
            _crash_alert(f"{platform} {task} ({account})", e)
            if isinstance(e, PermissionError) and "expired" in str(e).lower():
                from core.db import mark_session_expired_by_label
                mark_session_expired_by_label(platform, account, f"{platform} {task}: {e}")
            ok = False
    return ok


def check(jobs: list[tuple[str, str]], task: str) -> bool:
    ok = True
    for platform, account in jobs:
        try:
            _module(platform, task).config(account)
            path = session_path(platform, account)
            age = (f"session refreshed {datetime.fromtimestamp(path.stat().st_mtime):%Y-%m-%d %H:%M}"
                   if path.exists() else "no session file yet")
            log.info("OK  %s %s/%s (%s)", task, platform, account, age)
        except ConfigError as e:
            log.error("BAD %s %s/%s: %s", task, platform, account, e)
            ok = False
    return ok


def _current(jobs: list[tuple[str, str]], reread) -> list[tuple[str, str]]:
    """The jobs for this pass: accounts listed as platform:* are read again, so one connected or switched off since the
    last pass is picked up without a restart. The previous list when they cannot be read."""
    if not reread:
        return jobs
    try:
        return reread() or jobs
    except Exception as e:  # noqa: BLE001  e.g. the database is briefly away
        log.warning("could not read the account list again, using the last one: %s", e)
        return jobs


def run_daily(at: str, jobs, task: str, headless: bool, reread=None) -> None:
    hour, minute = (int(x) for x in at.split(":"))
    while True:
        now = datetime.now()
        nxt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        log.info("Next %s run at %s", task, nxt.strftime("%Y-%m-%d %H:%M"))
        time.sleep((nxt - now).total_seconds())
        jobs = _current(jobs, reread)
        run_jobs(jobs, task, headless)


def main() -> int:
    all_tasks = sorted({t for tasks in TASKS.values() for t in tasks})
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("platform", choices=[*TASKS, "all", "worker"])
    parser.add_argument("task", nargs="?", default="session", choices=all_tasks, help="default: session")
    parser.add_argument("--account", action="append", help="Account name (repeatable), e.g. main, mn, ggn")
    parser.add_argument("--headless", action="store_true", help="Run browsers without a window (servers)")
    parser.add_argument("--daily-at", metavar="HH:MM", help="Run now, then every day at this time")
    parser.add_argument("--every", metavar="MINUTES", type=int, help="Run now, then repeat every N minutes (e.g. stockouts)")
    parser.add_argument("--once", action="store_true", help="stockouts, uptime: run a single pass instead of repeating every 5 minutes")
    parser.add_argument("--check", action="store_true", help="Validate configuration only; no external calls")
    parser.add_argument("--force", action="store_true",
                        help="outlets: allow deactivating more than 20%% of a catalog in one run. zomato payouts: read paid, already checked payouts again. zomato business: read outlets that already have yesterday")
    parser.add_argument("--start", "--from", dest="start", metavar="YYYY-MM-DD",
                        help="business, item_sales, complaints, payouts, dining_cycles, swiggy reviews: start of the dates to fetch")
    parser.add_argument("--end", "--to", dest="end", metavar="YYYY-MM-DD", help="end of the dates to fetch (default: the job's usual end)")
    parser.add_argument("--seed", action="store_true", help="offers: save what is running now as each outlet's expected coupons (adds only, sends no alert)")
    parser.add_argument("--dry-run", action="store_true", help="swiggy business_yesterday: ask for a few outlets and print what came back; save nothing")
    parser.add_argument("--show-raw", action="store_true", help="swiggy or zomato offers: read the outlets given by --res-id and print the shape of the offers in the reply (no values from your login); saves nothing")
    parser.add_argument("--res-id", action="append", help="only these outlets (repeatable or comma separated)")
    args = parser.parse_args()
    setup_logging()
    from datetime import date as _date

    for flag, value, env in (("--start", args.start, "BACKFILL_FROM"), ("--end", args.end, "BACKFILL_TO")):
        if value:
            try:
                _date.fromisoformat(value)
            except ValueError:
                parser.error(f"{flag} must be YYYY-MM-DD, got '{value}'")
            os.environ[env] = value
    if args.start and args.end and args.start > args.end:
        parser.error("--start is after --end")
    if args.dry_run:
        os.environ["SWIGGY_T1_DRY_RUN"] = "1"
    if args.show_raw:
        os.environ["SHOW_RAW"] = "1"
    if args.seed:
        os.environ["OFFERS_SEED"] = "1"
    if args.res_id:
        os.environ["ONLY_RES_IDS"] = ",".join(x.strip() for v in args.res_id for x in v.split(",") if x.strip())

    if args.platform == "worker":  # long-running: picks up refresh requests from the site
        from core import worker
        return worker.main(headless=args.headless, once=args.once)

    reread = None  # how to list the accounts again before a repeat (not for --account or alerts)
    try:
        if args.platform == "alerts":  # not tied to a platform login
            if args.task not in TASKS["alerts"]:
                parser.error("alerts has one task: send (e.g. `python run.py alerts send --every 15`)")
            jobs = [("alerts", "-")]
        elif args.platform == "all":
            def reread():
                return [(p, a) for p, a in configured_accounts(args.task) if args.task in TASKS[p]]
            jobs = reread()
        else:
            if args.task not in TASKS[args.platform]:
                parser.error(f"{args.platform} has no '{args.task}' task (has: {', '.join(TASKS[args.platform])})")
            # a run for named outlets uses the logins they belong to, whichever server it is started on
            from core import config as _cfg, logins as _logins
            by_owner = args.task in _logins.PER_LOGIN and not args.account and not args.check
            named = [(args.platform, a) for a in _logins.owners(args.platform, _cfg.only_res_ids())] if by_owner else []
            def listed():
                return named or [(args.platform, a) for p, a in configured_accounts(args.task) if p == args.platform]
            jobs = [(args.platform, a) for a in args.account] if args.account else listed()
            if not jobs:
                parser.error(f"No {args.platform} account: pass --account or add {args.platform}:<name> to ACCOUNTS")
            reread = None if args.account else listed
    except ConfigError as e:
        log.error("%s", e)
        return 2

    if args.check:
        return 0 if check(jobs, args.task) else 1
    if args.task in ("stockouts", "uptime", "rejected_orders") and not args.every and not args.once:
        args.every = 5  # live monitors: repeat unless told otherwise
    NOTE_RUNS["on"] = not args.account and not os.getenv("ONLY_RES_IDS")
    started = time.time()
    try:
        ok = run_jobs(jobs, args.task, args.headless, args.force)
    except Exception as e:  # a repeating job must reach its loop even if the first pass crashes
        if not args.every:
            raise
        ok = False
        log.exception("%s run crashed, will retry next cycle: %s", args.task, e)
        _crash_alert(args.task, e)
    rerun = cfg_rerun_minutes()
    if RATE_LIMITED["last_run"] and rerun and not args.every and not args.daily_at:
        # a one-off run (the daily jobs): a platform kept refusing some requests; give it time to cool down, then run once
        # more, which fetches what is still missing (jobs save per outlet and day, so what was saved is just saved again)
        log.warning("RATE LIMIT %s: running once more in %s min for what was refused", args.task, rerun)
        time.sleep(rerun * 60)
        ok = run_jobs(jobs, args.task, args.headless, args.force)
    while args.every:
        # fixed cadence: wait out the rest of the interval, so a slow pass does not push the next one later
        wait = max(5.0, args.every * 60 - (time.time() - started))
        log.info("Next %s run in %.1f min", args.task, wait / 60)
        time.sleep(wait)
        started = time.time()
        try:
            jobs = _current(jobs, reread)
            run_jobs(jobs, args.task, args.headless, args.force)
        except Exception as e:
            log.exception("%s run crashed, will retry next cycle: %s", args.task, e)
            _crash_alert(args.task, e)
    if args.daily_at:
        run_daily(args.daily_at, jobs, args.task, args.headless, reread)
    return _exit_code(ok, RATE_LIMITED["last_run"])


def _exit_code(ok: bool, rate_limited: bool = False) -> int:
    """0 all done, 2 done except outlets that were skipped on purpose (already emailed), 1 failed,
    3 a platform kept refusing with 429 (rate limit) even after waiting and running again (already emailed)."""
    from core.common import SKIPPED
    if SKIPPED:
        log.warning("%s outlet(s) were skipped: %s", len(SKIPPED), "; ".join(SKIPPED[:10]))
    if rate_limited:
        return 3
    if not ok:
        return 1
    return 2 if SKIPPED else 0


if __name__ == "__main__":
    sys.exit(main())
