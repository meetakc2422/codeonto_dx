"""What would more ad spend do? A regression per outlet and app, fitted to the outlet's own daily history.

For each outlet and app we fit, over the days that have all the figures:

    orders = base + effect * ln(1 + spend / m) + discount * discount_share + weekday effects

Total delivered orders are the thing explained, not "orders credited to ads": the credited count includes orders that would have come
anyway, so it flatters the ads. The ln() makes the return flatten as spend rises. m is the outlet's median spend on days it advertised.

It says "no clear effect" when the data cannot support an answer: too few days, spend that barely moved, an effect that is not
distinguishable from nothing (|t| < 2), or a negative one. It never extrapolates past the highest daily spend the outlet has tried.
Every answer carries a range, and a backtest (fit without the last 28 days, then predict them) says how far to trust it.

Plain Python on purpose: a handful of parameters, so no numeric library is needed on the server.
"""

import math
import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta

MIN_DAYS = 45            # days with every figure needed to fit at all
MIN_AD_DAYS = 20         # of which at least this many with spend above zero
MIN_SPREAD = 0.25        # spend must vary: std / mean over the days it advertised
T_NEEDED = 2.0           # the effect must be this many standard errors from zero
HOLDOUT = 28             # days hidden for the backtest
EXTRAPOLATE = 1.0        # never go past this multiple of the highest daily spend seen


def _solve(a: list[list[float]], b: list[float]) -> list[float] | None:
    """Gauss-Jordan on A x = b; None if A is singular."""
    n = len(a)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[piv][c]) < 1e-9:
            return None
        m[c], m[piv] = m[piv], m[c]
        div = m[c][c]
        m[c] = [x / div for x in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] for i in range(n)]


def _inverse(a: list[list[float]]) -> list[list[float]] | None:
    n = len(a)
    cols = []
    for j in range(n):
        x = _solve(a, [1.0 if i == j else 0.0 for i in range(n)])
        if x is None:
            return None
        cols.append(x)
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def ols(x: list[list[float]], y: list[float], ridge: float = 1e-6):
    """(coefficients, standard errors, residual std) or None."""
    n, k = len(x), len(x[0])
    xtx = [[sum(x[r][i] * x[r][j] for r in range(n)) + (ridge if i == j else 0) for j in range(k)] for i in range(k)]
    xty = [sum(x[r][i] * y[r] for r in range(n)) for i in range(k)]
    beta = _solve(xtx, xty)
    inv = _inverse(xtx)
    if beta is None or inv is None or n <= k:
        return None
    res = [y[r] - sum(beta[i] * x[r][i] for i in range(k)) for r in range(n)]
    sigma2 = sum(e * e for e in res) / (n - k)
    return beta, [math.sqrt(max(inv[i][i] * sigma2, 0)) for i in range(k)], math.sqrt(sigma2)


@dataclass
class Day:
    day: date
    orders: float
    spend: float
    discount: float = 0.0     # share of order value given away, 0 to 1
    lag: float = 0.0          # spend the day before (the lag check only)
    lead: float = 0.0         # spend the day after


@dataclass
class Fit:
    verdict: str                      # "ok" or why not
    days: int = 0
    avg_spend: float = 0.0
    avg_orders: float = 0.0
    effect: float = 0.0
    t: float = 0.0
    m: float = 1.0
    top_spend: float = 0.0
    beta: list = field(default_factory=list)
    se: list = field(default_factory=list)
    uses_discount: bool = False
    backtest: dict | None = None

    def _g(self, s: float) -> float:
        return math.log1p(max(s, 0) / self.m)

    def extra_orders(self, extra_spend: float, z: float = 0.0) -> float:
        """Extra orders a day from spending `extra_spend` more a day than average (z standard errors from the best guess)."""
        b = self.effect + z * self.se[1]
        return b * (self._g(self.avg_spend + extra_spend) - self._g(self.avg_spend))

    def spend_for(self, extra_orders: float, z: float = 0.0) -> float | None:
        """Extra spend a day to get `extra_orders` more orders a day; None when the history cannot support it."""
        b = self.effect + z * self.se[1]
        if b <= 0:
            return None
        target = self._g(self.avg_spend) + extra_orders / b
        spend = self.m * (math.exp(target) - 1)
        if spend > self.top_spend * EXTRAPOLATE:
            return None
        return max(spend - self.avg_spend, 0.0)


