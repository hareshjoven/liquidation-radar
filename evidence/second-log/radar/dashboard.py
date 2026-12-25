"""One self-contained HTML page from recorded files only: the forward ledger and the H3 replay. No network."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import score
from .hourly import FORWARD
from .rpc import ROOT

TEMPLATE = Path(__file__).with_name("dashboard.html")
OUT = ROOT / "dashboard" / "index.html"
H3 = ROOT / "data" / "replay" / "h3.json"
NAMES = {"aave_v3": "Aave v3"} | {f"comet_{m}": f"Compound {n}" for m, n in
                                  (("usdc", "USDC"), ("usdt", "USDT"), ("usds", "USDS"), ("weth", "WETH"),
                                   ("wsteth", "wstETH"), ("wbtc", "WBTC"))}
DEEPEST = 60


def hours(rows: list[dict]) -> dict:
    seen = {r["time"] // 3600 for r in rows}
    first, last = min(seen), max(seen)
    return {"records": len(rows), "first": rows[0]["time"], "last": rows[-1]["time"],
            "missing": [h * 3600 for h in range(first, last + 1) if h not in seen]}


def cliffs(table: pd.DataFrame) -> dict:
    """Debt by how far prices must fall together, in whole percents, for the health factor to pass below 1."""
    use = table[(table.health >= 1) & (table.level < 1) & (table.level > 1 - DEEPEST / 100)]
    fall = np.minimum(((1 - use.level) * 100).astype(int), DEEPEST - 1)
    out = {}
    for name, part in [("All", use), *use.groupby("main")]:
        at = fall[part.index]
        out[name] = {"debt": np.bincount(at, part.debt, DEEPEST).round().tolist(),
                     "count": np.bincount(at, minlength=DEEPEST).tolist()}
    return out


def riskiest(table: pd.DataFrame, count: int = 15) -> list[dict]:
    use = table[(table.health >= 1) & (table.debt >= score.MIN_DEBT_USD)].copy()
    use["at_risk"] = use.radar_24h * use.debt
    return [{"who": f"{r.user[:6]}…{r.user[-4:]}", "where": NAMES[r.protocol], "debt": round(r.debt), "health": round(r.health, 4),
             "main": r.main, "fall": round(1 - r.level, 4) if np.isfinite(r.level) else None, "h1": r.radar_1h, "h24": r.radar_24h,
             "clim": r.clim_24h, "gbm": r.gbm_24h}
            for r in use.nlargest(count, "at_risk").itertuples()]


def collect() -> dict:
    rows = score.ledger()
    last = rows[-1]
    table = pd.read_parquet(FORWARD / last["files"]["predictions"][0])
    markets = table.assign(risk=table.radar_24h * table.debt).groupby("protocol").agg(
        positions=("debt", "size"), debt=("debt", "sum"), odds=("radar_24h", "sum"), risk=("risk", "sum"))
    out = {"built": int(time.time()), "end": score.END, "log": hours(rows),
           "last": {k: last[k] for k in ("time", "block", "positions", "debt_usd", "expected_24h", "code", "preregistration")},
           "below_one": int((table.health < 1).sum()), "at_risk": round(float((table.radar_24h * table.debt).sum())),
           "gap": max(c["worst_gap_usd"] for c in last["checks"].values()),
           "history": [[r["time"], r["expected_24h"], r["positions"], r["debt_usd"]] for r in rows],
           "markets": [{"name": NAMES[k], **v} for k, v in markets.sort_values("debt", ascending=False).round(4).to_dict("index").items()],
           "cliffs": cliffs(table), "top": riskiest(table)}
    if H3.exists():
        h3 = json.loads(H3.read_text())
        out["h3"] = {k: h3[k] for k in ("all", "by_day", "hours")}
    return out


def build(path=OUT) -> dict:
    data = collect()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    path.write_text(TEMPLATE.read_text(encoding="utf8").replace("/*DATA*/null", text), encoding="utf8", newline="\n")
    return data


if __name__ == "__main__":
    made = build()
    print(OUT, "from", made["log"]["records"], "records,", len(made["log"]["missing"]), "missing hours")
