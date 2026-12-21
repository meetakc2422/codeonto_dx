"""The live test of ad spend: matched pairs of outlets, a coin flip in each pair, and an analysis that reads the result.

Pair picker: outlets that look alike (orders a day, ad spend a day, discount share, city) are paired; in each pair a seeded coin flip
says which one gets the extra daily ad spend. The flip, not a person, decides, so the two groups differ only by chance and the
spend. The plan is saved as a file so the analysis later uses exactly the same pairs.

Analysis: for each pair, (treated after - treated before) - (control after - control before), in daily averages. Averaged over the
pairs, with a 95% range and a permutation test (flip the sign of each pair's difference at random, many times, and see how often
chance alone does as well). The cost of an extra order is the extra spend divided by the extra orders, with a bootstrap range.
"""

import json
import math
import random
import statistics
from datetime import date, timedelta

MIN_DAYS = 21           # days of orders needed in the 4 weeks before to join
MIN_SPEND_DAYS = 14     # and days with ad spend above zero
MIN_ORDERS = 0.5        # orders a day
BASELINE_DAYS = 28
CITY_PENALTY = 2.0      # distance added when two outlets are in different cities
MIN_POST_SHARE = 0.7    # a pair needs this share of the test's days at both outlets to count
COMPLIANCE = 0.6        # treated outlets must have raised spend by at least this share of the dose, over the controls

T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 12: 2.18, 15: 2.13, 20: 2.09, 25: 2.06, 30: 2.04}


def t_crit(df: int) -> float:
    if df >= 40:
        return 1.96
    keys = [k for k in T95 if k <= df]
    return T95[max(keys)] if keys else T95[1]


# ---------- pair picker ----------

def eligible(features: dict, exclude=()) -> list[dict]:
    """features: {outlet_id: {name, city, orders, spend, discount, days, spend_days}} -> the ones that can join."""
    out = []
    for oid, f in features.items():
        if oid in exclude or f["days"] < MIN_DAYS or f["spend_days"] < MIN_SPEND_DAYS or f["orders"] < MIN_ORDERS:
            continue
        out.append({**f, "id": oid})
    return out


def _vec(f: dict) -> tuple:
    return (math.log1p(f["orders"]), math.log1p(f["spend"] / 100), f["discount"] * 4)


def _dist(a: dict, b: dict) -> float:
    d = math.dist(_vec(a), _vec(b))
    return d + (CITY_PENALTY if (a.get("city") or "").lower() != (b.get("city") or "").lower() else 0)


MAX_ORDER_RATIO = 1.4   # two outlets in a pair: orders a day within this factor of each other
MAX_SPEND_RATIO = 1.5   # and ad spend a day within this factor (spends under Rs50 count as Rs50)


def acceptable(a: dict, b: dict) -> bool:
    """Close enough to be a pair: a poor match adds noise and can bias the answer, so it is better left out than forced."""
    lo, hi = sorted((a["orders"], b["orders"]))
    if hi > lo * MAX_ORDER_RATIO:
        return False
    lo, hi = sorted((max(a["spend"], 50.0), max(b["spend"], 50.0)))
    return hi <= lo * MAX_SPEND_RATIO


