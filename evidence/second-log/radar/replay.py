"""H3 replay, fixed in docs/PREREGISTRATION.md amendment A1. `prepare` reads the chain once, `score` is offline."""
from __future__ import annotations

import calendar
import gzip
import hashlib
import json
import os
import pickle
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from . import aave_v3, bulk, cascade, comet, depth, hourly, prices
from .book import Book
from .rpc import ROOT, Rpc
from .score import block_at

FOLDER = ROOT / "data" / "replay"
DAYS = {"2026-02-05": 24_386_615, "2026-02-06": 24_393_766, "2026-12-04": 26_552_765}
FACTORS = list(hourly.FACTORS)
# A1 fixed Binance spot prices for this test. They are downloaded from Binance under its own terms and never shipped here.
PAIRS = {"ETH": "ETHUSDT", "BTC": "BTCUSDT", "LINK": "LINKUSDT", "AAVE": "AAVEUSDT", "UNI": "UNIUSDT", "CRV": "CRVUSDT",
         "XAU": "PAXGUSDT"}
FLOOR_USD, COUNTED_USD = 1_000, 100_000


class Archive(Rpc):
    """Every answer about a fixed block is kept on disk, so a stopped download continues where it was."""

    def request(self, method: str, params: list, urls=None, attempts=None):
        if method not in ("eth_call", "eth_getBlockByNumber", "eth_getLogs") or "latest" in params:
            return super().request(method, params, urls, attempts)
        key = hashlib.sha256(json.dumps([method, params]).encode()).hexdigest()
        path = FOLDER / "rpc" / key[:2] / key
        if path.exists():
            return json.loads(gzip.decompress(path.read_bytes()))
        reply = super().request(method, params, urls, attempts)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{key}.{os.getpid()}.{threading.get_ident()}")
        part.write_bytes(gzip.compress(json.dumps(reply).encode(), 1))
        part.replace(path)
        return reply

    def words(self, signature: str, records: list, block) -> list[int]:
        return bulk.words(self, signature, records, block)


def midnight(day: str) -> int:
    return calendar.timegm(tuple(map(int, day.split("-"))) + (0, 0, 0))


def prepare(day: str) -> dict:
    block, start = DAYS[day], midnight(day)
    folder = FOLDER / day
    folder.mkdir(parents=True, exist_ok=True)
    rpc = Archive(workers=int(os.environ.get("RADAR_WORKERS", 6)), timeout=15, attempts=24)
    book, check = aave_v3.snapshot(rpc, block, aave_v3.borrowers(rpc, block))
    books, checks = [book], {"aave_v3": check}
    usd = dict(zip(book.assets, book.price))
    users = comet.borrowers(rpc, block)
    for market in comet.MARKETS:
        quote = usd[comet.QUOTE[market]] if market in comet.QUOTE else 1.0
        other, checks["comet_" + market] = comet.snapshot(rpc, block, market, users[market], quote)
        books.append(other)
    for book in books:
        book.save(folder / f"{book.protocol}.npz")
    follows = hourly.leaders(rpc, books, block, folder / "oracle.parquet")
    pools, live = depth.read(rpc, block, usd[depth.WETH])

    edges = rpc.map(lambda h: block_at(rpc, start + 3600 * h - 1, block, block + 9_500), range(25))
    paid = aave_v3.liquidations(rpc, edges[0] + 1, edges[-1])
    absorbed = comet.absorptions(rpc, edges[0] + 1, edges[-1])
    paid.to_parquet(folder / "aave.parquet")
    absorbed.to_parquet(folder / "comet.parquet")
    with (folder / "depth.pkl").open("wb") as out:
        pickle.dump({"depth": pools, "pools": live}, out)
    decimals = dict(zip(books[0].assets, aave_v3.reserves(rpc, block)["decimals"].tolist()))
    note = {"day": day, "block": block, "time": books[0].time, "checks": checks, "follows": follows, "edges": edges,
            "decimals": decimals, "pools": len(live)}
    (folder / "note.json").write_text(json.dumps(note, indent=1))
    return note


def load(day: str) -> dict:
    folder = FOLDER / day
    note = json.loads((folder / "note.json").read_text())
    names = ["aave_v3"] + ["comet_" + m for m in comet.MARKETS]
    with (folder / "depth.pkl").open("rb") as file:
        saved = pickle.load(file)
    return note | {"books": [Book.load(folder / f"{n}.npz") for n in names], "depth": saved["depth"],
                   "aave": pd.read_parquet(folder / "aave.parquet"),
                   "comet": pd.read_parquet(folder / "comet.parquet")}


