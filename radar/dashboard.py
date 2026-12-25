"""One self-contained HTML page from recorded files only: the forward ledger and the H3 replay. No network."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import distance_test, score
from .hourly import FORWARD
from .rpc import ROOT

TEMPLATE = Path(__file__).with_name("dashboard.html")
OUT = ROOT / "dashboard" / "index.html"
H3 = ROOT / "data" / "replay" / "h3.json"
NAMES = {"aave_v3": "Aave v3"} | {f"comet_{m}": f"Compound {n}" for m, n in
                                  (("usdc", "USDC"), ("usdt", "USDT"), ("usds", "USDS"), ("weth", "WETH"),
                                   ("wsteth", "wstETH"), ("wbtc", "WBTC"))}
RACE = ROOT / "data" / "race" / "result.json"
DISTANCE = ROOT / "data" / "distance" / "result.json"
EXTRA = {"race": RACE, "nearest": ROOT / "data" / "nearest.json", "board": ROOT / "data" / "board.json",
         "films": ROOT / "data" / "replay" / "playback.json"}
FIRST = {"last", "board", "nearest"}


def hours(rows: list[dict]) -> dict:
    seen = {r["time"] // 3600 for r in rows}
    first, last = min(seen), max(seen)
    return {"records": len(rows), "first": rows[0]["time"], "last": rows[-1]["time"],
            "missing": [h * 3600 for h in range(first, last + 1) if h not in seen]}


def riskiest(table: pd.DataFrame, count: int = 12) -> list[dict]:
    use = table[(table.health >= 1) & (table.debt >= score.MIN_DEBT_USD)].copy()
    use["at_risk"] = use.radar_24h * use.debt
    return [{"who": short(r.user), "where": NAMES[r.protocol], "debt": round(r.debt), "health": round(r.health, 4),
             "main": r.main, "fall": round(1 - r.level, 4) if np.isfinite(r.level) else None, "h1": r.radar_1h, "h24": r.radar_24h,
             "clim": r.clim_24h, "gbm": r.gbm_24h}
            for r in use.nlargest(count, "at_risk").itertuples()]


def short(user: str) -> str:
    return f"{user[:6]}…{user[-4:]}"


def raw(text: str, kind: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(text), kind)


def text(values: np.ndarray) -> str:
    return base64.b64encode(values.tobytes()).decode()


def slim(board: dict) -> dict:
    """The same numbers in less space: only weights that aren't zero, and past moves as hour-to-hour differences."""
    names = len(board["names"])
    weights = raw(board["weights"], "<f4").reshape(-1, names + 1)
    year = raw(board["year"], "<i2").reshape(-1, names)
    steps = np.diff(year, axis=0, prepend=np.zeros((1, names), "<i2")).astype("<i2").T.ravel().view(np.uint8)
    return board | {"has": text(np.packbits(weights != 0, axis=1, bitorder="little")), "weights": text(weights[weights != 0]),
                    "year": text(np.concatenate([steps[::2], steps[1::2]])), "year_rows": len(year)}


def slim_film(film: dict) -> dict:
    need = raw(film["need"], np.uint8).reshape(len(film["dots"]), film["steps"])
    return film | {"need": text(np.diff(need, axis=1, prepend=np.zeros((len(need), 1), np.uint8)))}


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
           "stamps": [r["time"] for r in rows],
           "top": riskiest(table)}
    if H3.exists():
        h3 = json.loads(H3.read_text())
        out["h3"] = {k: h3[k] for k in ("all", "by_day", "hours")}
    out |= {k: json.loads(path.read_text()) for k, path in EXTRA.items() if path.exists()}
    if DISTANCE.exists():
        tested = json.loads(DISTANCE.read_text())["target_50m"]
        rows = pd.DataFrame([json.loads(p.read_text()) for p in sorted((DISTANCE.parent / "rows").glob("*.json"))])
        out["distance"] = {"books": tested["books"], "rho": tested["rho"], "auc": tested["auc"], "fifths": distance_test.fifths(rows),
                           "means": tested["year"]["means_something"], "more": tested["year"]["says_more"]}
    out["board"] = slim(out["board"]) | {"who": [[short(u), NAMES[p]] for u, p in out["board"]["who"]]}
    if "films" in out:
        out["films"] = [slim_film(f) for f in out["films"]]
    return out


RULES = ("Each dot is a borrower with at least $100K of debt; its area is the debt. Distance from the centre is how much further risky prices must fall together. Dots are spread around their sector only so they don't overlap. The totals count all {count} borrowers with at least $10K, who hold {share} of the debt. A typical day is measured on the past year of on-chain prices, including how they move together. Stablecoins are held at their recorded price. The three date buttons are real crashes from 2026: the worst 24 hours for ether ending on that day. Borrowers can repay or add collateral first, so this is exposure, not a forecast.")


def opening(data: dict) -> dict:
    """The words the page shows before its script starts, so nothing jumps when it does."""
    board, last = data["board"], data["last"]
    button = lambda t: f"<button>{t}</button>"
    share = "over 99%" if board["share"] >= 0.995 else f"{board['share']:.0%}"
    dates = [f"{int(c['day'][8:])} {time.strftime('%b', time.strptime(c['day'], '%Y-%m-%d'))}" for c in board["crashes"]]
    return {"GOALS": "".join(map(button, ("$25M", "$100M", "$250M", "$500M"))), "TRIES": "".join(map(button, ["Reset", *dates, "Our best"])),
            "RULES": RULES.format(count=f"{board['count']:,}", share=share), "WHEN": f"Recorded run, Ethereum block {last['block']:,}. A saved run, not a live feed."}


def build(path=OUT) -> dict:
    """The game's data comes first in the page, so it can be played while the rest is still loading."""
    data = collect()
    path.parent.mkdir(parents=True, exist_ok=True)
    page = TEMPLATE.read_text(encoding="utf8")
    for mark, keys in (("/*CORE*/", FIRST), ("/*MORE*/", data.keys() - FIRST)):
        part = json.dumps({k: data[k] for k in sorted(keys) if k in data}, separators=(",", ":"), allow_nan=False)
        page = page.replace(mark, part.replace("<", "\\u003c"))
    for mark, words in opening(data).items():
        page = page.replace(f"<!--{mark}-->", words)
    path.write_text(page, encoding="utf8", newline="\n")
    return data


if __name__ == "__main__":
    made = build()
    print(OUT, "from", made["log"]["records"], "records,", len(made["log"]["missing"]), "missing hours")
