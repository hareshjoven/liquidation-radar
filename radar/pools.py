"""Five-minute prices read from Ethereum pools, so the radar needs no exchange data.

Uniswap v3 slot0: price = (sqrtPriceX96 / 2^96)^2, whitepaper section 6.1. Curve tricrypto last_prices(k): coin k+1 in coin 0.
"""
from __future__ import annotations

import itertools
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests
from eth_abi import decode, encode

from .rpc import MULTICALL3, ROOT, Rpc, RpcError, call_data, endpoints, selector

STEP, SLOT = 300, 12
LATE = 60  # seconds a sample may miss its grid time by
PATH = ROOT / "data" / "pools" / "samples.parquet"

SLOT0, LAST = call_data("slot0()"), "last_prices(uint256)"
TRICRV = "0x4eBdF703948ddCEA3B11f675B4D1Fba9d2414A14"  # crvUSD, WETH, CRV
READS = {
    "ETH": ("0x88e6A0c2dDD26FEEb64F039a2c41296FcB3f5640", SLOT0),  # USDC/WETH 0.05%
    "BTC": ("0x4585FE77225b41b697C938B018E2Ac67Ac5a20c0", SLOT0),  # WBTC/WETH 0.05%
    "LINK": ("0xa6Cc3C2531FdaA6Ae1A3CA84c2855806728693e8", SLOT0),  # LINK/WETH 0.3%
    "AAVE": ("0x5aB53EE1d50eeF2C1DD3d5402789cd27bB52c1bB", SLOT0),  # AAVE/WETH 0.3%
    "UNI": ("0x1d42064Fc4Beb5F8aAF85F4617AE8b3b5B8Bd801", SLOT0),  # UNI/WETH 0.3%
    "XAU": ("0x5aE13BAAEF0620FdaE1D355495Dc51a17adb4082", SLOT0),  # PAXG/USDC 0.05%
    "crv": (TRICRV, call_data(LAST, 1)),
    "weth": (TRICRV, call_data(LAST, 0)),
}
CALLS = [(MULTICALL3, True, call_data("getCurrentBlockTimestamp()"))] + [(to, True, data) for to, data in READS.values()]
DATA = "0x" + (selector("aggregate3((address,bool,bytes)[])") + encode(["(address,bool,bytes)[]"], [CALLS])).hex()


class Batches:
    """Many calls in one HTTP request. Unanswered ones go to the next endpoint."""

    def __init__(self, urls=None, workers: int = 4, size: int = 100, timeout: float = 8):
        self.urls = urls or endpoints("RADAR_BATCH_URLS")
        self.workers, self.size, self.timeout = workers, size, timeout
        self.session, self.turn = requests.Session(), itertools.count()

    def one(self, method: str, params: list[list]) -> list:
        out, first = [None] * len(params), next(self.turn)
        for attempt in range(12):
            todo = [i for i, x in enumerate(out) if x is None]
            if not todo:
                return out
            if attempt:
                time.sleep(min(5, 0.4 * attempt))
            body = [{"jsonrpc": "2.0", "id": i, "method": method, "params": params[i]} for i in todo]
            try:
                reply = self.session.post(self.urls[(first + attempt) % len(self.urls)], json=body, timeout=self.timeout).json()
            except (requests.RequestException, ValueError):
                continue
            for item in reply if isinstance(reply, list) else []:
                if item.get("result") is not None:
                    out[item["id"]] = item["result"]
        raise RpcError(f"{method}: {sum(x is None for x in out)} of {len(out)} batch calls unanswered")

    def run(self, method: str, params: list[list]):
        chunks = [params[i : i + self.size] for i in range(0, len(params), self.size)]
        with ThreadPoolExecutor(self.workers) as pool:
            yield from pool.map(lambda chunk: self.one(method, chunk), chunks)