def _design(days: list[Day], m: float, uses_discount: bool) -> list[list[float]]:
    rows = []
    for d in days:
        row = [1.0, math.log1p(d.spend / m)]
        if uses_discount:
            row.append(d.discount)
        wd = d.day.weekday()
        row += [1.0 if wd == k else 0.0 for k in range(1, 7)]
        rows.append(row)
    return rows


def fit(days: list[Day], backtest: bool = True) -> Fit:
    days = sorted(days, key=lambda d: d.day)
    if len(days) < MIN_DAYS:
        return Fit("not enough days of history", days=len(days))
    ad_days = [d.spend for d in days if d.spend > 0]
    if len(ad_days) < MIN_AD_DAYS:
        return Fit("it advertised on too few days", days=len(days))
    mean = statistics.fmean(ad_days)
    spread = statistics.pstdev(ad_days) / mean if mean else 0
    if spread < MIN_SPREAD:
        return Fit("spend barely changed, so the history cannot show what changing it does", days=len(days), avg_spend=statistics.fmean(d.spend for d in days))
    m = statistics.median(ad_days)
    uses_discount = len({round(d.discount, 3) for d in days}) > 3
    result = ols(_design(days, m, uses_discount), [d.orders for d in days])
    if result is None:
        return Fit("the figures cannot be fitted (they move together)", days=len(days))
    beta, se, _ = result
    f = Fit("ok", days=len(days), avg_spend=statistics.fmean(d.spend for d in days), avg_orders=statistics.fmean(d.orders for d in days),
            effect=beta[1], t=beta[1] / se[1] if se[1] else 0.0, m=m, top_spend=max(d.spend for d in days), beta=beta, se=se, uses_discount=uses_discount)
    if f.effect <= 0:
        f.verdict = "more spend did not go with more orders"
    elif f.t < T_NEEDED:
        f.verdict = "no clear effect: the change in orders could be chance"
    if backtest and len(days) >= MIN_DAYS + HOLDOUT:
        f.backtest = _backtest(days, m, uses_discount)
    return f


def _backtest(days: list[Day], m: float, uses_discount: bool) -> dict | None:
    """Rolling backtest: fit without the last HOLDOUT days and predict their orders from the spend that really happened; then step
    back another HOLDOUT days and do it again, up to 3 times while at least MIN_DAYS remain to fit on."""
    folds = []
    for k in range(3):
        end = len(days) - k * HOLDOUT
        train, test = days[:end - HOLDOUT], days[end - HOLDOUT:end]
        if len(train) < MIN_DAYS:
            break
        result = ols(_design(train, m, uses_discount), [d.orders for d in train])
        if result is None:
            continue
        pred = [sum(b * v for b, v in zip(result[0], row)) for row in _design(test, m, uses_discount)]
        actual = [d.orders for d in test]
        base = statistics.fmean(d.orders for d in train)
        if not sum(actual):
            continue
        mae = statistics.fmean(abs(p - a) for p, a in zip(pred, actual))
        mae_base = statistics.fmean(abs(base - a) for a in actual)
        folds.append({"predicted": sum(pred), "actual": sum(actual), "total_error": (sum(pred) - sum(actual)) / sum(actual),
                      "daily_error": mae, "naive_error": mae_base, "beats_naive": mae < mae_base})
    if not folds:
        return None
    return {"folds": folds, "predicted": folds[0]["predicted"], "actual": folds[0]["actual"], "total_error": folds[0]["total_error"],
            "mean_abs_total_error": statistics.fmean(abs(x["total_error"]) for x in folds),
            "beats_naive": sum(x["beats_naive"] for x in folds) * 2 > len(folds)}


def trust(f: Fit) -> str:
    """One word on how far to trust the answer."""
    if f.verdict != "ok":
        return "none"
    if not f.backtest:
        return "low"
    bt = f.backtest
    if bt["beats_naive"] and bt["mean_abs_total_error"] <= 0.10 and f.t >= 3:
        return "good"
    return "fair" if bt["beats_naive"] else "low"


# ---------- Pooled model: many outlets together, for when each has only a few weeks ----------

POOL_MIN_DAYS = 14       # an outlet-app needs this many days to join
POOL_MIN_SERIES = 15     # and at least this many must join
POOL_HOLDOUT = 14        # days hidden for the pooled backtest


@dataclass
class Series:
    key: object
    days: list
    ybar: float = 0.0
    m: float = 1.0
    gbar: float = 0.0
    sbar: float = 0.0
    top: float = 0.0

    def g(self, s: float) -> float:
        return math.log1p(max(s, 0) / self.m)


