"""Can sales be predicted from the things that drive them, and does ad spend add anything once those are in?

A daily panel of outlet-apps. Each outlet keeps its own baseline (fixed effect); orders are a share of the outlet's own average so a
big and a small outlet count the same. Five models are fitted on the early days and asked to predict the last 7 and 14 days, summed to
outlet-weeks (a day's orders are mostly luck at 1 or 2 a day; a week's are not):

    baseline          outlet average and weekday only
    drivers           + discount share, rating, prep time, hours offline, stock-out hours
    drivers + spend   + ad spend (flattening curve)
    drivers + views   + total views (visibility)
    all               + both

Whether spend "adds" is judged on those hidden days, not on how well it fits the days it was fitted on. A second check asks whether the
total views (not only the views the ad system counts as its own) rise with spend: if they do, the extra views are real.
"""

import math
import statistics
from dataclasses import dataclass
from datetime import date, timedelta

from .ad_model import Day, _inverse, _solve, fit_pooled

MIN_TRAIN = 14
WINDOWS = (7, 14)
FEATURES = {
    "drivers": ["discount", "rating", "prep", "offline", "stock"],
    "drivers + spend": ["discount", "rating", "prep", "offline", "stock", "spend"],
    "drivers + views": ["discount", "rating", "prep", "offline", "stock", "views"],
    "all": ["discount", "rating", "prep", "offline", "stock", "views", "spend"],
    "baseline": [],
}
ORDER = ["baseline", "drivers", "drivers + spend", "drivers + views", "all"]
ADDS = 0.98             # a model "adds" when its error is under this share of the one without the extra input


@dataclass
class DriverDay:
    day: date
    orders: float
    spend: float
    impressions: float | None = None
    discount: float | None = None      # share of order value given away
    rating: float | None = None
    prep: float | None = None          # minutes
    offline: float | None = None       # share of checks the store was offline, 0 to 1
    stock: float | None = None         # hours of stock-outs that day
    ad_views: float | None = None      # views the ad system counts as its own


@dataclass
class Unit:
    key: object
    days: list
    ybar: float = 0.0
    m: float = 1.0
    fill: dict | None = None


def _units(series: dict, last=None) -> list[Unit]:
    out = []
    for key, days in series.items():
        days = sorted([d for d in days if last is None or d.day <= last], key=lambda d: d.day)
        pos = [d.spend for d in days if d.spend > 0]
        if len(days) < MIN_TRAIN or len(pos) < 3:
            continue
        ybar = statistics.fmean(d.orders for d in days)
        if ybar < 0.5:
            continue
        u = Unit(key, days, ybar=ybar, m=statistics.median(pos))
        u.fill = {}
        for f in ("discount", "rating", "prep", "offline", "stock", "impressions"):
            vals = [getattr(d, f) for d in days if getattr(d, f) is not None]
            u.fill[f] = statistics.fmean(vals) if vals else 0.0
        out.append(u)
    return out


def _feat(d: DriverDay, u: Unit, name: str) -> float:
    if name == "spend":
        return math.log1p(d.spend / u.m)
    if name == "views":
        v = d.impressions if d.impressions is not None else u.fill["impressions"]
        return math.log1p(max(v, 0))
    v = getattr(d, name)
    return v if v is not None else u.fill[name]


def _row(d: DriverDay, u: Unit, feats: list[str]) -> list[float]:
    return [_feat(d, u, f) for f in feats] + [1.0 if d.day.weekday() == k else 0.0 for k in range(1, 7)]


def _fit(units: list[Unit], feats: list[str]):
    """Fixed-effects regression of relative orders. Returns (beta, standard errors clustered by outlet-app, per-unit means) or None."""
    x, y, cl, means = [], [], [], []
    for ci, u in enumerate(units):
        rows = [_row(d, u, feats) for d in u.days]
        ys = [d.orders / u.ybar for d in u.days]
        mx = [statistics.fmean(r[j] for r in rows) for j in range(len(rows[0]))]
        my = statistics.fmean(ys)
        means.append((mx, my))
        for r, v in zip(rows, ys):
            x.append([a - b for a, b in zip(r, mx)])
            y.append(v - my)
            cl.append(ci)
    k = len(x[0])
    keep = [j for j in range(k) if any(abs(r[j]) > 1e-12 for r in x)]
    xs = [[r[j] for j in keep] for r in x]
    n = len(keep)
    xtx = [[sum(r[i] * r[j] for r in xs) + (1e-6 if i == j else 0) for j in range(n)] for i in range(n)]
    inv = _inverse(xtx)
    beta = _solve(xtx, [sum(r[i] * v for r, v in zip(xs, y)) for i in range(n)])
    if inv is None or beta is None:
        return None
    res = [v - sum(b * a for b, a in zip(beta, r)) for r, v in zip(xs, y)]
    sums = {}
    for r, e, c in zip(xs, res, cl):
        acc = sums.setdefault(c, [0.0] * n)
        for j in range(n):
            acc[j] += r[j] * e
    meat = [[sum(a[i] * a[j] for a in sums.values()) for j in range(n)] for i in range(n)]
    g, rows_n = len(sums), len(xs)
    adj = (g / (g - 1)) * ((rows_n - 1) / max(rows_n - n, 1)) if g > 1 else 1.0
    se_keep = [math.sqrt(max(adj * sum(inv[i][a] * meat[a][b] * inv[b][i] for a in range(n) for b in range(n)), 0)) for i in range(n)]
    full_b, full_se = [0.0] * k, [0.0] * k
    for pos, j in enumerate(keep):
        full_b[j], full_se[j] = beta[pos], se_keep[pos]
    return full_b, full_se, means


