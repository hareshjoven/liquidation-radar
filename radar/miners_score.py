"""Scores the sealed forecasts once, by docs/MINERS_TEST.md. Points the document leaves open are settled here, before the first score:
the radar trains on the last 365 days, as it does for liquidations; a day's weight only uses outcomes known when that day began;
days without a fitted weight are not scored; a batch without a crowd view keeps our own forecast."""
from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from . import miners
from .forecast import paths

START, STOP, READY = "2026-12-24", "2027-01-10", "2027-01-17 01:00"
TASKS = {"eth": ("ETHUSDT", 12), "btc": ("BTCUSDT", 72)}
EDGES, STEP, WINDOW, FLOOR = np.array([-2.0, -1.0, 1.0, 2.0]), 300, 720, 1e-3
EARLIER, FEWEST, LIVE = 24, 3, 120


def crowd(table: pd.DataFrame, coin: str) -> dict[str, np.ndarray]:
    """What the miners say in each batch, beyond what each of them usually says."""
    past, out = {}, {}
    for file, rows in table[table[coin].notna()].sort_values("file", kind="stable").groupby("file", sort=True):
        views = {}
        for hk, five in zip(rows.hk, rows[coin]):
            said = np.log(np.maximum(five, FLOOR))
            total, count = past.get(hk, (0.0, 0))
            if count >= EARLIER:
                view = said - total / count
                views[tuple(np.round(five, 6))] = view - view.mean()
            past[hk] = total + said, count + 1
        if len(views) >= FEWEST:
            out[file] = np.median(list(views.values()), axis=0)
    return out


def combine(ours: np.ndarray, view: np.ndarray, weight) -> np.ndarray:
    p = ours * np.exp(np.asarray(weight)[..., None] * view)
    return p / p.sum(-1, keepdims=True)


def loss(p: np.ndarray, hit: np.ndarray) -> np.ndarray:
    return -np.log(p[np.arange(len(hit)), hit])


def judge(saved: np.ndarray, known: np.ndarray, ours: np.ndarray, view: np.ndarray, hit: np.ndarray, draws: int = 10_000) -> dict:
    """saved and known are times in seconds: when a batch was sealed, and when its outcome was in."""
    day = saved // 86400
    days, gain, use = np.unique(day), np.full(len(hit), np.nan), {}
    for d in days[4:]:
        old, now = known <= d * 86400, day == d
        fit = minimize_scalar(lambda a: loss(combine(ours[old], view[old], a), hit[old]).mean(), bounds=(0, 2), method="bounded")
        a = fit.x if fit.fun < loss(ours[old], hit[old]).mean() else 0.0
        use[int(d)] = round(float(a), 4)
        gain[now] = loss(ours[now], hit[now]) - loss(combine(ours[now], view[now], a), hit[now])
    scored = [gain[day == d] for d in days[4:]]
    if not scored:
        return {"batches": 0, "pass": False}
    sums, sizes = np.array([g.sum() for g in scored]), np.array([len(g) for g in scored])
    pick = np.random.default_rng(0).integers(0, len(scored), (draws, len(scored)))
    low, high = np.quantile(sums[pick].sum(1) / sizes[pick].sum(1), [0.025, 0.975])
    return {"batches": int(sizes.sum()), "days": len(scored), "ours": float(loss(ours, hit)[day >= days[4]].mean()), "gain": float(sums.sum() / sizes.sum()),
            "low": float(low), "high": float(high), "weights": use, "pass": bool(low > 0)}


def outcome(close: pd.Series, saved: int, steps: int) -> tuple[int, float, int] | None:
    """The first close after a batch was saved, the subnet's yardstick at that moment, and the range the price ended in."""
    start = -(-saved // STEP) * STEP
    span = np.arange(start - (WINDOW + steps) * STEP, start + 1, STEP)
    if start + steps * STEP not in close.index or not np.isin(span, close.index).all():
        return None
    past = np.log(close.loc[span].to_numpy())
    sigma = (past[steps:] - past[:-steps]).std()
    return start, float(sigma), int(np.searchsorted(EDGES, np.log(close[start + steps * STEP] / close[start]) / sigma))


def ours(closes: pd.DataFrame, start: int, sigma: dict[str, float]) -> dict[str, np.ndarray]:
    drawn = np.log(paths(closes.loc[start - 365 * 86400:start], seed=start))
    out = {}
    for k, coin in enumerate(TASKS):
        count = np.bincount(np.searchsorted(EDGES, drawn[:, TASKS[coin][1] - 1, k] / sigma[coin]), minlength=5) + 0.5
        out[coin] = count / count.sum()
    return out


def score() -> dict:
    from .prices import closes as load
    log = {r["file"]: r for r in map(json.loads, (miners.HOME / "log.jsonl").read_text().splitlines())}
    stamp = lambda t: int(pd.Timestamp(t, tz="UTC").timestamp())
    log = {f: r for f, r in log.items() if stamp(START) <= r["saved"] < stamp(STOP)}
    table = miners.table()
    table = table[table.file.isin(log)]
    first, last = min(r["saved"] for r in log.values()), max(r["saved"] for r in log.values())
    price = pd.DataFrame({coin: load(pair, first - 366 * 86400, last + 8 * 3600) for coin, (pair, _) in TASKS.items()}).dropna()
    rows = {}
    for f, r in log.items():
        ends = {coin: outcome(price[coin], r["saved"], steps) for coin, (_, steps) in TASKS.items()}
        if all(ends.values()):
            start = ends["eth"][0]
            rows[f] = r["saved"], start, ends, ours(price, start, {c: e[1] for c, e in ends.items()})
    late = table.opens - table.file.map({f: r["saved"] for f, r in log.items()})
    result = {}
    for name, part in (("all", table), ("live", table[late <= LIVE])):
        for coin, (_, steps) in TASKS.items():
            view, files = crowd(part, coin), sorted(rows)
            result[f"{coin}_{name}"] = judge(np.array([rows[f][0] for f in files]), np.array([rows[f][1] + steps * STEP for f in files]),
                                             np.array([rows[f][3][coin] for f in files]), np.array([view.get(f, np.zeros(5)) for f in files]),
                                             np.array([rows[f][2][coin][2] for f in files])) | {"with_view": len(view)}
    return result


if __name__ == "__main__":
    if time.time() < pd.Timestamp(READY, tz="UTC").timestamp():
        sys.exit(f"The test is scored once, after {READY} UTC.")
    out = miners.HOME / "result.json"
    if out.exists():
        sys.exit("Already scored.")
    out.write_text(json.dumps(score(), indent=1))
    print(out.read_text())
