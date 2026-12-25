"""Race model: does the price reach the barrier before the owner moves it?

Price-only odds treat a position as frozen for 24 hours. Owners repay, top up, borrow more and withdraw.
For one simulated price path with log health factor x_h at the start of hour h and lowest value m_h inside it:

  a_k(h) = chance the owner's first move comes in hour h, k = safer or riskier, a logit in x_h, its change and the account
  q(m)   = chance a position whose log health touched m in an hour is liquidated in that hour. Just above the limit it
           depends on m / v, with v the position's own daily swing: a loan whose two sides move together never drifts over
  S(h)   = chance that neither has happened before hour h
  J      = the size of a safer move (change in log health), as observed
  L      = the log health a riskier move lands on, as observed. Aave refuses a loan or withdrawal that would land below 0,
           so a level is kept here and not a change

  P(liquidated) = E over paths of  sum_h S(h) * [ a_1(h) * E_J q(M_h + J) + a_2(h) * E_L q(L + M_h - x_h)
                                                  + (1 - a_1(h) - a_2(h)) * q(m_h) ],   M_h = min_{s>=h} m_s

The sum over owner behaviour is exact for each path, so only prices are simulated. One move per horizon: J and L are
net of everything the owner does until it ends.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
from numba import njit, prange
from scipy.optimize import minimize

from . import prob

KNOTS = np.array([0.0, 0.03, 0.06, 0.1, 0.2, 0.4, 0.8])
BINS = np.array([0.05, 0.1, 0.2, 0.4, 0.8])
SPAN, CELLS = 1.5, 301  # table of E_J q over [-SPAN, SPAN]
NEAR = 0.1
PATH_TERMS = len(KNOTS) + 3
STEPS = 12


def bend(x: np.ndarray) -> np.ndarray:
    """Straight pieces between the knots, so the response to health can take any shape."""
    ends = np.append(KNOTS[1:], 2.0)
    return np.stack([np.clip(x - a, -0.1 if a == 0 else 0, b - a) for a, b in zip(KNOTS, ends)], -1)


def path_terms(x: np.ndarray, start: np.ndarray, recent: np.ndarray) -> np.ndarray:
    move = x - start
    return np.concatenate([bend(x), np.maximum(-move, 0)[..., None], np.maximum(move, 0)[..., None],
                           (np.maximum(NEAR - x, 0) / NEAR * recent)[..., None]], -1)


def account_terms(debt: np.ndarray, week: np.ndarray, hours_since: np.ndarray) -> np.ndarray:
    """`week` = owner moves in the past 7 days, `hours_since` = hours since the last one (capped at 30 days)."""
    since = np.minimum(hours_since, 720)
    return np.stack([np.ones(len(debt)), np.log10(debt) - 4, np.log1p(week), np.log1p(since), (since < 24) * 1.0], -1)


def fit_moves(z: np.ndarray, kind: np.ndarray, weight: np.ndarray, ridge: float = 1.0) -> np.ndarray:
    """Weighted multinomial logit. kind 0 = no move, 1 = safer, 2 = riskier. Returns 2 x terms."""
    k = z.shape[1]
    hit = np.stack([kind == 1, kind == 2], 1).astype(float)

    def loss(flat):
        b = flat.reshape(2, k)
        e = np.exp(np.clip(z @ b.T, -30, 30))
        total = 1 + e.sum(1)
        value = (weight * (np.log(total) - (hit * np.log(e)).sum(1))).sum() + ridge * (b**2).sum() / 2
        return value, (((e / total[:, None] - hit) * weight[:, None]).T @ z + ridge * b).ravel()

    begin = np.zeros((2, k))
    begin[:, PATH_TERMS] = -7
    return minimize(loss, begin.ravel(), jac=True, method="L-BFGS-B", options={"maxiter": 500}).x.reshape(2, k)


EDGE = 0.03  # above this log health the hour is safe
STILL, FAR = 1e-4, 40.0  # smallest daily swing, and the most swings that count


def swing(line: np.ndarray, debt: np.ndarray, closes: np.ndarray, days: int = 30) -> np.ndarray:
    """Daily standard deviation of each position's log health at the past month's prices."""
    r = np.diff(np.log(closes[-days * 24 * STEPS :]), axis=0)
    w = (line / np.maximum(line.sum(1, keepdims=True), 1e-9) - debt / debt.sum(1, keepdims=True))[:, : r.shape[1]]
    return np.maximum(np.sqrt(np.einsum("ij,jk,ik->i", w, np.atleast_2d(np.cov(r.T)) * 24 * STEPS, w)), STILL)


def kill_terms(low: np.ndarray, debt: np.ndarray, sway: np.ndarray) -> np.ndarray:
    return np.stack([np.ones(low.shape), np.clip(-low, 0, 0.02), np.clip(-low - 0.02, 0, 0.1), np.clip(low, 0, EDGE),
                     np.log10(debt) - 4, np.clip(low / sway, 0, FAR)], -1)


def fit_kill(low: np.ndarray, debt: np.ndarray, sway: np.ndarray, hit: np.ndarray, ridge: float = 1e-3) -> np.ndarray:
    z = kill_terms(low, debt, sway)

    def loss(b):
        s = np.clip(z @ b, -30, 30)
        return (np.logaddexp(0, s) - hit * s).sum() + ridge * (b**2).sum() / 2, z.T @ (1 / (1 + np.exp(-s)) - hit) + ridge * b

    return minimize(loss, np.zeros(z.shape[1]), jac=True, method="L-BFGS-B").x


@dataclass
class Model:
    moves: np.ndarray  # 2 x (path terms + account terms)
    kill: np.ndarray
    sizes: list  # sizes[0][bin] = sorted changes in log health, sizes[1][bin] = sorted landing levels

    def save(self, path) -> None:
        path.write_text(json.dumps({"moves": self.moves.tolist(), "kill": self.kill.tolist(),
                                    "sizes": [[s.tolist() for s in row] for row in self.sizes]}))

    @classmethod
    def load(cls, path) -> "Model":
        raw = json.loads(path.read_text())
        return cls(np.array(raw["moves"]), np.array(raw["kill"]), [[np.array(s) for s in row] for row in raw["sizes"]])


@njit(cache=True)
def _kill(low, k0, k, sway):
    if low >= EDGE:
        return 0.0
    s = k0 + k[1] * min(max(-low, 0), 0.02) + k[2] * min(max(-low - 0.02, 0), 0.1) + k[3] * max(low, 0) + k[5] * min(max(low / sway, 0), FAR)
    return 1 / (1 + np.exp(-s))


@njit(parallel=True, cache=True)
def _race(start, low, account, recent, moves, kill, k0, sway, tables):
    """start, low: positions x paths x hours. tables: positions-independent E_J q, kind x bin x cell, scaled by k0 bucket."""
    n, paths, hours = start.shape
    out = np.zeros(n)
    ends = np.append(KNOTS[1:], 2.0)
    for i in prange(n):
        total = 0.0
        tail = np.empty(hours)
        for p in range(paths):
            worst = np.inf
            for h in range(hours - 1, -1, -1):
                worst = min(worst, low[i, p, h])
                tail[h] = worst
            alive, x0 = 1.0, start[i, p, 0]
            for h in range(hours):
                x = start[i, p, h]
                s1, s2 = account[i, 0], account[i, 1]
                for j in range(len(KNOTS)):
                    v = min(max(x - KNOTS[j], -0.1 if j == 0 else 0.0), ends[j] - KNOTS[j])
                    s1 += moves[0, j] * v
                    s2 += moves[1, j] * v
                fall, rise = max(x0 - x, 0.0), max(x - x0, 0.0)
                close = max(NEAR - x, 0.0) / NEAR * recent[i]
                j = len(KNOTS)
                s1 += moves[0, j] * fall + moves[0, j + 1] * rise + moves[0, j + 2] * close
                s2 += moves[1, j] * fall + moves[1, j + 1] * rise + moves[1, j + 2] * close
                e1, e2 = np.exp(min(s1, 30.0)), np.exp(min(s2, 30.0))
                whole = 1 + e1 + e2
                a1, a2 = e1 / whole, e2 / whole
                b = 0
                while b < len(BINS) and x >= BINS[b]:
                    b += 1
                for kind, a, at in ((0, a1, tail[h]), (1, a2, tail[h] - x)):
                    cell = (min(max(at, -SPAN), SPAN) + SPAN) / (2 * SPAN) * (CELLS - 1)
                    left = min(int(cell), CELLS - 2)
                    w = cell - left
                    t = tables[i, kind, b]
                    total += alive * a * (t[left] * (1 - w) + t[left + 1] * w)
                stay = alive * (1 - a1 - a2)
                q = _kill(low[i, p, h], k0[i], kill, sway[i])
                total += stay * q
                alive = stay * (1 - q)
                if alive < 1e-7:
                    break
        out[i] = total / paths
    return out


def size_tables(model: Model, k0: np.ndarray, sway: np.ndarray, levels: int = 10) -> tuple[np.ndarray, np.ndarray]:
    """E_J q(m + J) on a grid of m, for a few debt sizes and swings; each position uses the nearest of each."""
    grid = np.linspace(-SPAN, SPAN, CELLS)
    at = (np.arange(levels) + 0.5) / levels
    bases, swings = np.quantile(k0, at), np.exp(np.quantile(np.log(sway), at))
    out = np.zeros((levels, levels, 2, len(BINS) + 1, CELLS), np.float32)
    k = model.kill
    for kind, row in enumerate(model.sizes):
        for b, jumps in enumerate(row):
            m = grid[:, None] + np.quantile(jumps, (np.arange(200) + 0.5) / 200)[None]
            shape = k[1] * np.clip(-m, 0, 0.02) + k[2] * np.clip(-m - 0.02, 0, 0.1) + k[3] * np.maximum(m, 0)
            for c, v in enumerate(swings):
                full = shape + k[5] * np.clip(m / v, 0, FAR)
                for a, base in enumerate(bases):
                    out[a, c, kind, b] = np.where(m >= EDGE, 0, 1 / (1 + np.exp(-(base + full)))).mean(1)
    near = np.abs(k0[:, None] - bases).argmin(1) * levels + np.abs(np.log(sway)[:, None] - np.log(swings)).argmin(1)
    return out.reshape(-1, *out.shape[2:]), near


@njit(parallel=True, cache=True)
def _tracks(line, debt, flat, paths, hours):
    """Log distance to the limit: at each hour's start, and its lowest value within the hour, both ends included."""
    n, factors, steps = len(line), len(flat), hours * STEPS + 1
    start, low = np.empty((n, paths, hours), np.float32), np.empty((n, paths, hours), np.float32)
    for i in prange(n):
        up, down = np.zeros(paths * steps, np.float32), np.zeros(paths * steps, np.float32)
        for j in range(factors):
            if line[i, j] != 0:
                up += line[i, j] * flat[j]
            if debt[i, j] != 0:
                down += debt[i, j] * flat[j]
        up /= down
        for p in range(paths):
            for h in range(hours):
                first = p * steps + h * STEPS
                worst = up[first]
                for k in range(first + 1, first + STEPS + 1):
                    worst = min(worst, up[k])
                start[i, p, h] = np.log(max(up[first], np.float32(1e-3)))
                low[i, p, h] = np.log(max(worst, np.float32(1e-3)))
    return start, low


