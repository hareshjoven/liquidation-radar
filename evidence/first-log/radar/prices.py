from __future__ import annotations

import time

import numpy as np
import pandas as pd
import requests

from .rpc import ROOT

HOST = "https://data-api.binance.vision/api/v3/klines"
STEP = 300


def closes(pair: str, start: int, end: int) -> pd.Series:
    path = ROOT / "data" / "prices" / f"{pair}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    old = pd.read_parquet(path)["close"] if path.exists() else pd.Series(dtype=float)
    have = len(old) and old.index[0] <= start + STEP
    cursor = int(old.index[-1]) if have else start
    rows = {}
    with requests.Session() as session:
        while cursor + STEP <= end:
            reply = session.get(HOST, timeout=15, params={
                "symbol": pair, "interval": "5m", "limit": 1000, "startTime": cursor * 1000})
            reply.raise_for_status()
            bars = reply.json()
            done = [(b[0] // 1000 + STEP, float(b[4])) for b in bars if b[0] // 1000 + STEP <= min(end, time.time())]
            rows.update(done)
            if len(bars) < 1000 or not done:
                break
            cursor = done[-1][0]
    out = old if have else pd.Series(dtype=float)
    if rows:
        out = pd.concat([out, pd.Series(rows)])
        out = out[~out.index.duplicated(keep="last")].sort_index()
        out.to_frame("close").to_parquet(path)
    return out.loc[start:end]


def table(pairs: dict[str, str], start: int, end: int) -> pd.DataFrame:
    grid = np.arange(start + STEP - start % STEP, end + 1, STEP)
    frame = pd.DataFrame({name: closes(pair, start - 2 * STEP, end) for name, pair in pairs.items()})
    return frame.reindex(grid).ffill(limit=12)
