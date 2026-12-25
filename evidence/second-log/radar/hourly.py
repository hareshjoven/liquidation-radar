from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import aave_v3, comet, forecast, oracle, pools, prob
from .book import Book
from .rpc import ROOT, Rpc, call_data

FORWARD = ROOT / "data" / os.environ.get("RADAR_FORWARD", "forward_pools")
LIVE = ROOT / "data" / "live_pools.json"
ORACLES = ROOT / "data" / "oracle" / "history_pools.parquet"
PREREGISTRATION = ROOT / "docs" / "PREREGISTRATION.md"
AMENDMENT = ROOT / "docs" / "PREREGISTRATION_A2.md"
MINUTE = 20
HORIZONS = {"1h": 12, "24h": 288}
MIN_DEBT_USD = 100
WETH, WBTC = comet.QUOTE["weth"], comet.QUOTE["wbtc"]

# factor: (Aave asset, oracle deviation). Deviations: Chainlink reference-data-directory, 25 Dec 2026.
FACTORS = {
    "ETH": (WETH, 0.005),
    "BTC": (WBTC, 0.005),
    "LINK": ("0x514910771af9ca656af840dff83e8264ecf986ca", 0.01),
    "AAVE": ("0x7fc66500c84a76ad7e9c93437bfc5ac33e2ddae9", 0.01),
    "UNI": ("0x1f9840a85d5af5bf1d1762f925bdaddc4201f984", 0.01),
    "CRV": ("0xd533a949740bb3306d119cc777fa900ba034cd52", 0.01),
    "XAU": ("0x68749665ff8d2d112fa859aa293f07a622782f38", 0.003),
}
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"


def digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_digest() -> str:
    joined = "".join(digest(p) for p in sorted(Path(__file__).parent.glob("*.py")))
    return hashlib.sha256(joined.encode()).hexdigest()


def candidates(rpc: Rpc, block: int) -> dict[str, list[str]]:
    # Debt only starts with a logged event, so last run's borrowers plus newer events cover everyone.
    last = json.loads(LIVE.read_text()) if LIVE.exists() else None
    if last and block - last["full"] < 7200:
        start, known = last["block"] + 1, last["users"]
    else:
        start, known = None, {}
    ranges = {} if start is None else {"start": start}
    found = {"aave_v3": aave_v3.borrowers(rpc, block, **ranges)}
    found |= {"comet_" + m: users for m, users in comet.borrowers(rpc, block, **ranges).items()}
    return {k: sorted({*users, *known.get(k, [])}) for k, users in found.items()}


def census(rpc: Rpc, block: int) -> tuple[list[Book], dict]:
    users = candidates(rpc, block)
    book, check = aave_v3.snapshot(rpc, block, users["aave_v3"])
    books, checks = [book], {"aave_v3": check}
    usd = dict(zip(book.assets, book.price))

    def one(market):
        quote = usd[comet.QUOTE[market]] if market in comet.QUOTE else 1.0
        return comet.snapshot(rpc, block, market, users["comet_" + market], quote)

    with ThreadPoolExecutor(3) as pool:
        for book, check in pool.map(one, comet.MARKETS):
            books.append(book)
            checks[book.protocol] = check
    full = block if not LIVE.exists() else json.loads(LIVE.read_text())["full"]
    if block - full >= 7200:
        full = block
    LIVE.write_text(json.dumps({"block": block, "full": full, "users": {b.protocol: b.users for b in books}}))
    return books, checks


def feeds(books: list[Book]) -> dict[str, tuple[str, bytes]]:
    out = {a: (aave_v3.ORACLE, call_data("getAssetPrice(address)", a)) for a in books[0].assets}
    for book in books[1:]:
        market = comet.MARKETS[book.protocol.removeprefix("comet_")]
        for asset, feed in zip(book.assets, book.params["feeds"]):
            out[f"{book.protocol}:{asset}"] = (market, call_data("getPrice(address)", feed))
    return out


