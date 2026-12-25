from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from . import aave_v3, comet
from .hourly import FORWARD, digest
from .rpc import ROOT, Rpc

METHODS = ("radar", "clim", "gbm")
FLOOR = 1 / 8000
SECONDS = {"1h": 3600, "24h": 86400}
MIN_DEBT_USD = 1_000
END = 1_800_144_000  # 17 January 2027 00:00 UTC, end of the sample


def ledger() -> list[dict]:
    lines = (FORWARD / "ledger.jsonl").read_text().splitlines()
    previous, rows = "", []
    for line in lines:
        row = json.loads(line)
        if row["previous"] != hashlib.sha256(previous.encode()).hexdigest():
            raise ValueError(f"ledger chain broken at {row['time']}")
        name, expected = row["files"]["predictions"]
        if digest(FORWARD / name) != expected:
            raise ValueError(f"{name} changed after it was logged")
        rows.append(row)
        previous = line
    return rows


def block_at(rpc: Rpc, when: int, low: int, high: int) -> int:
    """Last block in [low, high) with timestamp <= when. Blocks are at least 12 seconds apart, which bounds each step."""
    time = rpc.timestamp(low)
    while high - low > 1:
        above = min(high, low + max(0, when - time) // 12 + 1)
        if above == high:
            above = high - 1
        found = rpc.timestamp(above)
        if found <= when:
            low, time = above, found
            continue
        high = above
        below = max(low, above - -(-(found - when) // 12))
        if below > low:
            low, time = below, rpc.timestamp(below)
    return low


def events(rpc: Rpc, start: int, end: int) -> pd.DataFrame:
    aave = aave_v3.liquidations(rpc, start, end)[["block", "user"]].assign(protocol="aave_v3")
    names = {address.lower(): "comet_" + market for market, address in comet.MARKETS.items()}
    other = comet.absorptions(rpc, start, end)
    return pd.concat([aave, other[["block", "user"]].assign(protocol=other.market.map(names))], ignore_index=True)


def losses(p: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    q = np.clip(p, FLOOR, 1 - FLOOR)
    return -np.where(y, np.log(q), np.log1p(-q)), (p - y) ** 2


def day_bootstrap(values: np.ndarray, weights: np.ndarray, draws: int = 10_000, seed: int = 0) -> list[float]:
    pick = np.random.default_rng(seed).integers(0, len(values), (draws, len(values)))
    means = values[pick].sum(1) / weights[pick].sum(1)
    return np.quantile(means, [0.025, 0.975]).tolist()


def score(rpc: Rpc, horizon: str, crossed=None) -> dict:
    """H1 counts real liquidations. H2 passes `crossed(row, keep, last block)`, true where the frozen position fell below 1."""
    head = rpc.block_number() - 3
    rows, now = ledger(), rpc.timestamp(head)
    if now < END:
        raise RuntimeError("the sample ends on 17 January 2027 00:00 UTC; nothing is scored before that")
    rows = [r for r in rows if r["time"] + SECONDS[horizon] <= END]
    if not rows:
        return {"horizon": horizon, "hours": 0}
    found = None if crossed else events(rpc, rows[0]["block"], head)
    daily, bins, accounts, days = [], [], set(), set()
    for row in rows:
        table = pd.read_parquet(FORWARD / row["files"]["predictions"][0])
        table = table[(table.debt >= MIN_DEBT_USD) & (table.health >= 1)]
        last = block_at(rpc, row["time"] + SECONDS[horizon], row["block"], head + 1)
        if crossed:
            y = crossed(row, table, last)
        else:
            hit = found[(found.block > row["block"]) & (found.block <= last)]
            keys = set(zip(hit.protocol, hit.user))
            y = np.array([k in keys for k in zip(table.protocol, table.user)])
        accounts |= {k for k, v in zip(zip(table.protocol, table.user), y) if v}
        day = row["time"] // 86400
        if y.any():
            days.add(day)
        out = {"day": day, "n": len(y), "hits": int(y.sum())}
        for method in METHODS:
            p = table[f"{method}_{horizon}"].to_numpy()
            log_loss, brier = losses(p, y)
            out["log_" + method], out["brier_" + method] = log_loss.sum(), brier.sum()
            bins.append(pd.DataFrame({"method": method, "p": p, "y": y,
                                      "bin": np.digitize(p, [1e-4, 1e-3, 1e-2, 0.05, 0.2, 0.5])}))
        daily.append(out)
    total = pd.DataFrame(daily).groupby("day").sum()
    n = total.n.to_numpy(float)
    result = {"horizon": horizon, "hours": len(rows), "days": len(total), "positions": int(n.sum()),
              "accounts_liquidated": len(accounts), "days_with_liquidations": len(days)}
    for method in METHODS:
        result[method] = {k: float(total[f"{k}_{method}"].sum() / n.sum()) for k in ("log", "brier")}
    for method in METHODS[1:]:
        gain = (total.log_radar - total[f"log_{method}"]).to_numpy()
        result[f"radar_minus_{method}"] = [float(gain.sum() / n.sum()), *day_bootstrap(gain, n)]
    table = pd.concat(bins).groupby(["method", "bin"]).agg(n=("y", "size"), predicted=("p", "mean"), seen=("y", "mean"))
    result["reliability"] = table.reset_index().to_dict("records")
    enough = len(accounts) >= 30 and len(days) >= 5
    better = all(result[f"radar_minus_{m}"][2] < 0 for m in METHODS[1:])
    result["verdict"] = ("pass" if better else "fail") if enough else "inconclusive: too few events"
    return result


if __name__ == "__main__":
    client = Rpc()
    out = [score(client, h) for h in SECONDS]
    (ROOT / "data" / f"score_h1_{FORWARD.name}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
