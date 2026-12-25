# Addresses: compound-finance/comet deployments/mainnet/*/roots.json
# Rules: compound-finance/comet CometWithExtendedAssetList.isLiquidatable and absorbInternal
from __future__ import annotations

import numpy as np
import pandas as pd
from eth_abi import decode

from .aave_v3 import as_address, word
from .book import Book
from .logs import backfill
from .rpc import Rpc, call_data, topic

MARKETS = {
    "usdc": "0xc3d688B66703497DAA19211EEdff47f25384cdc3",
    "usds": "0x5D409e56D886231aDAf00c8775665AD0f9897b56",
    "usdt": "0x3Afdc9BCA9213A35503b077a6072F3D0d5AB0840",
    "wbtc": "0xe85Dc543813B8c2CFEaAc371517b925a166a9293",
    "weth": "0xA17581A9E3356d9A858b789D68B4d866e593aE94",
    "wsteth": "0x3D0bb1ccaB520A66e607822fC55BC921738fAFE3",
}
FIRST_BLOCK = 15_330_000
WITHDRAW = topic("Withdraw(address,address,uint256)")
ABSORB_DEBT = topic("AbsorbDebt(address,address,uint256,uint256)")
ASSET_INFO = ["uint8", "address", "address", "uint64", "uint64", "uint64", "uint64", "uint128"]


def borrowers(rpc: Rpc, end: int, start: int = FIRST_BLOCK) -> dict[str, list[str]]:
    # Debt opened by a plain base transfer never names the sender; the total-debt check in snapshot() measures that gap.
    logs = backfill(rpc, "comet_debtors", list(MARKETS.values()), [[WITHDRAW, ABSORB_DEBT]], start, end)
    moved = logs.topic1.where(logs.topic0 == WITHDRAW, logs.topic2)
    return {market: sorted({"0x" + t[-40:] for t in moved[logs.address == address.lower()].unique()})
            for market, address in MARKETS.items()}


def absorptions(rpc: Rpc, start: int, end: int) -> pd.DataFrame:
    logs = backfill(rpc, "comet_absorb", list(MARKETS.values()), [ABSORB_DEBT], start, end)
    body = [decode(["uint256", "uint256"], bytes.fromhex(d[2:])) for d in logs.data]
    return pd.DataFrame({"block": logs.block, "tx": logs.tx, "index": logs["index"], "market": logs.address,
                         "user": ["0x" + t[-40:] for t in logs.topic2], "debt_usd": [b[1] / 1e8 for b in body]})


# These markets quote prices in their base asset, not in dollars.
QUOTE = {"weth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "wsteth": "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0",
         "wbtc": "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"}


def snapshot(rpc: Rpc, block: int, market: str, users: list[str], quote_usd: float = 1.0) -> tuple[Book, dict]:
    comet = MARKETS[market]
    names = ["baseToken()", "baseTokenPriceFeed()", "baseScale()", "numAssets()", "totalBorrow()",
             "storeFrontPriceFactor()", "targetReserves()"]
    one = dict(zip(names, rpc.multicall([(comet, call_data(n)) for n in names], block)))
    base, feed, scale = as_address(one["baseToken()"]), as_address(one["baseTokenPriceFeed()"]), word(one["baseScale()"])
    infos = [decode(ASSET_INFO, x) for x in rpc.multicall(
        [(comet, call_data("getAssetInfo(uint8)", i)) for i in range(word(one["numAssets()"]))], block)]
    assets = [base] + [i[1] for i in infos]
    feeds = [feed] + [i[2] for i in infos]
    prices = [word(x) / 1e8 * quote_usd for x in rpc.multicall(
        [(comet, call_data("getPrice(address)", f)) for f in feeds], block)]
    symbols = [x.rstrip(b"\0").decode() if len(x) == 32 else decode(["string"], x)[0]
               for x in rpc.multicall([(a, call_data("symbol()")) for a in assets], block)]

    owed = [word(x) for x in rpc.multicall([(comet, call_data("borrowBalanceOf(address)", u)) for u in users], block, 500)]
    live = [(u, d) for u, d in zip(users, owed) if d]
    names = [u for u, _ in live]
    held = rpc.multicall([(comet, call_data("userCollateral(address,address)", u, i[1]))
                          for u in names for i in infos], block, 500)
    coll = np.zeros((len(live), len(assets)))
    debt = np.zeros_like(coll)
    debt[:, 0] = [d / scale for _, d in live]
    raw = np.array([float(word(x)) for x in held]).reshape(len(live), len(infos))
    coll[:, 1:] = raw / np.array([float(i[3]) for i in infos])
    lt = np.where(coll > 0, np.array([0] + [i[5] / 1e18 for i in infos]), 0)

    total = word(one["totalBorrow()"]) / scale * prices[0]
    found = float(debt.sum() * prices[0])
    check = {"debt_found_usd": found, "debt_total_usd": total, "worst_gap_usd": abs(total - found),
             "worst_asset": symbols[0]}
    book = Book("comet_" + market, block, rpc.timestamp(block), names, [a.lower() for a in assets], symbols,
                np.array(prices), coll, debt, lt,
                {"liquidation_factor": [1.0] + [i[6] / 1e18 for i in infos],
                 "storefront": word(one["storeFrontPriceFactor()"]) / 1e18,
                 "target_reserves": word(one["targetReserves()"]) / scale, "feeds": feeds})
    return book, check
