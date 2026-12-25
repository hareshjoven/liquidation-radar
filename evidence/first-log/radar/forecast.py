"""Scaled-history forecaster: tomorrow is a past day, stretched to today's expected volatility.

1. For each price, predict the variance of the next hour and of the rest of the day from
   exponentially weighted variances at several speeds (log-linear least squares).
2. Draw past 24-hour windows that began at a similar time of day. Every price uses the same
   window, so joint moves, fat tails and volatility bursts are the observed ones.
3. Scale each window by predicted volatility now / predicted volatility then.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.signal import lfilter

HOUR, DAY = 12, 288
HALF_LIVES = (HOUR, 6 * HOUR, DAY, 7 * DAY, 30 * DAY)
WARMUP = 14 * DAY


def ewma_variance(returns: np.ndarray, half_life: float) -> np.ndarray:
    keep = 0.5 ** (1 / half_life)
    first = returns[:DAY].var()
    return lfilter([1 - keep], [1, -keep], returns**2, axis=0, zi=[first * keep])[0]


def forward_variance(returns: np.ndarray, skip: int, steps: int) -> np.ndarray:
    total = np.concatenate([[0], np.cumsum(returns**2)])
    out = np.full(len(returns), np.nan)
    last = len(returns) - skip - steps
    t = np.arange(last)
    out[:last] = total[t + 1 + skip + steps] - total[t + 1 + skip]
    return out


def expected_volatility(returns: np.ndarray, skip: int, steps: int) -> np.ndarray:
    x = np.log(np.stack([ewma_variance(returns, h) for h in HALF_LIVES], 1) + 1e-12)
    x = np.column_stack([np.ones(len(x)), x])
    y = np.log(forward_variance(returns, skip, steps) + 1e-12)
    use = np.isfinite(y)
    use[:WARMUP] = False
    beta, *_ = np.linalg.lstsq(x[use], y[use], rcond=None)
    return np.exp(x @ beta / 2)


def paths(closes: pd.DataFrame, count: int = 4000, seed: int = 0, window_hours: float = 1.5) -> np.ndarray:
    if closes.isna().any().any():
        raise ValueError("price table has gaps")
    r = np.diff(np.log(closes.to_numpy()), axis=0)
    n = len(r)
    near = np.stack([expected_volatility(r[:, k], 0, HOUR) for k in range(r.shape[1])], 1)
    rest = np.stack([expected_volatility(r[:, k], HOUR, DAY - HOUR) for k in range(r.shape[1])], 1)
    starts = np.arange(WARMUP, n - DAY)
    gap = (n - 1 - starts) % DAY
    starts = starts[np.minimum(gap, DAY - gap) <= window_hours * HOUR]
    rng = np.random.default_rng(seed)
    pick = starts[((np.arange(count) + rng.random(count)) / count * len(starts)).astype(int)]
    move = r[pick[:, None] + 1 + np.arange(DAY)]
    move = move - r[WARMUP:].mean(0)
    move[:, :HOUR] *= (near[-1] / near[pick])[:, None]
    move[:, HOUR:] *= (rest[-1] / rest[pick])[:, None]
    return np.exp(np.cumsum(move, 1))


def as_oracle(spot: np.ndarray, start: np.ndarray, deviation: np.ndarray, heartbeat: int = HOUR) -> np.ndarray:
    # Push oracles move only on a deviation or a heartbeat. start = market price / oracle price now.
    market = spot * start
    out = np.empty_like(market)
    shown = np.ones((market.shape[0], market.shape[2]))
    age = np.zeros_like(shown)
    for step in range(market.shape[1]):
        age += 1
        move = (np.abs(market[:, step] / shown - 1) >= deviation) | (age >= heartbeat)
        shown = np.where(move, market[:, step], shown)
        age = np.where(move, 0, age)
        out[:, step] = shown
    return out
