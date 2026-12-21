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
