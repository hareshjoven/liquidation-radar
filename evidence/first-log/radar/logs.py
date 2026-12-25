from __future__ import annotations

from pathlib import Path

import pandas as pd

from .rpc import ROOT, Rpc

COLUMNS = ["block", "tx", "index", "address", "topic0", "topic1", "topic2", "topic3", "data"]


def to_frame(logs: list[dict]) -> pd.DataFrame:
    rows = []
    for log in logs:
        topics = (log["topics"] + [None] * 4)[:4]
        rows.append([int(log["blockNumber"], 16), log["transactionHash"], int(log["logIndex"], 16),
                     log["address"].lower(), *topics, log["data"]])
    frame = pd.DataFrame(rows, columns=COLUMNS)
    return frame.astype({"block": "int64", "index": "int64"})


def backfill(rpc: Rpc, name: str, address, topics: list, start: int, end: int, step: int = 10_000) -> pd.DataFrame:
    folder = ROOT / "data" / "logs" / name
    folder.mkdir(parents=True, exist_ok=True)

    def one(first: int) -> pd.DataFrame:
        last = min(first + step - 1, end)
        path: Path = folder / f"{first}-{last}.parquet"
        if path.exists():
            return pd.read_parquet(path)
        frame = to_frame(rpc.logs(address, topics, first, last))
        if last == first + step - 1:
            temporary = path.with_suffix(".tmp")
            frame.to_parquet(temporary)
            temporary.replace(path)
        return frame

    first = start - start % step
    parts = rpc.map(one, range(first, end + 1, step))
    frame = pd.concat([p for p in parts if len(p)] or parts[:1], ignore_index=True)
    frame = frame[(frame.block >= start) & (frame.block <= end)]
    if frame.duplicated(["tx", "index"]).any():
        raise RuntimeError(f"{name}: duplicate logs")
    return frame.reset_index(drop=True)
