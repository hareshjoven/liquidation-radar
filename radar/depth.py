# Uniswap v3 factory and v4 StateView: docs.uniswap.org/contracts, checked on chain at block 24,386,615.
# Liquidity maths: Uniswap v3 whitepaper section 6.2; v4 pool id = keccak256(abi.encode(PoolKey)).
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from eth_abi import decode, encode
from eth_utils import keccak

from .aave_v3 import as_address, word
from .rpc import Rpc, call_data

FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"
STATE_VIEW = "0x7ffe42c4a5deea5b0fec41c94c136cf115597227"
NATIVE = "0x" + "0" * 40
TIERS = ((100, 1), (500, 10), (3000, 60), (10000, 200))
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
STABLES = {
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": 6,  # USDC
    "0xdac17f958d2ee523a2206206994597c13d831ec7": 6,  # USDT
    "0x6b175474e89094c44da98b954eedeac495271d0f": 18,  # DAI
    "0xdc035d45d973e3ec169d2276ddab16f1e407384f": 18,  # USDS
}
SOLD = {
    "ETH": [WETH, NATIVE],
    "BTC": ["0x2260fac5e5542a773aa44fbcfedf7c193bc2c599", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf",
            "0x18084fba666a33d37592fa2633fd49a74dd93a88"],
    "LINK": ["0x514910771af9ca656af840dff83e8264ecf986ca"],
    "AAVE": ["0x7fc66500c84a76ad7e9c93437bfc5ac33e2ddae9"],
    "UNI": ["0x1f9840a85d5af5bf1d1762f925bdaddc4201f984"],
    "CRV": ["0xd533a949740bb3306d119cc777fa900ba034cd52"],
    "XAU": ["0x68749665ff8d2d112fa859aa293f07a622782f38", "0x45804880de22913dafe09f4980848ece6ecbaf78"],
}
REACH, POINTS = 0.7, 1401
GRID = np.linspace(0, REACH, POINTS)


def paid_out(liquidity: float, sqrt_price: float, tick: int, nets: dict[int, int], zero_sold: bool) -> np.ndarray:
    """Raw quote tokens paid out by one pool when the sold token has fallen by each log amount in GRID."""
    base = np.log(1.0001)
    here = 2 * np.log(sqrt_price)
    root = sqrt_price if zero_sold else 1 / sqrt_price
    edges, active = [0.0], [liquidity]
    ticks = sorted((t for t in nets if (t <= tick) == zero_sold), reverse=zero_sold)
    for t in ticks:
        fall = (here - t * base) if zero_sold else (t * base - here)
        edges.append(max(fall, 0.0))
        active.append(active[-1] + (-nets[t] if zero_sold else nets[t]))
    low, high = np.array(edges), np.array(edges[1:] + [np.inf])
    until = np.clip(GRID[:, None], low, high)
    return (np.exp(-low / 2) - np.exp(-until / 2)) @ np.array(active, float) * root


@dataclass
class Depth:
    names: list[str]
    dollars: np.ndarray  # factor x GRID: dollars paid out once the price has fallen that far

    def sold(self, fall: np.ndarray) -> np.ndarray:
        return np.array([np.interp(x, GRID, q) for x, q in zip(fall, self.dollars)])

    def impact(self, outside: np.ndarray, volume: np.ndarray) -> np.ndarray:
        start = np.clip(outside, 0, REACH)
        target = self.sold(start) + volume
        end = np.array([np.interp(v, q, GRID) if v > q[0] else 0 for v, q in zip(target, self.dollars)])
        return np.where(volume > 0, np.maximum(end - start, 0), 0)


def pools(rpc: Rpc, block: int) -> list[dict]:
    found = []
    for name, tokens in SOLD.items():
        quotes = [*STABLES] + ([] if name == "ETH" else [WETH, NATIVE])
        for token in tokens:
            for quote in quotes:
                low, high = sorted((token, quote), key=lambda a: int(a, 16))
                for fee, spacing in TIERS:
                    one = {"factor": name, "token": token, "quote": quote, "fee": fee, "spacing": spacing,
                           "zero_sold": low == token}
                    key = keccak(encode(["address", "address", "uint24", "int24", "address"],
                                        [low, high, fee, spacing, NATIVE]))
                    if WETH not in (token, quote):
                        found.append(one | {"id": key})
                    if NATIVE not in (token, quote):
                        found.append(one | {"id": None})
    old = [p for p in found if p["id"] is None]
    replies = rpc.multicall([(FACTORY, call_data("getPool(address,address,uint24)", p["token"], p["quote"], p["fee"]))
                             for p in old], block)
    for pool, reply in zip(old, replies):
        pool["address"] = as_address(reply)
    found = [p for p in found if p["id"] or p["address"] != NATIVE]
    state = rpc.multicall([view(p, what) for p in found for what in ("slot0", "liquidity")], block)
    live = []
    for pool, slot, liquidity in zip(found, state[::2], state[1::2]):
        root, tick = decode(["uint160", "int24"], slot[:64])
        if root:
            live.append(pool | {"sqrt": root / 2**96, "tick": tick, "liquidity": word(liquidity)})
    return live


def view(pool: dict, what: str, at: int | None = None) -> tuple[str, bytes]:
    if pool["id"] is None:
        call = {"slot0": "slot0()", "liquidity": "liquidity()", "map": "tickBitmap(int16)", "tick": "ticks(int24)"}[what]
        return pool["address"], call_data(call, *([] if at is None else [at]))
    call = {"slot0": "getSlot0(bytes32)", "liquidity": "getLiquidity(bytes32)",
            "map": "getTickBitmap(bytes32,int16)", "tick": "getTickLiquidity(bytes32,int24)"}[what]
    return STATE_VIEW, call_data(call, pool["id"], *([] if at is None else [at]))


def read(rpc: Rpc, block: int, eth_usd: float) -> tuple[Depth, list[dict]]:
    live = pools(rpc, block)
    reach = int(REACH / np.log(1.0001)) + 1
    words = []
    for k, pool in enumerate(live):
        ends = sorted((pool["tick"], pool["tick"] + (-reach if pool["zero_sold"] else reach)))
        first, last = (t // pool["spacing"] >> 8 for t in ends)
        words += [(k, w) for w in range(first, last + 1)]
    maps = rpc.multicall([view(live[k], "map", w) for k, w in words], block)
    ticks = [(k, ((w << 8) + bit) * live[k]["spacing"])
             for (k, w), reply in zip(words, maps) for bit in range(256) if word(reply) >> bit & 1]
    replies = rpc.multicall([view(live[k], "tick", t) for k, t in ticks], block)
    nets: list[dict[int, int]] = [{} for _ in live]
    for (k, t), reply in zip(ticks, replies):
        nets[k][t] = decode(["uint128", "int128"], reply[:64])[1]

    names = list(SOLD)
    dollars = np.zeros((len(names), POINTS))
    for pool, net in zip(live, nets):
        stable = pool["quote"] in STABLES
        unit = 10.0 ** -STABLES[pool["quote"]] if stable else 1e-18 * eth_usd
        curve = paid_out(pool["liquidity"], pool["sqrt"], pool["tick"], net, pool["zero_sold"]) * unit
        pool["nets"], pool["to_10pct"] = net, float(np.interp(0.1, GRID, curve))
        dollars[names.index(pool["factor"])] += curve
    return Depth(names, np.maximum.accumulate(dollars, 1)), live
