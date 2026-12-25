"""Past Aave v3 books, owner actions and liquidations, for fitting and testing the race model."""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import aave_v3, bulk
from .book import Book
from .logs import backfill
from .rpc import ROOT, Rpc, topic

FOLDER = ROOT / "data" / "race"
FIRST, LAST, STEP = 24_300_000, 26_690_000, 8_700  # one book about every 29 hours, so the hour of day rotates
BLOCKS = list(range(FIRST, LAST, STEP))
MIN_DEBT_USD = 1_000
SUPPLY = topic("Supply(address,address,address,uint256,uint16)")
WITHDRAW = topic("Withdraw(address,address,address,uint256)")
REPAY = topic("Repay(address,address,address,uint256,bool)")


class Bulk(Rpc):
    def words(self, signature, records, block):
        return bulk.words(self, signature, records, block)


def debtors(rpc: Rpc) -> pd.Series:
    """First block in which each account borrowed."""
    logs = backfill(rpc, "aave_v3_borrow", aave_v3.POOL, [aave_v3.BORROW], aave_v3.FIRST_BLOCK, LAST + 9_999)
    return logs.groupby("0x" + logs.topic2.str[-40:]).block.min()


def book(rpc: Rpc, block: int, first: pd.Series) -> Book:
    path = FOLDER / "books" / f"{block}.npz"
    if path.exists():
        return Book.load(path)
    found, check = aave_v3.snapshot(rpc, block, sorted(first.index[first <= block]))
    if check["worst_gap_usd"] > 1:
        raise RuntimeError(f"{block}: debt does not add up, {check}")
    found = found.take(found.debt_usd.sum(1) >= MIN_DEBT_USD)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"part-{block}.npz")
    found.save(part)
    part.replace(path)
    return found


def actions(rpc: Rpc) -> pd.DataFrame:
    logs = backfill(rpc, "aave_v3_moves", aave_v3.POOL, [[SUPPLY, WITHDRAW, REPAY]], FIRST - 220_000, LAST + 10_000)
    return logs


if __name__ == "__main__":
    client = Bulk(workers=6, timeout=15, attempts=16)
    if sys.argv[1] == "events":
        print(len(actions(client)), len(aave_v3.liquidations(client, FIRST, LAST + 10_000)))
    else:
        first = debtors(client)

        def one(block):
            begin = time.time()
            print(block, len(book(client, block, first).users), round(time.time() - begin, 1), flush=True)

        with ThreadPoolExecutor(int(sys.argv[2])) as pool:
            list(pool.map(one, BLOCKS[::-1]))
