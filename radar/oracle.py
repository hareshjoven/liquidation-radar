from __future__ import annotations

import numpy as np
import pandas as pd

from .aave_v3 import word
from .rpc import MULTICALL3, ROOT, Rpc, call_data

GRID = 300  # blocks, about one hour


def history(rpc: Rpc, feeds: dict[str, tuple[str, bytes]], start: int, end: int,
            path=None) -> pd.DataFrame:
    path = path or ROOT / "data" / "oracle" / "history.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    cached = pd.read_parquet(path) if path.exists() else pd.DataFrame()
    if len(cached) and set(cached.columns) != {"time", *feeds}:
        cached = pd.DataFrame()
    blocks = [b for b in range(start - start % GRID + GRID, end + 1, GRID) if b not in cached.index]

    def one(block):
        time, *prices = rpc.multicall([(MULTICALL3, call_data("getCurrentBlockTimestamp()")), *feeds.values()], block)
        return [word(time)] + [word(p) / 1e8 if p else np.nan for p in prices]

    if blocks:
        fresh = pd.DataFrame(rpc.map(one, blocks), index=blocks, columns=["time", *feeds])
        cached = pd.concat([cached, fresh]).sort_index()
        cached.to_parquet(path)
    return cached.loc[start:end]


def follow(prices: pd.DataFrame, leaders: dict[str, str], still: float = 0.01) -> dict[str, str]:
    """The leader each asset tracked best over a day, or USD if its own daily move is under `still`."""
    logs = np.log(prices.where(prices > 0))
    out = {}
    for asset in prices:
        own = logs[asset].diff(24).std()
        error = {name: (logs[asset] - logs[leader]).diff(24).std() for name, leader in leaders.items()}
        out[asset] = min(error, key=error.get) if own > still else "USD"
    return out