def _prep(series: dict, last=None, min_ybar: float = 1.0) -> list[Series]:
    out = []
    for key, days in series.items():
        days = sorted([d for d in days if last is None or d.day <= last], key=lambda d: d.day)
        pos = [d.spend for d in days if d.spend > 0]
        if len(days) < POOL_MIN_DAYS or len(pos) < 5 or len({round(d.spend, 0) for d in days}) < 3:
            continue
        ybar = statistics.fmean(d.orders for d in days)
        if ybar < min_ybar:
            continue
        s = Series(key, days, ybar=ybar, m=statistics.median(pos), sbar=statistics.fmean(d.spend for d in days), top=max(d.spend for d in days))
        s.gbar = statistics.fmean(s.g(d.spend) for d in days)
        out.append(s)
    return out


def _cols(d: Day, s: Series, first: date, date_fe: bool, ndates: int, lags: bool = False) -> list[float]:
    row = [s.g(d.spend)] + ([s.g(d.lag), s.g(d.lead)] if lags else []) + [d.discount]
    if date_fe:
        k = (d.day - first).days
        row += [1.0 if k == j else 0.0 for j in range(1, ndates)]
    else:
        row += [1.0 if d.day.weekday() == j else 0.0 for j in range(1, 7)]
    return row


def _panel(series: list[Series], date_fe: bool, lags: bool = False):
    """Outlet fixed effects by demeaning within each outlet-app; orders as a share of the outlet's own average, so a big and a small
    outlet count the same. Standard errors are clustered by outlet-app. Returns (beta, cluster se, rows, means) or None."""
    first = min(d.day for s in series for d in s.days)
    ndates = (max(d.day for s in series for d in s.days) - first).days + 1
    x, y, cl, means = [], [], [], []
    for ci, s in enumerate(series):
        rows = [_cols(d, s, first, date_fe, ndates, lags) for d in s.days]
        ys = [d.orders / s.ybar for d in s.days]
        mx = [statistics.fmean(r[j] for r in rows) for j in range(len(rows[0]))]
        my = statistics.fmean(ys)
        means.append((mx, my))
        for r, v in zip(rows, ys):
            x.append([a - b for a, b in zip(r, mx)])
            y.append(v - my)
            cl.append(ci)
    k = len(x[0])
    keep = [j for j in range(k) if any(abs(r[j]) > 1e-12 for r in x)]
    x = [[r[j] for j in keep] for r in x]
    xtx = [[sum(r[i] * r[j] for r in x) + (1e-6 if i == j else 0) for j in range(len(keep))] for i in range(len(keep))]
    inv = _inverse(xtx)
    beta = _solve(xtx, [sum(r[i] * v for r, v in zip(x, y)) for i in range(len(keep))])
    if inv is None or beta is None:
        return None
    res = [v - sum(b * a for b, a in zip(beta, r)) for r, v in zip(x, y)]
    meat = [[0.0] * len(keep) for _ in keep]
    sums = {}
    for r, e, c in zip(x, res, cl):
        acc = sums.setdefault(c, [0.0] * len(keep))
        for j in range(len(keep)):
            acc[j] += r[j] * e
    for acc in sums.values():
        for i in range(len(keep)):
            for j in range(len(keep)):
                meat[i][j] += acc[i] * acc[j]
    n, g = len(x), len(sums)
    adj = (g / (g - 1)) * ((n - 1) / max(n - len(keep), 1)) if g > 1 else 1.0
    cov = [[adj * sum(inv[i][a] * meat[a][b] * inv[b][j] for a in range(len(keep)) for b in range(len(keep))) for j in range(len(keep))] for i in range(len(keep))]
    se = [math.sqrt(max(cov[i][i], 0)) for i in range(len(keep))]
    full_b, full_se = [0.0] * k, [0.0] * k
    for pos, j in enumerate(keep):
        full_b[j], full_se[j] = beta[pos], se[pos]
    return full_b, full_se, means, first, ndates


