"""Scores for H2 (barrier odds) and H4 (price forecaster). Choices the plan left open: docs/SCORING_H2_H4.md."""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

from . import comet, forecast, hourly, pools, prices, score
from .aave_v3 import word
from .book import Book
from .hourly import FORWARD
from .rpc import ROOT, Rpc

EVERY = 25  # blocks between oracle readings, from the plan
DAY = 288
PAIRS = {k: ("PAXG" if k == "XAU" else k) + "USDT" for k in hourly.FACTORS}  # first log only


def oracle_prices(rpc: Rpc, feeds: dict, start: int, end: int, path) -> pd.DataFrame:
    """The protocols' own prices every 25 blocks. An unanswered feed keeps its last answer."""
    old = pd.read_parquet(path) if path.exists() else pd.DataFrame()
    if len(old) and set(old.columns) != set(feeds):
        old = pd.DataFrame()
    todo = [b for b in range(start - start % EVERY + EVERY, end + 1, EVERY) if b not in old.index]

    def one(block):
        return [word(x) / 1e8 if x else np.nan for x in rpc.multicall(list(feeds.values()), block)]

    for lo in range(0, len(todo), 500):
        part = todo[lo : lo + 500]
        old = pd.concat([old, pd.DataFrame(rpc.map(one, part), index=part, columns=list(feeds))]).sort_index()
        old.to_parquet(path)
    return old[list(feeds)].ffill()


def books_of(row: dict) -> list[Book]:
    return [Book.load(FORWARD / row["files"][k][0]) for k in ("aave_v3", *("comet_" + m for m in comet.MARKETS))]


def ever_below(margin: np.ndarray, ratio: np.ndarray) -> np.ndarray:
    """margin: positions x assets, ratio: times x assets (1 = price at the forecast)."""
    held = (margin != 0).any(0)
    if not np.isfinite(ratio[:, held]).all():
        raise ValueError("a held asset has no oracle price")
    return ((margin[:, held] @ ratio[:, held].T) < 0).any(1) if len(ratio) else np.zeros(len(margin), bool)


def crossings(seen: pd.DataFrame):
    def crossed(row: dict, table: pd.DataFrame, last: int) -> np.ndarray:
        books, out = books_of(row), {}
        usd = dict(zip(books[0].assets, books[0].price))
        times = seen.loc[row["block"] + 1 : last]
        for book in books:
            name = book.protocol
            market = name.removeprefix("comet_")
            quote = usd[comet.QUOTE[market]] if market in comet.QUOTE else 1.0
            columns = book.assets if name == "aave_v3" else [f"{name}:{a}" for a in book.assets]
            hit = ever_below(book.margin, times[columns].to_numpy() / (book.price / quote))
            out |= {(name, u): bool(h) for u, h in zip(book.users, hit)}
        return np.array([out[k] for k in zip(table.protocol, table.user)])

    return crossed


def barrier(rpc: Rpc) -> list[dict]:
    rows = score.ledger()
    head = rpc.block_number() - 3
    if rpc.timestamp(head) < score.END:
        raise RuntimeError("the sample ends on 17 January 2027 00:00 UTC; nothing is scored before that")
    end = score.block_at(rpc, score.END, rows[-1]["block"], head + 1)
    feeds: dict = {}
    for row in rows:
        feeds |= hourly.feeds(books_of(row))
    seen = oracle_prices(rpc, feeds, rows[0]["block"], end, FORWARD / "oracle_25.parquet")
    return [score.score(rpc, h, crossings(seen)) for h in score.SECONDS]


def crps(draws: np.ndarray, truth: float) -> float:
    x = np.sort(draws)
    n = len(x)
    spread = 2 * (x * (2 * np.arange(1, n + 1) - n - 1)).sum() / n**2
    return float(np.abs(x - truth).mean() - spread / 2)


def change_scores(closes: pd.DataFrame, later: np.ndarray, seed: int) -> dict:
    """CRPS in basis points of the 24-hour change, for the forecaster and for a driftless random walk."""
    names = list(closes.columns)
    ends = forecast.paths(closes, seed=seed)[:, DAY - 1]
    sigma = np.diff(np.log(closes.to_numpy()), axis=0).std(0)
    normal = norm.ppf((np.arange(4000) + 0.5) / 4000)
    out = {}
    for k in (names.index("ETH"), names.index("BTC")):
        truth = 1e4 * (later[k] / closes.iloc[-1, k] - 1)
        out[names[k]] = (crps(1e4 * (ends[:, k] - 1), truth),
                         crps(1e4 * (np.exp(sigma[k] * np.sqrt(DAY) * normal) - 1), truth))
    return out


def forecaster(rpc: Rpc) -> dict:
    rows = [r for r in score.ledger() if r["time"] + 86400 <= score.END]
    head = rpc.block_number() - 3
    now = rpc.timestamp(head)
    if now < score.END:
        raise RuntimeError("the sample ends on 17 January 2027 00:00 UTC; nothing is scored before that")
    if FORWARD.name == "forward":
        table = prices.table(PAIRS, rows[0]["time"] - 380 * 86400, now)
    else:
        table = pools.closes(rpc, rows[0]["time"] - 380 * 86400, head, now)
    table = table[list(hourly.FACTORS)]
    lines = []
    for row in rows:
        known = table.loc[: row["time"]].iloc[-365 * DAY :]
        at = known.index[-1] + 86400
        if at in table.index and table.loc[at].notna().all():
            lines.append((row["time"] // 86400, change_scores(known, table.loc[at].to_numpy(), row["block"])))
    out = {"hours": len(lines), "without_outcome": len(rows) - len(lines)}
    for name in ("ETH", "BTC"):
        daily = pd.DataFrame([(d, *s[name], 1) for d, s in lines], columns=["day", "radar", "gbm", "n"]).groupby("day").sum()
        gain, n = (daily.radar - daily.gbm).to_numpy(), daily.n.to_numpy(float)
        out[name] = {"radar": daily.radar.sum() / n.sum(), "gbm": daily.gbm.sum() / n.sum(), "days": len(n),
                     "radar_minus_gbm": [gain.sum() / n.sum(), *score.day_bootstrap(gain, n)]}
    out["verdict"] = "pass" if all(out[k]["radar_minus_gbm"][2] < 0 for k in ("ETH", "BTC")) else "fail"
    return out


if __name__ == "__main__":
    client = Rpc()
    result = {"h2": barrier, "h4": forecaster}[sys.argv[1]](client)
    (ROOT / "data" / f"score_{sys.argv[1]}_{FORWARD.name}.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
