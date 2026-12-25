"""Three real crash days for the radar: positions frozen the evening before, moved by on-chain pool prices, plus every real
liquidation and every owner who paid back or added collateral."""
from __future__ import annotations

import base64
import json

import numpy as np
import pandas as pd

from . import aave_v3, comet, hourly, pools, prob, replay
from .race_data import FOLDER as RACE_FOLDER, REPAY, SUPPLY
from .rpc import ROOT

NAMES = list(hourly.FACTORS)
STEP = 1200
SHOWN_USD = 250_000
OUT = ROOT / "data" / "replay" / "playback.json"


def path_of(start: int, end: int) -> pd.DataFrame:
    samples = pd.read_parquet(pools.PATH)
    samples = samples[(samples.seen - samples.index).abs() <= pools.LATE][NAMES]
    rows = samples.reindex(np.arange(start - start % 300, end + 1, 300)).ffill(limit=12)
    if rows.isna().any().any():
        raise RuntimeError("the price path has gaps")
    return rows / rows.iloc[0]


def rescuers(start: int, end: int) -> set[str] | None:
    """Aave borrowers whose debt was repaid or collateral topped up. None where the event log is incomplete."""
    folder, found = ROOT / "data" / "logs" / "aave_v3_moves", set()
    for low in range(start - start % 10_000, end + 1, 10_000):
        path = folder / f"{low}-{low + 9999}.parquet"
        if not path.exists():
            return None
        logs = pd.read_parquet(path)
        logs = logs[(logs.block > start) & (logs.block <= end) & logs.topic0.isin([SUPPLY, REPAY])]
        found |= set("0x" + logs.topic2.str[-40:])
    return found


def day(name: str) -> dict:
    d = replay.load(name)
    start, end = d["time"], replay.midnight(name) + 86400
    ratio = path_of(start, end)
    price = dict(zip(d["books"][0].assets, d["books"][0].price))
    edges = np.array(d["edges"])
    marks = np.concatenate([[d["block"]], edges])
    times = np.concatenate([[start], replay.midnight(name) + 3600 * np.arange(25)])
    when = lambda block: np.interp(block, marks, times)

    rows = []
    for book in d["books"]:
        book = book.take((book.debt_usd.sum(1) >= 1_000) & (book.margin.sum(1) >= 0))
        aave = book.protocol == "aave_v3"
        w = prob.by_factor(book.margin, book.assets if aave else [f"{book.protocol}:{a}" for a in book.assets], d["follows"], NAMES)
        rows.append(pd.DataFrame({"market": book.protocol, "user": book.users, "debt": book.debt_usd.sum(1), "w": list(w)}))
    table = pd.concat(rows, ignore_index=True)
    weights = np.stack(table.w)
    full = np.concatenate([ratio.to_numpy(), np.ones((len(ratio), 1))], 1)
    crossed = (weights @ full.T < 0).any(1)

    paid = d["aave"].assign(market="aave_v3")
    leader = paid.debt.map(d["follows"])
    at = np.minimum(((when(paid.block) - ratio.index[0]) // 300).astype(int), len(ratio) - 1)
    level = [1.0 if f == "USD" else ratio[f].iloc[i] for f, i in zip(leader, at)]
    paid["usd"] = [int(r) / 10 ** d["decimals"][a] * price[a] * v for r, a, v in zip(paid.debt_raw, paid.debt, level)]
    names = {address.lower(): "comet_" + m for m, address in comet.MARKETS.items()}
    quote = {address.lower(): comet.QUOTE.get(m) for m, address in comet.MARKETS.items()}
    other = d["comet"]
    other = other.assign(usd=[v * (price[quote[m]] if quote[m] else 1) for v, m in zip(other.debt_usd, other.market)],
                         market=other.market.map(names))
    hits = pd.concat([paid[["block", "market", "user", "usd"]], other[["block", "market", "user", "usd"]]])
    hits["time"] = when(hits.block)
    hits = hits[(hits.block > d["block"]) & (hits.time <= end)]
    first = hits.groupby(["market", "user"]).time.min()
    key = pd.MultiIndex.from_frame(table[["market", "user"]])
    table["hit"] = first.reindex(key).to_numpy()

    grid = np.arange(ratio.index[0], end + 1, STEP)
    spots = np.stack([prob.common_move(weights * np.append(ratio.loc[t], 1.0)) for t in grid], 1)
    need = np.where(np.isfinite(spots) & (spots <= 1), 100 * (1 - spots), np.where((weights @ full[:: STEP // 300].T) < 0, 0, 100))
    show = np.flatnonzero((table.debt >= SHOWN_USD) & (need.min(1) <= 60))
    show = show[np.argsort(-table.debt.to_numpy()[show])]
    main = np.array(NAMES)[np.abs(weights[:, :-1]).argmax(1)]

    aave = table.market == "aave_v3"
    moved = rescuers(d["block"], int(edges[-1]))
    escaped = crossed & aave & table.hit.isna()
    out = {"day": name, "start": int(ratio.index[0]), "step": STEP, "steps": len(grid), "positions": len(table),
           "debt": float(table.debt.sum()), "events": len(hits), "liquidated": hits.usd.groupby(np.searchsorted(grid, hits.time)).sum()
           .reindex(range(len(grid)), fill_value=0).cumsum().round().tolist(),
           "prices": {k: ratio[k].loc[grid].round(4).tolist() for k in ("ETH", "BTC")},
           "crossed": int((crossed & aave).sum()), "crossed_hit": int((crossed & aave & table.hit.notna()).sum()),
           "escaped_acted": None if moved is None else int(table.user[escaped].isin(moved).sum()),
           "calm": int((~crossed & aave).sum()),
           "calm_acted": None if moved is None else int(table.user[~crossed & aave].isin(moved).sum()),
           "dots": [[main[i], round(table.debt[i]), None if np.isnan(table.hit[i]) else int(np.searchsorted(grid, table.hit[i]))]
                    for i in show],
           "need": base64.b64encode(np.clip(np.round(need[show] * 4), 0, 255).astype(np.uint8).tobytes()).decode()}
    return out


def run() -> list[dict]:
    out = [day(name) for name in replay.DAYS]
    OUT.write_text(json.dumps(out))
    return out


if __name__ == "__main__":
    for d in run():
        print({k: v for k, v in d.items() if k not in ("dots", "need", "liquidated", "prices")}, len(d["dots"]),
              d["liquidated"][-1], min(d["prices"]["ETH"]))
