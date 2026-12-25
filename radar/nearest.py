"""The least unusual one-day price move that makes a given amount of debt liquidatable.

Structural engineers ask the same of a bridge: which mix of loads is the likeliest to break it (the "design point").

A position's margin is linear in prices, so along one direction every position fails at an exact distance. For a direction the
smallest move reaching the target is therefore exact; only the direction is searched. Distance is measured in units of
the past year's daily moves, correlations included.
"""
from __future__ import annotations

import base64
import json
import sys

import numpy as np
import numba
import pandas as pd
from scipy.stats import qmc, norm

from . import must, pools, prob, score
from .book import Book
from .comet import MARKETS
from .hourly import FACTORS, FORWARD, HORIZONS, leaders
from .rpc import ROOT

NAMES = list(FACTORS)
DAY = HORIZONS["24h"]
TARGETS = [10e6, 25e6, 50e6, 100e6, 250e6, 500e6]
OUT = ROOT / "data" / "nearest.json"
BOARD = ROOT / "data" / "board.json"
CRASHES = ["2026-02-05", "2026-02-06", "2026-12-04"]
FLOOR = -0.95


def daily(closes: pd.DataFrame) -> np.ndarray:
    x = closes.to_numpy()
    return x[DAY:] / x[:-DAY] - 1


@numba.njit(parallel=True, cache=True)
def reach(margin, risky, debt, moves, target):
    """For each direction: how far along it debts adding up to the target have a margin below zero."""
    out = np.empty(len(moves))
    for i in numba.prange(len(moves)):
        slope = np.zeros(len(margin))
        for k in range(moves.shape[1]):
            slope += risky[:, k] * moves[i, k]
        at = np.flatnonzero(slope < 0)
        far = margin[at] / -slope[at]
        order = np.argsort(far)
        total, out[i] = 0.0, np.inf
        for j in order:
            total += debt[at[j]]
            if total >= target:
                out[i] = far[j]
                break
        low = moves[i].min()
        if low < 0 and out[i] * low < FLOOR:
            out[i] = np.inf
    return out