@dataclass
class Pooled:
    verdict: str
    series: list = field(default_factory=list)
    effect: float = 0.0       # share of an outlet's orders gained per unit of ln(1 + spend / m)
    se: float = 0.0
    t: float = 0.0
    effect_weekday: float = 0.0
    t_weekday: float = 0.0
    n_series: int = 0
    n_rows: int = 0
    backtest: dict | None = None
    lag_check: dict | None = None

    def gain(self, s: Series, extra: float, z: float = 0.0) -> float:
        """Share of the outlet's orders gained by spending `extra` more a day than its average."""
        return (self.effect + z * self.se) * (s.g(s.sbar + extra) - s.g(s.sbar))

    def spend_for(self, s: Series, pct: float, z: float = 0.0) -> float | None:
        b = self.effect + z * self.se
        if b <= 0:
            return None
        spend = s.m * (math.exp(s.g(s.sbar) + pct / b) - 1)
        return None if spend > s.top else max(spend - s.sbar, 0.0)


def fit_pooled(series: dict, backtest: bool = True, min_ybar: float = 1.0) -> Pooled:
    ser = _prep(series, min_ybar=min_ybar)
    if len(ser) < POOL_MIN_SERIES:
        return Pooled(f"only {len(ser)} outlet-apps have enough days with spend that varies (need {POOL_MIN_SERIES})", n_series=len(ser))
    main = _panel(ser, date_fe=True)
    wk = _panel(ser, date_fe=False)
    if main is None or wk is None:
        return Pooled("the figures cannot be fitted", n_series=len(ser))
    p = Pooled("ok", series=ser, effect=main[0][0], se=main[1][0], n_series=len(ser), n_rows=sum(len(s.days) for s in ser))
    p.t = p.effect / p.se if p.se else 0.0
    p.effect_weekday, p.t_weekday = wk[0][0], (wk[0][0] / wk[1][0] if wk[1][0] else 0.0)
    if p.effect <= 0:
        p.verdict = "more spend did not go with more orders"
    elif p.t < T_NEEDED:
        p.verdict = "no clear effect: the change in orders could be chance"
    if backtest:
        p.backtest = _pooled_backtest(series, min_ybar)
    p.lag_check = lag_check(series, min_ybar)
    return p


def _neighbours(series: dict) -> dict:
    """Each day with the spend of the day before and the day after; days without both neighbours are dropped."""
    out = {}
    for key, days in series.items():
        by = {d.day: d for d in days}
        rows = [Day(d.day, d.orders, d.spend, d.discount, by[d.day - timedelta(days=1)].spend, by[d.day + timedelta(days=1)].spend)
                for d in days if d.day - timedelta(days=1) in by and d.day + timedelta(days=1) in by]
        if rows:
            out[key] = rows
    return out


def lag_check(series: dict, min_ybar: float = 1.0) -> dict | None:
    """Does yesterday's spend explain today's orders, and does tomorrow's? Tomorrow's cannot cause today's orders. If it explains them as
    well as yesterday's does, the link between spend and orders is not ads working: spend and demand are moving together."""
    ser = _prep(_neighbours(series), min_ybar=min_ybar)
    if len(ser) < POOL_MIN_SERIES:
        return None
    fitted = _panel(ser, date_fe=True, lags=True)
    if fitted is None:
        return None
    b, se = fitted[0], fitted[1]
    t = [b[i] / se[i] if se[i] else 0.0 for i in range(3)]
    same, lag, lead = t
    if lead >= T_NEEDED:
        verdict = "mechanical: tomorrow's spend explains today's orders too, so spend and orders move together and the same-day link is not ads working"
    elif lag >= T_NEEDED:
        verdict = "a delayed effect is plausible: yesterday's spend explains today's orders and tomorrow's does not"
    elif same >= T_NEEDED:
        verdict = "only same-day spend lines up with orders, which points to spend following orders; not evidence that ads work"
    else:
        verdict = "no clear link at any timing"
    return {"series": len(ser), "same": b[0], "same_t": same, "lag": b[1], "lag_t": lag, "lead": b[2], "lead_t": lead, "verdict": verdict}


