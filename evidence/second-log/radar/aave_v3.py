# Addresses: aave-dao/aave-address-book src/AaveV3Ethereum.sol
# Health factor: aave-dao/aave-v3-origin GenericLogic.calculateUserAccountData
from __future__ import annotations

import numpy as np
import pandas as pd
from eth_abi import decode

from .book import Book
from .logs import backfill
from .rpc import Rpc, call_data, topic

POOL = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"
ORACLE = "0x54586bE62E3c3580375aE3723C145253060Ca0C2"
FIRST_BLOCK = 16_290_000
BORROW = topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)")
LIQUIDATION = topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
RAY = 10**27


def word(value: bytes | None) -> int:
    if value is None or len(value) < 32:
        raise ValueError("view call reverted")
    return int.from_bytes(value[:32], "big")


def as_address(value: bytes) -> str:
    return "0x" + value[12:32].hex()


def borrowers(rpc: Rpc, end: int, start: int = FIRST_BLOCK) -> list[str]:
    logs = backfill(rpc, "aave_v3_borrow", POOL, [BORROW], start, end)
    return sorted({"0x" + t[-40:] for t in logs.topic2.unique()})


def liquidations(rpc: Rpc, start: int, end: int) -> pd.DataFrame:
    logs = backfill(rpc, "aave_v3_liquidation", POOL, [LIQUIDATION], start, end)
    body = [decode(["uint256", "uint256", "address", "bool"], bytes.fromhex(d[2:])) for d in logs.data]
    return pd.DataFrame({
        "block": logs.block, "tx": logs.tx, "index": logs["index"],
        "collateral": ["0x" + t[-40:] for t in logs.topic1], "debt": ["0x" + t[-40:] for t in logs.topic2],
        "user": ["0x" + t[-40:] for t in logs.topic3],
        "debt_raw": [str(b[0]) for b in body], "collateral_raw": [str(b[1]) for b in body],
    })


def reserves(rpc: Rpc, block: int) -> dict:
    (assets,) = decode(["address[]"], rpc.call(POOL, call_data("getReservesList()"), block))
    assets = list(assets)

    def each(signature, to=None):
        return rpc.multicall([(to or POOL, call_data(signature, a)) for a in assets], block)

    config = [word(x) for x in each("getConfiguration(address)")]
    (prices,) = decode(["uint256[]"], rpc.call(ORACLE, call_data("getAssetsPrices(address[])", assets), block))
    names = rpc.multicall([(a, call_data("symbol()")) for a in assets], block)
    symbols = []
    for raw in names:  # MKR returns bytes32 instead of string
        symbols.append(raw.rstrip(b"\0").decode() if len(raw) == 32 else decode(["string"], raw)[0])
    return {
        "assets": assets, "symbols": symbols, "config": config, "price": np.array(prices, float) / 1e8,
        "decimals": np.array([(c >> 48) & 0xFF for c in config]),
        "lt": np.array([(c >> 16) & 0xFFFF for c in config]) / 1e4,
        "bonus": np.array([(c >> 32) & 0xFFFF for c in config]) / 1e4,
        "atoken": [as_address(x) for x in each("getReserveAToken(address)")],
        "vtoken": [as_address(x) for x in each("getReserveVariableDebtToken(address)")],
        "income": [word(x) for x in each("getReserveNormalizedIncome(address)")],
        "debt_index": [word(x) for x in each("getReserveNormalizedVariableDebt(address)")],
    }


def snapshot(rpc: Rpc, block: int, users: list[str]) -> tuple[Book, dict]:
    r = reserves(rpc, block)
    m = len(r["assets"])
    flags = rpc.words("getUserConfiguration(address)", [(POOL, u) for u in users], block)
    borrow_mask = int("01" * 128, 2)
    live = [(u, f) for u, f in zip(users, flags) if f & borrow_mask]
    names = [u for u, _ in live]
    modes = rpc.words("getUserEMode(address)", [(POOL, u) for u in names], block)

    cells, calls = [], []
    for i, (user, flag) in enumerate(live):
        for j in range(m):
            for side, bit, token in ((0, 2 * j, "vtoken"), (1, 2 * j + 1, "atoken")):
                if flag >> bit & 1:
                    cells.append((i, j, side))
                    calls.append((r[token][j], user))
    scaled = rpc.words("scaledBalanceOf(address)", calls, block)

    coll, debt = np.zeros((len(live), m)), np.zeros((len(live), m))
    scaled_debt = [0] * m
    for (i, j, side), value in zip(cells, scaled):
        if side:
            coll[i, j] = value * r["income"][j] // RAY / 10 ** int(r["decimals"][j])
        else:
            debt[i, j] = value * r["debt_index"][j] // RAY / 10 ** int(r["decimals"][j])
            scaled_debt[j] += value

    # E-mode replaces the reserve threshold only for assets flagged in the category's collateral bitmap.
    lt = np.tile(r["lt"], (len(live), 1))
    modes = np.array(modes, int)
    used = sorted(set(modes.tolist()) - {0})
    configs, bitmaps = (rpc.multicall([(POOL, call_data(name, mode)) for mode in used], block) for name in (
        "getEModeCategoryCollateralConfig(uint8)", "getEModeCategoryCollateralBitmap(uint8)"))
    for mode, config, bitmap in zip(used, configs, bitmaps):
        _, threshold, _ = decode(["uint16"] * 3, config)
        for j in range(m):
            if word(bitmap) >> j & 1:
                lt[modes == mode, j] = threshold / 1e4
    lt[coll == 0] = 0

    totals = [word(x) for x in rpc.multicall([(v, call_data("scaledTotalSupply()")) for v in r["vtoken"]], block)]
    found = np.array([s * i / RAY for s, i in zip(scaled_debt, r["debt_index"])]) / 10.0 ** r["decimals"] * r["price"]
    total = np.array([s * i / RAY for s, i in zip(totals, r["debt_index"])]) / 10.0 ** r["decimals"] * r["price"]
    check = {"debt_found_usd": float(found.sum()), "debt_total_usd": float(total.sum()),
             "worst_gap_usd": float(np.abs(total - found).max()),
             "worst_asset": r["symbols"][int(np.abs(total - found).argmax())]}
    book = Book("aave_v3", block, rpc.timestamp(block), names, [a.lower() for a in r["assets"]], r["symbols"],
                r["price"], coll, debt, lt, {"bonus": r["bonus"].tolist(), "emode": modes.tolist()})
    return book, check


def account_data(rpc: Rpc, block: int, users: list[str]) -> pd.DataFrame:
    rows = rpc.multicall([(POOL, call_data("getUserAccountData(address)", u)) for u in users], block, 100)
    data = [decode(["uint256"] * 6, x) for x in rows]
    return pd.DataFrame({"coll": [d[0] / 1e8 for d in data], "debt": [d[1] / 1e8 for d in data],
                         "lt": [d[3] / 1e4 for d in data], "health": [d[5] / 1e18 for d in data]})