def unit(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


def search(weights: np.ndarray, debt: np.ndarray, root: np.ndarray, target: float, seed: int = 0) -> tuple[float, np.ndarray]:
    """Shortest distance and its move. `root @ u` is the price move of a unit-distance direction u."""
    margin, risky = weights.sum(1), weights[:, :-1]
    n = root.shape[1]
    start = unit(norm.ppf(np.clip(qmc.Sobol(n, seed=seed).random_base2(12), 1e-9, 1 - 1e-9)))
    far = reach(margin, risky, debt, start @ root.T, target)
    pick = np.argsort(far)[:16]
    best, value = start[pick], far[pick]
    rng = np.random.default_rng(seed)
    for step in 0.3 * 0.72 ** np.arange(22):
        tries = unit(best[:, None] + step * rng.standard_normal((len(best), 48, n)))
        got = reach(margin, risky, debt, tries.reshape(-1, n) @ root.T, target).reshape(len(best), 48)
        k = got.argmin(1)
        better = got[np.arange(len(best)), k] < value
        best[better], value[better] = tries[np.flatnonzero(better), k[better]], got.min(1)[better]
    i = value.argmin()
    return float(value[i]), value[i] * (root @ best[i])


def floor(weights: np.ndarray, debt: np.ndarray, cover: np.ndarray, target: float) -> float:
    """No move shorter than this reaches the target, whatever the search missed.

    One position alone fails first at its margin divided by its typical daily swing. A move that breaks a group is at least as long as the
    largest of those distances in the group, so the group with the smallest ones sets the floor.
    """
    margin, risky = weights.sum(1), weights[:, :-1]
    swing = np.sqrt(np.einsum("ij,jk,ik->i", risky, cover, risky))
    own = np.divide(margin, swing, out=np.full(len(margin), np.inf), where=swing > 0)
    order = np.argsort(own)
    k = np.searchsorted(np.cumsum(debt[order]), target)
    return float(own[order[k]]) if k < len(order) else np.inf


def along(weights, debt, move, target) -> float:
    return float(reach(weights.sum(1), weights[:, :-1], debt, np.asarray(move, float)[None], target)[0])


def study(weights: np.ndarray, debt: np.ndarray, history: np.ndarray, targets=TARGETS) -> list[dict]:
    cover = np.cov(history.T)
    root = np.linalg.cholesky(cover)
    inverse = np.linalg.inv(cover)
    length = lambda m: float(np.sqrt(m @ inverse @ m))
    out = []
    for target in targets:
        found, move = search(weights, debt, root, target)
        if not np.isfinite(found):
            continue
        far = found
        for eps in (5e-5, 1e-3, 1e-2):
            far, move, low, branches = must.pin(weights, debt, root, target, far, move, FLOOR, eps)
            if low:
                break
        # A hair past the edge, so rounding cannot leave the last position just above its line.
        price = np.append(1 + move * (1 + 1e-9), 1.0)
        hit = weights @ price < 0
        joint = along(weights, debt, -np.ones(len(move)), target)
        toward = history @ inverse @ move / far
        out.append({"target": target, "distance": far, "search": found, "floor": max(low, floor(weights, debt, cover, target)), "branches": branches,
                    "move": dict(zip(NAMES, move.tolist())),
                    "debt": float(debt[hit].sum()), "count": int(hit.sum()), "largest": float(debt[hit].max()),
                    "seen": float((toward >= far).mean()),
                    "joint_fall": joint if np.isfinite(joint) else None,
                    "joint_distance": length(np.full(len(move), joint)) if np.isfinite(joint) else None})
    return out


def led_by(weights: np.ndarray, debt: np.ndarray, history: np.ndarray, target: float) -> list[dict]:
    """One asset leads and the others move with it by their usual amount. How far must the leader go?"""
    cover = np.cov(history.T)
    out = []
    for k, name in enumerate(NAMES):
        for sign in (-1, 1):
            x = along(weights, debt, sign * cover[k] / cover[k, k], target)
            if np.isfinite(x):
                out.append({"asset": name, "move": sign * x, "sigmas": x / float(np.sqrt(cover[k, k])),
                            "seen": float((sign * history[:, k] >= x).mean())})
    return sorted(out, key=lambda r: r["sigmas"])


def kept(book: Book, min_debt: float) -> Book:
    return book.take((book.debt_usd.sum(1) >= min_debt) & (book.margin.sum(1) >= 0))


def matrix(books: list[Book], follows: dict, min_debt: float = 1_000) -> tuple[np.ndarray, np.ndarray]:
    parts, owed = [], []
    for book in books:
        book = kept(book, min_debt)
        names = book.assets if book.protocol == "aave_v3" else [f"{book.protocol}:{a}" for a in book.assets]
        parts.append(prob.by_factor(book.margin, names, follows, NAMES))
        owed.append(book.debt_usd.sum(1))
    return np.concatenate(parts), np.concatenate(owed)


def packed(table, kind) -> str:
    return base64.b64encode(np.ascontiguousarray(table, kind).tobytes()).decode()


def crash(closes: pd.DataFrame, day: str) -> list[float]:
    """The 24-hour window ending that day (UTC) in which ETH fell most."""
    start = int(pd.Timestamp(day, tz="UTC").timestamp())
    moves = closes / closes.shift(DAY) - 1
    moves = moves[(moves.index >= start) & (moves.index < start + 86400)].dropna()
    return moves.loc[moves.ETH.idxmin()].round(5).tolist()


def again(weights: np.ndarray, debt: np.ndarray, closes: pd.DataFrame, every: int = 12) -> tuple[np.ndarray, list[dict]]:
    """Each past 24-hour window (one an hour) and, for each UTC day, the one ending then that would break most debt if it came now."""
    moves = (closes / closes.shift(DAY) - 1).dropna().iloc[::every]
    x = moves.to_numpy()
    broken = np.concatenate([(part @ weights[:, :-1].T + weights.sum(1) < 0) @ np.column_stack([debt, np.ones(len(debt))])
                             for part in np.array_split(x, 40)])
    table = pd.DataFrame(broken, columns=["debt", "count"]).assign(at=np.arange(len(x)), day=moves.index // 86400)
    worst = table.sort_values(["debt", "at"], ascending=[False, True]).drop_duplicates("day").sort_values("day")
    return x, [{"day": int(r.day), "debt": round(r.debt), "count": int(r.count), "at": int(r.at)} for r in worst.itertuples(index=False)]


def board(books: list[Book], follows: dict, closes: pd.DataFrame, days: list[str], min_debt: float = 10_000) -> dict:
    """What the page needs to answer any price move by itself."""
    weights, debt = matrix(books, follows, min_debt)
    who = [[u, b.protocol] for b in books for u in kept(b, min_debt).users]
    order = np.argsort(-debt)
    everyone = matrix(books, follows)[1]
    cover = np.cov(daily(closes).T)
    past, days_again = again(weights, debt, closes)
    named = int((debt >= 100_000).sum())
    return {"names": NAMES, "price": closes.iloc[-1].tolist(), "cover": cover.tolist(), "inverse": np.linalg.inv(cover).tolist(),
            "count": len(debt), "share": float(debt.sum() / everyone.sum()), "min_debt": min_debt,
            "weights": packed(weights[order], "<f4"), "debt": packed(debt[order], "<f4"), "who": [who[i] for i in order[:named]],
            "year": packed(np.round(past * 1e4), "<i2"), "again": days_again,
            "crashes": [{"day": d, "move": crash(closes, d)} for d in days]}


def past_year(when: int) -> pd.DataFrame:
    samples = pd.read_parquet(pools.PATH)
    samples = samples[(samples.seen - samples.index).abs() <= pools.LATE][pools.NAMES]
    grid = np.arange(samples.index[0], samples.index[-1] + 1, pools.STEP)
    return samples.reindex(grid).ffill(limit=12).loc[:when].iloc[-365 * DAY :][NAMES].dropna()


def run(block: int | None = None) -> dict:
    from .hourly import ORACLES
    from .rpc import Rpc

    row = [r for r in score.ledger() if block in (None, r["block"])][-1]
    books = [Book.load(FORWARD / row["files"][k][0]) for k in ("aave_v3", *("comet_" + m for m in MARKETS))]
    follows = leaders(Rpc(), books, row["block"], ORACLES)
    weights, debt = matrix(books, follows)
    closes = past_year(row["time"])
    history = daily(closes)
    out = {"time": row["time"], "block": row["block"], "positions": len(debt),
           "windows": len(history), "paths": study(weights, debt, history),
           "led_by": {str(int(t)): led_by(weights, debt, history, t) for t in TARGETS}}
    OUT.write_text(json.dumps(out, indent=1))
    BOARD.write_text(json.dumps(board(books, follows, closes, CRASHES)))
    return out


if __name__ == "__main__":
    print(json.dumps(run(int(sys.argv[1]) if sys.argv[1:] else None), indent=1))