def outside(day: str, book_time: int) -> tuple[np.ndarray, np.ndarray]:
    """Five-minute log falls since the book (steps x factors), and the hour of each step (0 is the unscored hour)."""
    start = midnight(day)
    table = prices.table(PAIRS, start - 2 * 3600, start + 86400)
    base = table[table.index <= book_time + 1].iloc[-1]
    steps = table[(table.index > start - 3600)]
    if steps.isna().any().any() or len(steps) != 25 * 12:
        raise RuntimeError(f"{day}: price path has gaps")
    return -np.log(steps / base).to_numpy(), (steps.index.to_numpy() - 1 - (start - 3600)) // 3600


def observed(d: dict, falls: np.ndarray) -> np.ndarray:
    edges = np.array(d["edges"])
    price = dict(zip(d["books"][0].assets, d["books"][0].price))
    quote = {comet.MARKETS[m].lower(): a for m, a in comet.QUOTE.items()}

    def ratio(block, leader):
        if leader == "USD":
            return 1.0
        h = int(np.searchsorted(edges, block, "left")) - 1
        within = (block - edges[h]) / (edges[h + 1] - edges[h])
        return float(np.exp(-falls[12 + 12 * h + min(int(within * 12), 11), FACTORS.index(leader)]))

    out = np.zeros(24)
    for row in d["aave"].itertuples():
        value = int(row.debt_raw) / 10 ** d["decimals"][row.debt] * price[row.debt]
        out[np.searchsorted(edges, row.block, "left") - 1] += value * ratio(row.block, d["follows"][row.debt])
    for row in d["comet"].itertuples():
        base = quote.get(row.market)
        value = row.debt_usd * (price[base] * ratio(row.block, d["follows"][base]) if base else 1)
        out[np.searchsorted(edges, row.block, "left") - 1] += value
    return out


def replay(day: str) -> dict:
    d = load(day)
    falls, hour = outside(day, d["time"])
    start = cascade.gather(d["books"], d["follows"], FACTORS)
    shocks = np.arange(0, 41) / 100
    return {"day": day, "positions": len(start.debt), "debt": float(start.debt.sum()),
            "observed": observed(d, falls), "static": cascade.run(start, falls, hour, None)[1:],
            "fixed": cascade.run(start, falls, hour, d["depth"])[1:], "worst": falls.max(0).tolist(),
            "shocks": shocks, "R": cascade.reproduction(start, d["depth"], shocks)[0]}


def verdict(rows: pd.DataFrame, draws: int = 10_000) -> dict:
    counted = rows[["observed", "static", "fixed"]].max(1) >= COUNTED_USD
    errors = {m: np.abs(np.log((rows[m] + FLOOR_USD) / (rows.observed + FLOOR_USD))) for m in ("static", "fixed")}

    def gap(pick):
        keep = pick[counted.to_numpy()[pick]]
        return np.median(errors["fixed"].to_numpy()[keep]) - np.median(errors["static"].to_numpy()[keep]) if len(keep) else 0

    every = np.arange(len(rows))
    blocks = every.reshape(-1, 6)
    random = np.random.default_rng(0)
    draws = [gap(blocks[random.integers(0, len(blocks), len(blocks))].ravel()) for _ in range(draws)]
    low, high = np.quantile(draws, [0.025, 0.975])
    medians = {m: float(e[counted].median()) for m, e in errors.items()}
    kept = medians["fixed"] < medians["static"]
    word = ("supported" if high < 0 else "not dropped, weak evidence") if kept else "dropped"
    return {"hours": int(counted.sum()), "median_error": medians, "gap": float(gap(every)),
            "interval": [float(low), float(high)], "verdict": word}


def score() -> dict:
    with ThreadPoolExecutor(3) as pool:
        days = list(pool.map(replay, DAYS))
    rows = pd.concat([pd.DataFrame({k: d[k] for k in ("observed", "static", "fixed")}).assign(day=d["day"], hour=range(24))
                      for d in days], ignore_index=True)
    result = {"preregistration": hourly.digest(hourly.PREREGISTRATION), "code": hourly.code_digest(),
              "all": verdict(rows), "by_day": {k: verdict(g.reset_index(drop=True)) for k, g in rows.groupby("day")},
              "hours": rows.round(0).to_dict("records"),
              "books": [{"day": d["day"], "positions": d["positions"], "debt": round(d["debt"]),
                         "worst_fall": dict(zip(FACTORS, np.round(d["worst"], 4).tolist())),
                         "R": dict(zip(d["shocks"].round(2).tolist(), d["R"].round(4).tolist()))} for d in days]}
    (FOLDER / "h3.json").write_text(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        done = prepare(sys.argv[2])
        print(json.dumps({k: done[k] for k in ("day", "block", "checks", "pools")}))
    else:
        out = score()
        print(json.dumps({k: out[k] for k in ("all", "by_day")}, indent=1))
