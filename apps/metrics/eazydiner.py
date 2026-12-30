"""EazyDiner's offers for our dining outlets, next to District's on the Slots & offers page and in the dining slots report.

Each outlet is linked to its EazyDiner page by staff. run() is called by `send_internal_reports` (cron, every 5 minutes) and reads each
outlet every 15 minutes, like District's, a third of them at a time, from what the EazyDiner app shows anyone without a login: the offers that need a booking and
the walk-in ones. Bank card offers are not kept: they are EazyDiner's own, the same everywhere."""

import logging
import re
import time
from datetime import timedelta

import requests
from django.db.models import F
from django.utils import timezone as djtz

from .models import EazyDinerOutlet

log = logging.getLogger(__name__)
URL = "https://force.eazydiner.com/5.4/restaurants/{}?medium=android"
HEADERS = {"Medium": "Android", "appVersion": "6.10.11", "Build": "421", "osVersion": "14", "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 14)"}
PAGE = re.compile(r"^(?:https?://)?(?:www\.)?eazydiner\.com/([a-z-]+/[a-z0-9-]+-\d{3,})/?(?:[?#].*)?$", re.I)
EVERY = timedelta(minutes=13)    # with a run every 5 minutes: read again on the third one, 15 minutes later
FRESH = timedelta(minutes=45)    # an older reading is not quoted in the report, the same as District's
PER_RUN, MOST, PAUSE_SEC = 8, 40, 1.5
GIVE_UP = 3                      # failures in a row: EazyDiner is down or refusing us, so leave it alone until the next run


def code_of(link: str) -> str | None:
    """'delhi-ncr/drums-of-heaven-green-park-110911' from a page link; None when it is not a restaurant's page."""
    m = PAGE.match(link.strip())
    return m.group(1).lower() if m else None


def parse(data: dict) -> dict:
    """{"name", "offers": [{kind booking|walkin, title, left}]}. left: how many are left, when EazyDiner says so (it mostly doesn't)."""
    offers, block = [], data.get("offers") or {}
    for key, kind in (("deals", "booking"), ("walk_in_offers", "walkin")):
        for x in block.get(key) or []:
            title, left = re.sub(r"\s+", " ", str(x.get("title") or "")).strip(), x.get("inventory")
            if title:
                offers.append({"kind": kind, "title": title, "left": left if isinstance(left, int) and not isinstance(left, bool) else None})
    return {"name": str((data.get("restaurant_details") or {}).get("name") or ""), "offers": offers}


def link(outlet, code: str) -> EazyDinerOutlet:
    """Tie an outlet to its page. A changed page starts empty: another restaurant's old offers are not this one's."""
    row, _ = EazyDinerOutlet.objects.get_or_create(outlet=outlet, defaults={"code": code})
    if row.code != code:
        row.code, row.name, row.offers, row.read_at, row.tried_at, row.error = code, "", [], None, None, ""
        row.save()
    return row


def read(row: EazyDinerOutlet) -> str:
    """Read one outlet now and save it. A failed reading keeps the last offers and says why. Returns the error, or ""."""
    error = ""
    try:
        r = requests.get(URL.format(row.code), headers=HEADERS, timeout=15)
        r.raise_for_status()
        data = r.json().get("data")
        if not isinstance(data, dict) or not data.get("restaurant_details"):
            raise ValueError("EazyDiner has no restaurant at this link")
        got = parse(data)
        row.name, row.offers, row.read_at = got["name"][:200], got["offers"], djtz.now()
    except (requests.RequestException, ValueError, AttributeError, TypeError) as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        error = f"EazyDiner answered {status}" if status else str(e)[:200] if type(e) is ValueError else f"EazyDiner could not be read ({type(e).__name__})"
        log.warning("eazydiner %s: %s", row.code, error)
    row.error, row.tried_at = error, djtz.now()
    row.save()
    return error


def run(now=None, dry_run: bool = False) -> list[str]:
    now = now or djtz.now()
    linked = EazyDinerOutlet.objects.filter(outlet__is_active=True, outlet__brand__is_active=True, outlet__brand__client__is_active=True)
    share = min(max(PER_RUN, linked.count() // 3 + 1), MOST)  # everyone gets a turn within three runs
    due = linked.exclude(tried_at__gt=now - EVERY).order_by(F("tried_at").asc(nulls_first=True))
    rows, said, failed = list(due[:share]), [], 0
    for i, row in enumerate(rows):
        if dry_run:
            said.append(f"EazyDiner: would read {row.code}")
            continue
        if i:
            time.sleep(PAUSE_SEC)
        error = read(row)
        failed = failed + 1 if error else 0
        if error:
            said.append(f"EazyDiner {row.code}: {error}")
        if failed == GIVE_UP:
            said.append("EazyDiner: stopped for now after 3 failures in a row")
            break
    return said


def shown(row: EazyDinerOutlet | None) -> dict | None:
    return row and {"url": f"https://www.eazydiner.com/{row.code}", "name": row.name, "offers": row.offers, "read_at": row.read_at, "error": row.error}


def titles(row: EazyDinerOutlet, kind: str) -> list[str]:
    return [x["title"] + (f" ({x['left']} left)" if x["left"] is not None else "") for x in row.offers if x["kind"] == kind]
