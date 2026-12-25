from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .book import Book
from .depth import REACH, Depth
from .prob import by_factor

HALF_ABOVE, SMALL_USD = 0.95, 2_000  # Aave v3 LiquidationLogic: CLOSE_FACTOR_HF_THRESHOLD, MIN_BASE_MAX_CLOSE_FACTOR


@dataclass
class Positions:
    """Every position of every protocol as rows; columns are the price factors, then dollars."""

    coll: np.ndarray
    line: np.ndarray  # collateral times liquidation threshold
    debt: np.ndarray
    bonus: np.ndarray
    whole: np.ndarray  # True where a liquidation always takes the whole position

    def take(self, rows) -> "Positions":
        return Positions(self.coll[rows], self.line[rows], self.debt[rows], self.bonus[rows], self.whole[rows])

    def reachable(self, low: np.ndarray, high: np.ndarray) -> np.ndarray:
        """Rows that can fall below a health factor of 1 at some price between `low` and `high`."""
        margin = self.line - self.debt
        risky = margin[:, :-1]
        worst = np.minimum(risky * low, risky * high).sum(1) + margin[:, -1]
        return np.flatnonzero(worst < 1e-9 * self.debt.sum(1))


def gather(books: list[Book], follows: dict[str, str], factors: list[str], min_debt: float = 100) -> Positions:
    parts = []
    for book in books:
        book = book.take(book.debt_usd.sum(1) >= min_debt)
        aave = book.protocol == "aave_v3"
        names = book.assets if aave else [f"{book.protocol}:{a}" for a in book.assets]
        value = book.coll_usd
        rate = np.maximum(np.array(book.params["bonus"]) if aave else np.ones(len(names)), 1)
        total = value.sum(1)
        bonus = np.divide(value @ rate, total, out=np.ones(len(total)), where=total > 0)
        parts.append([by_factor(t, names, follows, factors) for t in (value, value * book.lt, book.debt_usd)]
                     + [bonus, np.full(len(total), not aave)])
    return Positions(*(np.concatenate(column) for column in zip(*parts)))


def settle(p: Positions, margin: np.ndarray, outside: np.ndarray, sold: np.ndarray, depth: Depth | None) -> float:
    """Liquidate until every position is safe. Changes `p`, `margin` and `sold` in place, returns the debt repaid."""
    repaid = 0.0
    while True:
        fall = outside + (depth.impact(outside, sold) if depth else 0)
        price = np.append(np.exp(-fall), 1.0)
        hit = np.flatnonzero(margin @ price < 0)
        if not len(hit):
            return repaid
        coll, debt = p.coll[hit] * price, p.debt[hit] * price
        have, owe = coll.sum(1), debt.sum(1)
        whole, bonus = p.whole[hit], p.bonus[hit]
        health = (p.line[hit] @ price) / owe
        half = ~whole & (health > HALF_ABOVE) & (have >= SMALL_USD) & (owe >= SMALL_USD)
        pay = np.minimum(owe * np.where(half, 0.5, 1.0), have / bonus)
        take = np.divide(np.where(whole, have, pay * bonus), have, out=np.ones(len(have)), where=have > 0)
        # A cent of dust would keep a finished position in the loop.
        take = np.where(have * (1 - take) < 0.01, 1.0, take)
        sold += (coll[:, :-1] * take[:, None] * (1 - debt[:, :-1] / owe[:, None])).sum(0)
        repaid += float(pay.sum())
        p.coll[hit] *= (1 - take)[:, None]
        p.line[hit] *= (1 - take)[:, None]
        p.debt[hit] *= (1 - pay / owe)[:, None]
        margin[hit] = np.where((take < 1)[:, None], p.line[hit] - p.debt[hit], 0)


def run(start: Positions, falls: np.ndarray, hour: np.ndarray, depth: Depth | None) -> np.ndarray:
    """Debt repaid in each hour. `falls` is steps x factors: log fall of the outside price since the book."""
    deepest = np.maximum(falls.max(0), REACH) if depth else falls.max(0)
    p = start.take(start.reachable(np.exp(-deepest), np.exp(-falls.min(0))))
    margin, volume = p.line - p.debt, np.zeros(hour.max() + 1)
    sold = np.zeros(falls.shape[1])
    for k, outside in enumerate(falls):
        if k and hour[k] != hour[k - 1]:
            sold[:] = 0
        volume[hour[k]] += settle(p, margin, outside, sold, depth)
    return volume


def forced(start: Positions, falls: np.ndarray) -> np.ndarray:
    """Forced sales (shocks x factors) when the untouched book falls by each row of `falls` at once."""
    prices = np.column_stack([np.exp(-falls), np.ones(len(falls))])
    crossed = (start.line - start.debt) @ prices.T < 0
    sold = np.zeros(falls.shape)
    for k, fall in enumerate(falls):
        p = start.take(np.flatnonzero(crossed[:, k]))
        settle(p, p.line - p.debt, fall, sold[k], None)
    return sold


def reproduction(start: Positions, depth: Depth, shocks: np.ndarray, step: float = 0.01) -> tuple[np.ndarray, np.ndarray]:
    """R and K (shocks x factor sold x factor pushed) when all factors fall by each shock together."""
    m = len(depth.names)
    base = np.repeat(np.asarray(shocks, float)[:, None], m, 1)
    pushed = base[:, None] + step * np.eye(m)
    p = start.take(start.reachable(np.exp(-pushed.max((0, 1))), np.ones(m)))
    sold = forced(p, np.concatenate([base, pushed.reshape(-1, m)]))
    more = sold[len(base):].reshape(len(base), m, m).transpose(0, 2, 1) - sold[: len(base), :, None]
    dollars = np.array([depth.sold(b + step) - depth.sold(b) for b in base])[:, None]
    k = np.divide(more, dollars, out=np.where(more == 0, 0.0, np.inf), where=dollars > 0)
    r = np.full(len(base), np.inf)
    fine = np.isfinite(k).all((1, 2))
    r[fine] = np.abs(np.linalg.eigvals(k[fine])).max(1)
    return r, k