def leaders(rpc: Rpc, books: list[Book], block: int, path=None) -> dict[str, str]:
    past = oracle.history(rpc, feeds(books), block - 30 * 7200, block, path).drop(columns="time")
    for market, quote in comet.QUOTE.items():
        for column in past.columns[past.columns.str.startswith(f"comet_{market}:")]:
            past[column] *= past[quote]
    return oracle.follow(past, {name: asset for name, (asset, _) in FACTORS.items()})


def predict(books: list[Book], follows: dict[str, str], closes: pd.DataFrame, seed: int) -> pd.DataFrame:
    names = list(FACTORS)
    price = dict(zip(books[0].assets, books[0].price))
    now = closes.iloc[-1].to_numpy() * price[USDC]
    start = now / np.array([price[FACTORS[n][0]] for n in names])
    shown = forecast.as_oracle(forecast.paths(closes, seed=seed), start, np.array([FACTORS[n][1] for n in names]))
    history = closes.to_numpy()
    sigma = np.diff(np.log(history), axis=0).std(0)
    parts = []
    for book in books:
        debt = book.debt_usd.sum(1)
        book = book.take(debt >= MIN_DEBT_USD)
        prefix = "" if book.protocol == "aave_v3" else book.protocol + ":"
        weights = prob.by_factor(book.margin, [prefix + a for a in book.assets], follows, names)
        main = np.abs(weights[:, :-1]).argmax(1)
        level = prob.common_move(weights)
        row = {"protocol": book.protocol, "user": book.users, "debt": book.debt_usd.sum(1), "coll": book.coll_usd.sum(1),
               "health": book.health(), "main": np.array(names)[main], "level": level}
        for label, steps in HORIZONS.items():
            row["radar_" + label] = prob.crossing(weights, shown, steps)
            row["gbm_" + label] = prob.gbm(level, sigma[main], steps)
            table = np.stack([prob.climatology(level, history[:, k], steps) for k in range(len(names))], 1)
            row["clim_" + label] = table[np.arange(len(main)), main]
        parts.append(pd.DataFrame(row))
    return pd.concat(parts, ignore_index=True)


def run() -> dict:
    begin = time.time()
    rpc = Rpc(workers=8)
    block = rpc.block_number() - 3
    books, checks = census(rpc, block)
    stamp = books[0].time
    follows = leaders(rpc, books, block, ORACLES)
    closes = pools.closes(rpc, stamp - 380 * 86400, block, stamp)[list(FACTORS)].iloc[-365 * 288 :]
    if stamp - closes.index[-1] > 900:
        raise RuntimeError("price history is stale")
    table = predict(books, follows, closes, seed=block)

    FORWARD.mkdir(parents=True, exist_ok=True)
    name = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(stamp))
    files = {"predictions": FORWARD / f"{name}.parquet"}
    table.to_parquet(files["predictions"])
    for book in books:
        files[book.protocol] = FORWARD / f"{name}.{book.protocol}.npz"
        book.save(files[book.protocol])
    ledger = FORWARD / "ledger.jsonl"
    previous = ledger.read_text().splitlines()[-1] if ledger.exists() else ""
    record = {
        "time": stamp, "block": block, "written": int(time.time()), "seconds": round(time.time() - begin, 1),
        "positions": len(table), "debt_usd": round(float(table.debt.sum())),
        "expected_24h": round(float(table.radar_24h.sum()), 3), "checks": checks,
        "preregistration": digest(PREREGISTRATION), "amendment": digest(AMENDMENT), "code": code_digest(),
        "files": {k: [p.name, digest(p)] for k, p in files.items()},
        "previous": hashlib.sha256(previous.encode()).hexdigest(),
    }
    with ledger.open("a", newline="\n") as out:
        out.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def attempt() -> bool:
    try:
        print(json.dumps(run()), flush=True)
        return True
    except Exception:
        FORWARD.mkdir(parents=True, exist_ok=True)
        with (FORWARD / "errors.log").open("a") as out:
            out.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + traceback.format_exc() + "\n")
        return False


if __name__ == "__main__":
    if "--loop" not in sys.argv:
        sys.exit(not attempt())
    while True:
        if not attempt():
            time.sleep(120)
            attempt()
        time.sleep(3600 - (time.time() - 60 * MINUTE) % 3600)