def _pooled_backtest(series: dict, min_ybar: float = 1.0) -> dict | None:
    """Fit on all days but the last POOL_HOLDOUT; predict those days' orders per outlet from the spend that happened. Compared with the
    outlet's plain average and with the same model without the spend term."""
    lastday = max(d.day for days in series.values() for d in days)
    cut = lastday - timedelta(days=POOL_HOLDOUT)
    ser = _prep(series, last=cut, min_ybar=min_ybar)
    if len(ser) < POOL_MIN_SERIES:
        return None
    fitted = _panel(ser, date_fe=False)
    if fitted is None:
        return None
    beta, _, means, first, ndates = fitted
    err = {"model": [], "no_spend": [], "naive": []}
    pred_total = actual_total = 0.0
    for s, (mx, my) in zip(ser, means):
        test = [d for d in series[s.key] if d.day > cut]
        for d in test:
            row = _cols(d, s, first, False, ndates)
            dev = [a - b for a, b in zip(row, mx)]
            with_spend = s.ybar * (1 + sum(b * v for b, v in zip(beta, dev)))
            without = s.ybar * (1 + sum(b * v for b, v in zip(beta[1:], dev[1:])))
            err["model"].append(abs(with_spend - d.orders))
            err["no_spend"].append(abs(without - d.orders))
            err["naive"].append(abs(s.ybar - d.orders))
            pred_total += with_spend
            actual_total += d.orders
    if not err["model"] or not actual_total:
        return None
    mae = {k: statistics.fmean(v) for k, v in err.items()}
    return {"days": POOL_HOLDOUT, "series": len(ser), "predicted": pred_total, "actual": actual_total, "total_error": (pred_total - actual_total) / actual_total,
            "mae": mae, "beats_naive": mae["model"] < mae["naive"], "spend_helps": mae["model"] < mae["no_spend"] * 0.99,
            "spend_gain": 1 - mae["model"] / mae["no_spend"]}


# ---------- Credited orders: the part of the picture the ad system itself records ----------

@dataclass
class AdDay:
    day: date
    spend: float
    impressions: float | None = None
    orders: float | None = None       # orders the app credits to ads
    sales: float | None = None        # sales the app credits to ads


OUTCOMES = {"impressions": "views from ads", "orders": "orders credited to ads", "sales": "sales credited to ads"}
AD_MIN_YBAR = {"impressions": 20.0, "orders": 0.5, "sales": 100.0}


def outcome_series(ad_series: dict, field_name: str) -> dict:
    """The pooled model's input for one outcome: the days that have it, with the outcome standing in for `orders`."""
    out = {}
    for key, days in ad_series.items():
        rows = [Day(d.day, getattr(d, field_name), d.spend, 0.0) for d in days if getattr(d, field_name) is not None]
        if rows:
            out[key] = rows
    return out


def fit_credited(ad_series: dict) -> dict:
    """{outcome: Pooled} for views, credited orders and credited sales against spend."""
    return {k: fit_pooled(outcome_series(ad_series, k), min_ybar=AD_MIN_YBAR[k]) for k in OUTCOMES}


def _cv(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    if len(values) < 8:
        return None
    m = statistics.fmean(values)
    return statistics.pstdev(values) / m if m else None


def billing_check(ad_series: dict) -> dict | None:
    """How the app seems to charge. For each outlet-app: how much does the cost per 1,000 views vary from day to day, and the cost per
    credited order? Whichever is steadier is what spend follows. Steady cost per order means spend is billed per order, so the link
    between spend and credited orders is accounting, not an effect."""
    cpm, cpo = [], []
    for days in ad_series.values():
        a = _cv([d.spend / d.impressions * 1000 for d in days if d.impressions and d.spend > 0])
        b = _cv([d.spend / d.orders for d in days if d.orders and d.spend > 0])
        if a is not None and b is not None:
            cpm.append(a)
            cpo.append(b)
    if len(cpm) < 10:
        return None
    a, b = statistics.median(cpm), statistics.median(cpo)
    if b < a * 0.5:
        verdict = "spend looks billed per order: the cost per credited order barely moves, so the link between spend and credited orders is accounting"
    elif a < b * 0.5:
        verdict = "spend looks billed by views: the cost per 1,000 views is steady, the cost per order is not, so credited orders do depend on how well the views convert"
    else:
        verdict = "no clear billing pattern: neither the cost per view nor the cost per order is much steadier"
    return {"series": len(cpm), "cv_per_thousand_views": a, "cv_per_order": b, "verdict": verdict}


def cost_per_order(p: Pooled, ad_series: dict) -> dict | None:
    """The average cost of a credited order against the cost of the extra ones from +Rs100 a day, for the middle outlet."""
    avg, marg = [], []
    for s in p.series:
        days = ad_series.get(s.key, [])
        spent = sum(d.spend for d in days if d.orders is not None)
        orders = sum(d.orders for d in days if d.orders is not None)
        extra = p.gain(s, 100) * s.ybar
        if orders > 0 and spent > 0:
            avg.append(spent / orders)
        if extra > 0:
            marg.append(100 / extra)
    if not avg or not marg:
        return None
    return {"average": statistics.median(avg), "extra": statistics.median(marg)}
