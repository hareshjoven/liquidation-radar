"""Past Aave v3 books, owner actions and liquidations, for fitting and testing the race model."""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import aave_v3, bulk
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


def loans(rpc: Rpc) -> pd.DataFrame:
    logs = backfill(rpc, "aave_v3_borrow", aave_v3.POOL, [aave_v3.BORROW], aave_v3.FIRST_BLOCK, LAST + 9_999)
    return pd.DataFrame({"user": "0x" + logs.topic2.str[-40:], "block": logs.block})


def books(rpc: Rpc, blocks: list[int], loans: pd.DataFrame) -> None:
    """Consecutive books. Debt only starts with a Borrow, so after a full scan each book needs the last debtors and new loans."""
    known, since = set(), 0
    for block in blocks:
        path = FOLDER / "books" / f"{block}.npz"
        if path.exists():
            continue
        begin = time.time()
        new = loans.user[(loans.block > since) & (loans.block <= block)]
        found, check = aave_v3.snapshot(rpc, block, sorted(known | set(new)))
        if check["worst_gap_usd"] > 1:
            raise RuntimeError(f"{block}: debt does not add up, {check}")
        known, since = set(found.users), block
        found = found.take(found.debt_usd.sum(1) >= MIN_DEBT_USD)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"part-{block}.npz")
        found.save(part)
        part.replace(path)
        print(block, len(found.users), round(time.time() - begin, 1), flush=True)


def actions(rpc: Rpc) -> pd.DataFrame:
    logs = backfill(rpc, "aave_v3_moves", aave_v3.POOL, [[SUPPLY, WITHDRAW, REPAY]], FIRST - 220_000, LAST + 10_000)
    return logs


if __name__ == "__main__":
    client = Bulk(workers=int(sys.argv[2]), timeout=25, attempts=16)
    if sys.argv[1] == "events":
        print(len(actions(client)), len(aave_v3.liquidations(client, FIRST, LAST + 10_000)))
    else:
        chains = int(sys.argv[3])
        size = -(-len(BLOCKS) // chains)
        table = loans(client)
        with ThreadPoolExecutor(chains) as pool:
            list(pool.map(lambda i: books(client, BLOCKS[i : i + size], table), range(0, len(BLOCKS), size)))