def odds(model: Model, line: np.ndarray, debt: np.ndarray, shown: np.ndarray, account: np.ndarray, recent: np.ndarray,
         sway: np.ndarray, hours: int = 24, chunk: int = 256) -> np.ndarray:
    """line, debt: positions x (factors + dollars). shown: paths x 5-minute steps x factors, 1 = now."""
    paths = shown.shape[0]
    prices = np.concatenate([np.ones((paths, 1, shown.shape[2])), shown[:, : hours * STEPS]], 1)
    prices = np.concatenate([prices, np.ones(prices.shape[:2] + (1,))], 2).astype(np.float32)
    flat = np.ascontiguousarray(prices.reshape(-1, prices.shape[2]).T)
    owed = debt.sum(1)
    k0 = model.kill[0] + model.kill[4] * (np.log10(owed) - 4)
    tables, level = size_tables(model, k0, sway)
    fixed = account @ model.moves[:, PATH_TERMS:].T
    out = np.zeros(len(line))
    for lo in range(0, len(line), chunk):
        rows = slice(lo, lo + chunk)
        start, low = _tracks(line[rows].astype(np.float32), debt[rows].astype(np.float32), flat, paths, hours)
        out[rows] = _race(start, low, fixed[rows], recent[rows], model.moves, model.kill, k0[rows], sway[rows],
                          tables[level[rows]])
    return out


def exposures(book, follows: dict[str, str], factors: list[str]) -> tuple[np.ndarray, np.ndarray]:
    return (prob.by_factor(book.coll_usd * book.lt, book.assets, follows, factors),
            prob.by_factor(book.debt_usd, book.assets, follows, factors))