def _matching(outlets: list[dict]) -> list[tuple[int, int]]:
    """Closest acceptable pairs first, nobody twice; then swap partners between two pairs while that makes both closer."""
    cands = sorted((_dist(a, b), i, j) for i, a in enumerate(outlets) for j, b in enumerate(outlets) if i < j and acceptable(a, b))
    used, pairs = set(), []
    for d, i, j in cands:
        if i not in used and j not in used:
            used |= {i, j}
            pairs.append((i, j))
    d = lambda i, j: _dist(outlets[i], outlets[j])
    for _ in range(50):
        changed = False
        free = [i for i in range(len(outlets)) if i not in {k for pr in pairs for k in pr}]
        for x in range(len(pairs)):          # split one pair into two when two left-out outlets fit its two members
            a, b = pairs[x]
            for u in free:
                for v in free:
                    if u < v:
                        for p, q in (((u, a), (v, b)), ((u, b), (v, a))):
                            if acceptable(outlets[p[0]], outlets[p[1]]) and acceptable(outlets[q[0]], outlets[q[1]]):
                                pairs[x] = p
                                pairs.append(q)
                                free = [i for i in free if i not in (u, v)]
                                changed = True
                                break
                    if changed and pairs[x] not in ((a, b),):
                        break
                if changed and pairs[x] not in ((a, b),):
                    break
        for x in range(len(pairs)):
            for y in range(x + 1, len(pairs)):
                (a, b), (c, e) = pairs[x], pairs[y]
                now = d(a, b) + d(c, e)
                for p, q in (((a, c), (b, e)), ((a, e), (b, c))):
                    if acceptable(outlets[p[0]], outlets[p[1]]) and acceptable(outlets[q[0]], outlets[q[1]]) and d(*p) + d(*q) < now - 1e-9:
                        pairs[x], pairs[y] = p, q
                        changed = True
                        break
        if not changed:
            break
    return pairs


def pick_pairs(outlets: list[dict], n_pairs: int, seed: int) -> list[dict]:
    """The n_pairs best-matched pairs (closest first, nobody twice, none beyond the match limits), each with a seeded coin flip for
    who is treated. Fewer pairs come back when the outlets do not match well enough."""
    pairs = sorted(((_dist(outlets[i], outlets[j]), i, j) for i, j in _matching(outlets)))[:n_pairs]
    rnd = random.Random(seed)
    out = []
    for d, i, j in pairs:
        a, b = outlets[i], outlets[j]
        treat, control = (a, b) if rnd.random() < 0.5 else (b, a)
        out.append({"treated": treat, "control": control, "distance": round(d, 3)})
    return out


def balance(pairs: list[dict]) -> dict:
    """How alike the two groups came out: the average of each feature in each group."""
    def avg(side, key):
        return statistics.fmean(p[side][key] for p in pairs)
    return {k: {"treated": avg("treated", k), "control": avg("control", k)} for k in ("orders", "spend", "discount")}


MIN_DOSE = 50.0         # rupees a day: a smaller rise is lost in the noise of the daily budget


def assign_doses(pairs: list[dict], pct: float | None, flat: float | None) -> float:
    """Give each treated outlet its extra daily spend: a share of its own budget (rounded to Rs10, at least Rs50), or one flat amount.
    Returns the average dose."""
    for p in pairs:
        t = p["treated"]
        t["dose"] = float(flat) if flat is not None else max(MIN_DOSE, round(t["spend"] * pct / 100 / 10) * 10)
    return statistics.fmean(p["treated"]["dose"] for p in pairs) if pairs else 0.0


def make_plan(client: dict, platform: str, start: date, days: int, dose: float, seed: int, pairs: list[dict], dose_pct: float | None = None) -> dict:
    return {"client": client, "platform": platform, "start": start.isoformat(), "end": (start + timedelta(days=days - 1)).isoformat(), "days": days,
            "dose": dose, "dose_pct": dose_pct, "seed": seed, "baseline_days": BASELINE_DAYS, "pairs": pairs}


def save_plan(plan: dict, path: str) -> None:
    with open(path, "w") as fh:
        json.dump(plan, fh, indent=1, default=str)


def load_plan(path: str) -> dict:
    with open(path) as fh:
        return json.load(fh)


# ---------- analysis ----------

def _mean_in(series: dict, start: date, end: date) -> tuple[float | None, int]:
    vals = [v for d, v in series.items() if start <= d <= end]
    return (statistics.fmean(vals), len(vals)) if vals else (None, 0)


