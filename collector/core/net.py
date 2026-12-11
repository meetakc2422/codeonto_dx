"""Platform requests that ride out rate limits and short outages, and never let a rate limit pass quietly.

send(method, url, what, session=None, **requests kwargs) -> requests.Response

  429 (too many requests): waits RATE_LIMIT_WAITS (default 30, 90, 180, 300 s; a Retry-After header is honoured, up to
      RATE_LIMIT_MAX_WAIT_SEC) and asks again; every one is logged as "RATE LIMIT ...", so they are easy to find.
      Still 429 after the last wait: raises RateLimited, and the platform is left alone for RATE_LIMIT_BLOCK_MIN minutes
      (further requests to it raise RateLimited at once instead of each waiting out the whole series and making it worse).
  5xx, timeouts, dropped connections: waits RETRY_WAITS between attempts. Still failing: the last 5xx answer is
      returned (callers raise_for_status as before), a network error is raised.
  Anything else (200, 401, 403, 404 ...): returned as it is; each caller keeps its own meaning for those.

Every RateLimited is also recorded (take_gave_up()), so run.py can make the run loud and try again later even when the
job caught the error, skipped that outlet and carried on.
"""

import random
import threading
import time
from urllib.parse import urlparse

from . import config as cfg
from .common import log



def _sleep(seconds: float) -> None:  # looked up at call time, so tests that patch time.sleep skip the waits
    time.sleep(seconds)

_lock = threading.Lock()
_blocked_until: dict[str, float] = {}  # platform -> time.monotonic() until which we leave it alone
_gave_up: list[dict] = []  # {"platform", "what", "message"} since the last take_gave_up()
_seen_429 = {"count": 0}  # 429 answers since the last take_gave_up(), including the ones a retry got past


class RateLimited(Exception):
    """The platform kept answering 429 (too many requests) after every wait."""

    def __init__(self, platform: str, what: str, message: str):
        super().__init__(message)
        self.platform, self.what = platform, what


def platform_of(url: str) -> str:
    host = urlparse(url).hostname or ""
    for name in ("zomato", "swiggy", "google"):
        if name in host:
            return name
    return host or "unknown"


def _rate_waits() -> tuple[float, ...]:
    return cfg.numbers("RATE_LIMIT_WAITS", "30,90,180,300")


def _retry_after(resp) -> float | None:
    raw = (resp.headers.get("Retry-After") or "").strip()
    if raw.isdigit():
        return min(float(raw), cfg.integer("RATE_LIMIT_MAX_WAIT_SEC", 600))
    return None


def _give_up(platform: str, what: str, message: str, block: bool = True) -> RateLimited:
    with _lock:
        _gave_up.append({"platform": platform, "what": what, "message": message})
        if block:
            _blocked_until[platform] = time.monotonic() + cfg.integer("RATE_LIMIT_BLOCK_MIN", 10) * 60
    (log.error if block else log.warning)("RATE LIMIT %s: %s", what, message)
    return RateLimited(platform, what, message)


def send(method: str, url: str, what: str, session=None, jitter: bool = False, **kwargs):
    import requests

    platform = platform_of(url)
    with _lock:
        blocked = _blocked_until.get(platform, 0) - time.monotonic()
    if blocked > 0:
        raise _give_up(platform, what, f"skipped: {platform} rate limited us a moment ago, not asking again for another "
                                       f"{blocked / 60:.0f} min", block=False)
    kwargs.setdefault("timeout", cfg.http_timeout())
    waits, rate_waits = cfg.retry_waits(), _rate_waits()
    tries, limited = 0, 0  # network / 5xx attempts used, 429 answers seen
    pause = waits[0] if waits else 0
    while True:
        _sleep(pause + (random.uniform(0, 1) if jitter else 0))
        try:
            resp = getattr(session or requests, method.lower())(url, **kwargs)
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as e:
            tries += 1
            if tries >= len(waits):
                raise
            pause = waits[tries]
            log.warning("%s: %s; retry %s of %s in %ss", what, type(e).__name__, tries, len(waits) - 1, pause)
            continue
        if resp.status_code == 429:
            with _lock:
                _seen_429["count"] += 1
            if limited >= len(rate_waits):
                raise _give_up(platform, what, f"{platform} still answered 429 (too many requests) after {limited} waits "
                                               f"({sum(rate_waits) / 60:.0f} min in all)")
            pause = _retry_after(resp) or rate_waits[limited]
            limited += 1
            log.warning("RATE LIMIT %s: %s answered 429 (too many requests); waiting %.0fs, then asking again (%s of %s)",
                        what, platform, pause, limited, len(rate_waits))
            continue
        if resp.status_code >= 500:
            tries += 1
            if tries >= len(waits):
                return resp
            pause = waits[tries]
            log.warning("%s: %s answered %s; retry %s of %s in %ss", what, platform, resp.status_code, tries, len(waits) - 1, pause)
            continue
        return resp


def get(url: str, what: str, **kwargs):
    return send("GET", url, what, **kwargs)


def post(url: str, what: str, **kwargs):
    return send("POST", url, what, **kwargs)


def take_gave_up() -> tuple[list[dict], int]:
    """(the rate limits that were not got past, how many 429 answers there were in all) since the last call; clears both."""
    with _lock:
        out, count = list(_gave_up), _seen_429["count"]
        _gave_up.clear()
        _seen_429["count"] = 0
    return out, count


def reset() -> None:
    """Forget every block and record (tests; a fresh run after a long pause)."""
    with _lock:
        _blocked_until.clear()
        _gave_up.clear()
        _seen_429["count"] = 0
