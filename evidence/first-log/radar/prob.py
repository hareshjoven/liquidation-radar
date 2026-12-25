from __future__ import annotations

import numpy as np
from scipy.stats import norm


def by_factor(margin: np.ndarray, assets: list[str], follows: dict[str, str], factors: list[str]) -> np.ndarray:
    # The last column is the dollar part, which does not move.
    out = np.zeros((len(margin), len(factors) + 1))
    for j, asset in enumerate(assets):
        leader = follows[asset]
        out[:, -1 if leader == "USD" else factors.index(leader)] += margin[:, j]
    return out


def crossing(weights: np.ndarray, oracle: np.ndarray, steps: int) -> np.ndarray:
    prices = oracle[:, :steps]
    low, high = prices.min((0, 1)), prices.max((0, 1))
    risky, cash = weights[:, :-1], weights[:, -1]
    # Safe at every price's worst value over all paths means the probability is exactly zero.
    worst = np.where(risky > 0, risky * low, risky * high).sum(1) + cash
    out = np.zeros(len(weights))
    todo = np.flatnonzero(worst < 0)
    flat = prices.reshape(-1, prices.shape[2]).astype(np.float32).T
    for part in np.array_split(todo, max(1, len(todo) // 32)):
        if len(part):
            scale = np.abs(weights[part]).max(1, keepdims=True)
            value = (risky[part] / scale).astype(np.float32) @ flat + (cash[part, None] / scale).astype(np.float32)
            out[part] = (value.reshape(len(part), len(prices), steps) < 0).any(2).mean(1)
    return out


def common_move(weights: np.ndarray) -> np.ndarray:
    """Price level (1 = now) of all risky assets moving together at which margin is zero. 0 = no fall reaches it."""
    risky, cash = weights[:, :-1].sum(1), weights[:, -1]
    with np.errstate(divide="ignore", invalid="ignore"):
        level = -cash / risky
    return np.where(risky > 0, np.maximum(level, 0), np.where(level > 1, level, np.inf))


def gbm(level: np.ndarray, sigma: np.ndarray, steps: int) -> np.ndarray:
    # Reflection principle for driftless Brownian motion.
    with np.errstate(divide="ignore"):
        return np.minimum(1, 2 * norm.cdf(-np.abs(np.log(level)) / (sigma * np.sqrt(steps))))


def climatology(level: np.ndarray, closes: np.ndarray, steps: int) -> np.ndarray:
    """How often one price moved that far within `steps`, over the whole history given."""
    windows = np.lib.stride_tricks.sliding_window_view(closes[1:], steps)
    low = np.sort(windows.min(1) / closes[: len(windows)])
    high = np.sort(windows.max(1) / closes[: len(windows)])
    down = np.searchsorted(low, level, "left") / len(low)
    up = 1 - np.searchsorted(high, level, "right") / len(high)
    return np.where(level <= 1, down, up)