def pair_effects(plan: dict, data: dict) -> dict:
    """data[metric][outlet_id] = {day: value}. Returns, per metric, each usable pair's difference in differences and the controls' baseline,
    plus which pairs were dropped for too few days."""
    start, end = date.fromisoformat(plan["start"]), date.fromisoformat(plan["end"])
    pre = (start - timedelta(days=plan["baseline_days"]), start - timedelta(days=1))
    need = math.ceil(plan["days"] * MIN_POST_SHARE)
    out, dropped = {m: [] for m in data}, 0
    for p in plan["pairs"]:
        t, c = p["treated"]["id"], p["control"]["id"]
        ok = all(_mean_in(data["orders"].get(o, {}), start, end)[1] >= need and _mean_in(data["orders"].get(o, {}), *pre)[1] >= 14 for o in (t, c))
        if not ok:
            dropped += 1
            continue
        for m, by in data.items():
            vals = []
            for o in (t, c):
                a, b = _mean_in(by.get(o, {}), *pre)[0], _mean_in(by.get(o, {}), start, end)[0]
                vals.append((a if a is not None else 0.0, b if b is not None else 0.0))
            (tp, tq), (cp, cq) = vals
            out[m].append({"d": (tq - tp) - (cq - cp), "treated_change": tq - tp, "control_change": cq - cp, "control_pre": cp,
                           "tp": tp, "tq": tq, "cp": cp, "cq": cq, "dose": p["treated"].get("dose", plan["dose"])})
    return {"effects": out, "dropped": dropped, "pairs": len(plan["pairs"])}


def summarise(diffs: list[float], control_pre: list[float], seed: int = 1, flips: int = 20000) -> dict:
    n = len(diffs)
    mean = statistics.fmean(diffs)
    se = statistics.stdev(diffs) / math.sqrt(n) if n > 1 else float("inf")
    rnd = random.Random(seed)
    big = sum(1 for _ in range(flips) if abs(statistics.fmean(d if rnd.random() < 0.5 else -d for d in diffs)) >= abs(mean) - 1e-12)
    base = statistics.fmean(control_pre)
    h = t_crit(n - 1) * se
    return {"pairs": n, "effect": mean, "low": mean - h, "high": mean + h, "p": (big + 1) / (flips + 1), "relative": mean / base if base else None, "control_base": base}


def summarise_relative(rows: list[dict], seed: int = 1, flips: int = 20000) -> dict | None:
    """The percentage change at each treated outlet against its control, one number per pair so a big outlet counts the same as a small
    one: the log of (treated after / treated before) over (control after / control before), averaged, then turned back into a percentage.
    Pairs where any of the four averages is zero are skipped."""
    lr = [math.log((r["tq"] / r["tp"]) / (r["cq"] / r["cp"])) for r in rows if min(r["tp"], r["tq"], r["cp"], r["cq"]) > 0]
    n = len(lr)
    if n < 3:
        return None
    mean = statistics.fmean(lr)
    se = statistics.stdev(lr) / math.sqrt(n)
    rnd = random.Random(seed)
    big = sum(1 for _ in range(flips) if abs(statistics.fmean(v if rnd.random() < 0.5 else -v for v in lr)) >= abs(mean) - 1e-12)
    h = t_crit(n - 1) * se
    return {"pairs": n, "pct": math.exp(mean) - 1, "low": math.exp(mean - h) - 1, "high": math.exp(mean + h) - 1, "p": (big + 1) / (flips + 1)}


def cost_per_extra(spend_d: list[float], orders_d: list[float], seed: int = 2, draws: int = 4000) -> dict:
    """Extra spend per extra order across the pairs, with a bootstrap range. When the extra orders cannot be told from zero the cost is open-ended."""
    so, oo = sum(spend_d), sum(orders_d)
    rnd = random.Random(seed)
    n = len(spend_d)
    ratios, bad = [], 0
    for _ in range(draws):
        idx = [rnd.randrange(n) for _ in range(n)]
        s, o = sum(spend_d[i] for i in idx), sum(orders_d[i] for i in idx)
        if o <= 0:
            bad += 1
        else:
            ratios.append(s / o)
    ratios.sort()
    point = so / oo if oo > 0 else None
    pinned = bad / draws <= 0.025 and len(ratios) > 100
    return {"point": point, "low": ratios[int(len(ratios) * 0.025)] if pinned else None, "high": ratios[int(len(ratios) * 0.975)] if pinned else None, "pinned": pinned}