def priced(reply: str) -> list[float]:
    (rows,) = decode(["(bool,bytes)[]"], bytes.fromhex(reply[2:]))
    raw = [int.from_bytes(value[:32], "big") if ok and len(value) >= 32 else 0 for ok, value in rows]
    if not all(raw):
        return [raw[0]] + [np.nan] * 7
    ratio = [(x / 2**96) ** 2 for x in raw[1:7]]
    eth = 1e12 / ratio[0]
    return [raw[0], eth, ratio[1] * 1e-10 * eth, *(r * eth for r in ratio[2:5]), raw[7] / raw[8] * eth, ratio[5] * 1e12]


NAMES = ["ETH", "BTC", "LINK", "AAVE", "UNI", "CRV", "XAU"]


def blocks_at(net: Batches, times: np.ndarray, head: int, stamp: int) -> np.ndarray:
    """Blocks close to each time: exact anchors every 1,000 blocks, straight lines between them."""
    count = (stamp - times.min()) // SLOT // 1000 + 2
    anchors = head - 1000 * np.arange(count)
    seen = [x for part in net.run("eth_getBlockByNumber", [[hex(int(b)), False] for b in anchors]) for x in part]
    stamps = np.array([int(x["timestamp"], 16) for x in seen])
    return np.interp(times, stamps[::-1], anchors[::-1]).astype(int)


def update(rpc: Rpc, start: int, head: int, stamp: int, path=PATH, net: Batches | None = None) -> pd.DataFrame:
    grid = np.arange(start - start % STEP + STEP, stamp + 1, STEP)
    old = pd.read_parquet(path) if path.exists() else pd.DataFrame()
    todo = np.setdiff1d(grid, old.index)[::-1]
    if len(todo):
        net = net or Batches()
        path.parent.mkdir(parents=True, exist_ok=True)
        blocks, parts = blocks_at(net, todo, head, stamp), [old] if len(old) else []

        def save():
            frame = pd.concat(parts).sort_index()
            part = path.with_suffix(".tmp")
            frame.to_parquet(part)
            part.replace(path)
            return frame

        replies = net.run("eth_call", [[{"to": MULTICALL3, "data": DATA}, hex(int(b))] for b in blocks])
        done = 0
        for k, part in enumerate(replies):
            rows = [priced(x) for x in part]
            at = todo[done : done + len(rows)]
            parts.append(pd.DataFrame(rows, index=at, columns=["seen", *NAMES]).assign(block=blocks[done : done + len(rows)]))
            done += len(rows)
            if k % 50 == 49:
                old = save()
                parts = [old]
                print(f"{done}/{len(todo)}", flush=True)
        old = save()
    late = old.index[(old.seen - old.index).abs() > LATE]
    if len(late):  # missed slots bent the straight line; the block's own time says how far to move
        net = net or Batches()
        blocks = np.minimum(old.block[late] + ((late - old.seen[late]) / SLOT).round().astype(int), head)
        replies = net.run("eth_call", [[{"to": MULTICALL3, "data": DATA}, hex(int(b))] for b in blocks])
        rows = [priced(x) for part in replies for x in part]
        old = old.copy()
        old.loc[late, ["seen", *NAMES]] = rows
        old.loc[late, "block"] = blocks
        part = path.with_suffix(".tmp")
        old.to_parquet(part)
        part.replace(path)
    return old.loc[grid[0] : grid[-1]]


def closes(rpc: Rpc, start: int, head: int, stamp: int, path=PATH) -> pd.DataFrame:
    samples = update(rpc, start, head, stamp, path)
    on_time = (samples.seen - samples.index).abs() <= LATE
    grid = np.arange(samples.index[0], samples.index[-1] + 1, STEP)
    return samples.loc[on_time, NAMES].reindex(grid).ffill(limit=12)


if __name__ == "__main__":
    client = Rpc()
    block = client.block_number() - 3
    now = client.timestamp(block)
    begin = time.time()
    table = closes(client, now - int(sys.argv[1]) * 86400, block, now)
    print(len(table), "rows,", int(table.isna().any(axis=1).sum()), "with gaps,", round(time.time() - begin), "s")