def _evaluate(series: dict, feats: list[str], hidden: int, last: date) -> dict | None:
    cut = last - timedelta(days=hidden)
    units = _units(series, last=cut)
    if len(units) < 15:
        return None
    fitted = _fit(units, feats)
    if fitted is None:
        return None
    beta, _, means = fitted
    abs_err = actual_sum = pred_sum = 0.0
    weeks = 0
    for u, (mx, my) in zip(units, means):
        test = [d for d in series[u.key] if cut < d.day <= last]
        for w in range(hidden // 7):
            block = [d for d in test if w * 7 <= (d.day - cut).days - 1 < (w + 1) * 7]
            if len(block) < 5:
                continue
            pred = sum(u.ybar * (1 + sum(b * (a - c) for b, a, c in zip(beta, _row(d, u, feats), mx))) for d in block)
            actual = sum(d.orders for d in block)
            if actual <= 0:
                continue
            abs_err += abs(pred - actual)
            actual_sum += actual
            pred_sum += pred
            weeks += 1
    if not weeks:
        return None
    return {"wape": abs_err / actual_sum, "total_error": (pred_sum - actual_sum) / actual_sum, "outlet_weeks": weeks, "outlets": len(units)}


def compare(series: dict) -> dict:
    """{window: {spec: result}} for the hidden windows, plus which inputs add on the hidden days."""
    last = max(d.day for days in series.values() for d in days)
    out = {}
    for h in WINDOWS:
        out[h] = {name: _evaluate(series, FEATURES[name], h, last) for name in ORDER}
    return {"windows": out, "adds": _adds(out), "last": last}


def _adds(windows: dict) -> dict:
    """Does each extra input lower the error on the hidden days, in every window that could be tested?"""
    def helps(better: str, worse: str) -> bool | None:
        votes = []
        for h, res in windows.items():
            a, b = res.get(better), res.get(worse)
            if a and b:
                votes.append(a["wape"] < b["wape"] * ADDS)
        return all(votes) if votes else None
    return {"drivers": helps("drivers", "baseline"), "views": helps("drivers + views", "drivers"), "spend": helps("drivers + spend", "drivers"),
            "spend_beyond_views": helps("all", "drivers + views")}


def full_fit(series: dict):
    """The 'all' model on every day, for reading the size and certainty of each input."""
    units = _units(series)
    if len(units) < 15:
        return None
    feats = FEATURES["all"]
    fitted = _fit(units, feats)
    if fitted is None:
        return None
    beta, se, _ = fitted
    return {"units": len(units), "rows": sum(len(u.days) for u in units),
            "inputs": {f: {"effect": beta[i], "t": beta[i] / se[i] if se[i] else 0.0} for i, f in enumerate(feats)}}


def views_chain(total: dict, ads: dict) -> dict | None:
    """Do total views rise with spend, and how many extra total views come with each extra ad view? total and ads map outlet-app to
    [Day] with views as the outcome. If total views barely move while ad views do, the ads are mostly showing to people who would have
    seen the store anyway."""
    pt = fit_pooled(total, backtest=False, min_ybar=50.0)
    pa = fit_pooled(ads, backtest=False, min_ybar=20.0)
    if not pt.series or not pa.series:
        return None
    at = {s.key: s for s in pt.series}
    extra_total = extra_ad = 0.0
    for s in pa.series:
        if s.key in at:
            extra_total += pt.gain(at[s.key], 100) * at[s.key].ybar
            extra_ad += pa.gain(s, 100) * s.ybar
    return {"total_t": pt.t, "ad_t": pa.t, "total_gain": statistics.median(pt.gain(s, 100) for s in pt.series),
            "ad_gain": statistics.median(pa.gain(s, 100) for s in pa.series),
            "per_ad_view": extra_total / extra_ad if extra_ad > 0 else None, "series": len(at)}