def verdict(res: dict, margin: float | None) -> list[str]:
    """Plain lines on what the test shows. res is analyse()'s output."""
    lines = []
    comp = res["compliance"]
    if not comp["ok"]:
        return [f"The budget was not raised enough to read this: treated outlets spent only Rs{comp['extra_spend']:.0f} a day more than the controls, against a plan of Rs{comp['dose']:.0f}. Do not read the results below."]
    o = (res["metrics"].get("orders") or {}).get("rel")
    if o:
        if o["p"] < 0.05 and o["low"] > 0:
            lines.append(f"Total orders went up about {o['pct']:+.0%} at the treated outlets compared with their matched controls (range {o['low']:+.0%} to {o['high']:+.0%}), across {o['pairs']} pairs.")
        elif o["p"] < 0.05 and o["high"] < 0:
            lines.append(f"Total orders went DOWN about {o['pct']:+.0%} at the treated outlets (range {o['low']:+.0%} to {o['high']:+.0%}). Look for a cause other than ads.")
        else:
            lines.append(f"No clear change in total orders: {o['pct']:+.0%} at the treated outlets against their controls (range {o['low']:+.0%} to {o['high']:+.0%}). The test can miss a small lift; this does not prove ads do nothing.")
    c = res.get("cost")
    if c and c["point"] is not None:
        lines.append(f"Each extra order cost about Rs{c['point']:,.0f}" + (f" (range Rs{c['low']:,.0f} to Rs{c['high']:,.0f})." if c["pinned"] else ", but the range is open-ended: the extra orders cannot be told from zero."))
        if margin is not None:
            if c["pinned"] and c["high"] < margin:
                lines.append(f"That is below the Rs{margin:,.0f} an order earns, so the extra spend paid for itself.")
            elif c["pinned"] and c["low"] > margin:
                lines.append(f"That is above the Rs{margin:,.0f} an order earns, so the extra spend lost money.")
            else:
                lines.append(f"Against the Rs{margin:,.0f} an order earns, this cannot be called either way.")
    elif c:
        lines.append("There were no extra orders to put a cost on.")
    return lines


def analyse(plan: dict, data: dict, margin: float | None = None, seed: int = 1) -> dict:
    """data needs 'orders' and 'ad_spend' (daily, per outlet); other metrics are summarised when present."""
    pe = pair_effects(plan, data)
    ef = pe["effects"]
    if "sales" in ef and "ad_spend" in ef and len(ef["sales"]) == len(ef["ad_spend"]):
        ef["sales_after_ads"] = [{"d": a["d"] - b["d"], "treated_change": 0.0, "control_change": 0.0, "control_pre": a["control_pre"]} for a, b in zip(ef["sales"], ef["ad_spend"])]
    metrics = {}
    for m, rows in ef.items():
        if len(rows) >= 3:
            metrics[m] = summarise([r["d"] for r in rows], [r["control_pre"] for r in rows], seed)
            metrics[m]["rel"] = summarise_relative(rows, seed) if m not in ("sales_after_ads",) else None
    res = {"pairs_used": len(pe["effects"]["orders"]), "pairs_planned": pe["pairs"], "dropped": pe["dropped"], "metrics": metrics}
    sp = pe["effects"].get("ad_spend", [])
    extra = statistics.fmean(r["d"] for r in sp) if sp else 0.0
    dose = statistics.fmean(r["dose"] for r in sp) if sp else plan["dose"]
    res["compliance"] = {"extra_spend": extra, "dose": dose, "ok": extra >= dose * COMPLIANCE}
    if len(pe["effects"]["orders"]) >= 3 and sp:
        res["cost"] = cost_per_extra([r["d"] for r in sp], [r["d"] for r in pe["effects"]["orders"]], seed + 1)
    res["verdict"] = verdict(res, margin)
    return res
