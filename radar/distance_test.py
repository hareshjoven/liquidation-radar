"""Scores the shortest path against simpler warnings on past books. Rules: docs/DISTANCE_TEST.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numba
import numpy as np
import pandas as pd
from scipy.stats import norm, qmc, rankdata

from . import aave_v3, nearest
from .book import Book
from .race_data import FIRST, FOLDER, LAST, Bulk
from .race_fit import DAY_BLOCKS
from .rpc import ROOT

TARGETS = [50e6, 10e6, 250e6]
WEEK = 7 * 288
OUT = ROOT / "data" / "distance"
RIVALS = ["calm", "near", "before", "together"]


@numba.njit(parallel=True, cache=True)
def closer(margin, risky, debt, moves, target, bound):
    """`nearest.reach`, skipping the sort for directions that cannot beat `bound`."""
    out = np.full(len(moves), np.inf)
    n, m = risky.shape
    for i in numba.prange(len(moves)):
        slope = np.zeros(n)
        for j in range(n):
            s = 0.0
            for k in range(m):
                s += risky[j, k] * moves[i, k]
            slope[j] = s
        limit, total = bound[i] * (1 + 1e-9), 0.0
        if np.isfinite(limit):
            for j in range(n):
                if slope[j] < 0 and margin[j] <= -slope[j] * limit:
                    total += debt[j]
            if total < target:
                continue
            at = np.flatnonzero((slope < 0) & (margin <= -slope * limit))
        else:
            at = np.flatnonzero(slope < 0)
        far = margin[at] / -slope[at]
        total = 0.0
        for j in np.argsort(far):
            total += debt[at[j]]
            if total >= target:
                out[i] = far[j]
                break
        low = moves[i].min()
        if low < 0 and out[i] * low < nearest.FLOOR:
            out[i] = np.inf
    return out


def search(weights, debt, root, target, seed=0) -> float:
    margin, risky = weights.sum(1), np.ascontiguousarray(weights[:, :-1])
    n = root.shape[1]
    start = nearest.unit(norm.ppf(np.clip(qmc.Sobol(n, seed=seed).random_base2(12), 1e-9, 1 - 1e-9)))
    far = closer(margin, risky, debt, start @ root.T, target, np.full(len(start), np.inf))
    pick = np.argsort(far)[:16]
    best, value = start[pick], far[pick]
    rng = np.random.default_rng(seed)
    for step in 0.3 * 0.72 ** np.arange(22):
        tries = nearest.unit(best[:, None] + step * rng.standard_normal((len(best), 48, n)))
        got = closer(margin, risky, debt, tries.reshape(-1, n) @ root.T, target, np.repeat(value, 48)).reshape(len(best), 48)
        k = got.argmin(1)
        better = got[np.arange(len(best)), k] < value
        best[better], value[better] = tries[np.flatnonzero(better), k[better]], got.min(1)[better]
    return float(value.min())


def shortest(weights, debt, history, target) -> float:
    root = np.linalg.cholesky(np.cov(history.T))
    return min(search(weights, debt, root, target, seed) for seed in (0, 1))


def repaid(taken: pd.DataFrame, book: Book, start: int, end: int, decimals: dict) -> float:
    price = dict(zip([a.lower() for a in book.assets], book.price))
    part = taken[(taken.block > start) & (taken.block <= end)]
    return float(sum(int(raw) / 10 ** decimals[a] * price[a] for raw, a in zip(part.debt_raw, part.debt)))


def row(block: int, taken: pd.DataFrame, follows: dict, decimals: dict) -> dict:
    book = Book.load(FOLDER / "books" / f"{block}.npz")
    closes = nearest.past_year(book.time)
    weights, debt = nearest.matrix([book], follows)
    year, week = nearest.daily(closes), nearest.daily(closes.iloc[-WEEK:])
    out = {"block": block, "time": book.time, "positions": len(debt)}
    for target in TARGETS:
        m = int(target / 1e6)
        out[f"year_{m}"] = shortest(weights, debt, year, target)
        out[f"week_{m}"] = shortest(weights, debt, week, target)
        out[f"together_{m}"] = nearest.along(weights, debt, -np.ones(weights.shape[1] - 1), target)
    eth = np.log(closes["ETH"].iloc[-WEEK - 1 :]).diff().dropna()
    health, owed = book.health(), book.debt_usd.sum(1)
    out["calm"] = float(eth.std())
    out["near"] = float(owed[(owed >= 1_000) & (health >= 1) & (health < 1.05)].sum())
    out["before"] = repaid(taken, book, block - DAY_BLOCKS, block, decimals)
    out["after"] = repaid(taken, book, block, block + DAY_BLOCKS, decimals)
    return out


def ranked(x: np.ndarray) -> np.ndarray:
    r = rankdata(x, axis=-1)
    r = r - r.mean(-1, keepdims=True)
    return r / np.sqrt((r**2).sum(-1, keepdims=True))


def danger(t: pd.DataFrame, target: int = 50) -> dict[str, np.ndarray]:
    return {"year": -t[f"year_{target}"].to_numpy(), "week": -t[f"week_{target}"].to_numpy(), "calm": t.calm.to_numpy(),
            "near": t.near.to_numpy(), "before": t.before.to_numpy(), "together": -t[f"together_{target}"].to_numpy()}


def score(t: pd.DataFrame, target: int = 50, draws: int = 10_000) -> dict:
    after = t.after.to_numpy()
    n = len(t)
    blocks = np.arange(n) // 5
    members = [np.flatnonzero(blocks == b) for b in range(blocks[-1] + 1)]
    rng = np.random.default_rng(0)
    picks = [np.concatenate([members[b] for b in rng.integers(len(members), size=len(members))]) for _ in range(draws)]
    rho, drawn = {}, {}
    for name, x in danger(t, target).items():
        rho[name] = float(ranked(x) @ ranked(after))
        drawn[name] = np.array([ranked(x[p]) @ ranked(after[p]) for p in picks])
    span = lambda v: [float(a) for a in np.nanpercentile(v, [2.5, 97.5])]
    big = after >= 10e6
    auc = {k: float((rankdata(x)[big].sum() - big.sum() * (big.sum() + 1) / 2) / (big.sum() * (~big).sum()))
           for k, x in danger(t, target).items()} if 0 < big.sum() < n else None
    out = {"books": n, "days_over_10m": int(big.sum()), "auc": auc,
           "rho": {k: {"value": v, "interval": span(drawn[k])} for k, v in rho.items()}}
    for ours in ("year", "week"):
        against = {k: {"value": rho[ours] - rho[k], "interval": span(drawn[ours] - drawn[k])} for k in RIVALS}
        out[ours] = {"means_something": out["rho"][ours]["interval"][0] > 0, "against": against,
                     "says_more": all(v["interval"][0] > 0 for v in against.values())}
    return out


def table() -> pd.DataFrame:
    OUT.mkdir(parents=True, exist_ok=True)
    rpc = Bulk()
    # The fitted model's file starts at the first book; `before` needs the day ahead of it too.
    taken = aave_v3.liquidations(rpc, FIRST - 10_000, LAST + 9_999)
    follows = json.loads((FOLDER / "follows.json").read_text())
    r = aave_v3.reserves(rpc, LAST)
    decimals = {a.lower(): int(d) for a, d in zip(r["assets"], r["decimals"])}
    rows = []
    for path in sorted((FOLDER / "books").glob("*.npz")):
        saved = OUT / "rows" / f"{path.stem}.json"
        if not saved.exists():
            saved.parent.mkdir(exist_ok=True)
            saved.write_text(json.dumps(row(int(path.stem), taken, follows, decimals)))
        rows.append(json.loads(saved.read_text()))
    return pd.DataFrame(rows).sort_values("block", ignore_index=True)


def results(t: pd.DataFrame) -> dict:
    calm = t.drop(t.after.nlargest(3).index)
    return {"target_50m": score(t), "target_10m": score(t, 10), "target_250m": score(t, 250), "without_three_largest": score(calm)}


def fifths(t: pd.DataFrame, name: str = "year_50") -> list[dict]:
    """The books in five equal groups, shortest distance first. Added after the test, for the chart."""
    order = t.sort_values(name, kind="stable", ignore_index=True)
    return [{"books": len(g), "from": float(g[name].min()), "to": float(g[name].max()), "after": float(g.after.sum()),
             "big": int((g.after >= 10e6).sum())} for _, g in order.groupby(order.index * 5 // len(order))]


def rescore() -> None:
    folder = Path(__file__).resolve().parent.parent / "evidence" / "distance"
    fresh = results(pd.read_csv(folder / "books.csv"))
    same = fresh == json.loads((folder / "result.json").read_text())
    print("the scores match the published ones" if same else "the scores differ from the published ones")
    sys.exit(not same)


def main() -> None:
    result = results(table())
    (OUT / "result.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


def check() -> None:
    """The faster search must agree with the dashboard's, on the live book whose distances are already public."""
    from . import score as ledger
    from .hourly import FORWARD, ORACLES, leaders
    from .comet import MARKETS
    from .rpc import Rpc

    last = ledger.ledger()[-1]
    books = [Book.load(FORWARD / last["files"][k][0]) for k in ("aave_v3", *("comet_" + m for m in MARKETS))]
    weights, debt = nearest.matrix(books, leaders(Rpc(), books, last["block"], ORACLES))
    closes = nearest.past_year(last["time"])
    for part in (closes, closes.iloc[-WEEK:]):
        history = nearest.daily(part)
        root = np.linalg.cholesky(np.cov(history.T))
        for target in TARGETS:
            print(target, search(weights, debt, root, target), nearest.search(weights, debt, root, target)[0])


if __name__ == "__main__":
    {"check": check, "rescore": rescore}.get("".join(sys.argv[1:]), main)()
