"""Loans against Bittensor subnets, and what they do to the payout when a subnet is removed.

Since December 2026 anyone can borrow against a subnet's pool (opentensor/subtensor: pallets/lending, docs/lending). A short sells borrowed
alpha and keeps the TAO locked. A long locks alpha and takes TAO out of the pool. When the subnet is removed the chain settles all of them
at once, just before it pays the holders.
"""
from __future__ import annotations

from dataclasses import replace

from radar.substrate import Chain, twox

PALLET, TAO = "Lending", 1e9
SHORTS, LONGS = ("Positions",), ("LongPositions", "BuyLongPositions")
PRICE, DEPTH = "ShortSettlePrice", "ShortSettleAlpha"  # slow averages of the pool, which price a short at a removal
LIFT = 153  # where a short's record keeps the TAO it took out of the pool, just before its last optional number


def prefix(item: str) -> str:
    return "0x" + (twox(PALLET.encode(), 128) + twox(item.encode(), 128)).hex()


KEYS = {"short": [prefix(x) for x in SHORTS], "long": [prefix(x) for x in LONGS], "price": prefix(PRICE), "depth": prefix(DEPTH), "lift": LIFT}


def decode(changes: list) -> dict:
    """{subnet: {short: [[alpha owed, TAO from its sale, collateral, TAO taken out]], long: [[TAO taken out, alpha taken out, alpha locked]], price, depth}}"""
    out = {}
    for key, value in changes:
        if not value:
            continue
        head, n, raw = key[:66], int.from_bytes(bytes.fromhex(key[66:70]), "little"), bytes.fromhex(value[2:])
        whole = lambda at, size=8: int.from_bytes(raw[at:at + size], "little")
        row = out.setdefault(n, {"short": [], "long": [], "price": None, "depth": None})
        if head in KEYS["short"]:
            if len(raw) not in (LIFT + 9, LIFT + 17):
                raise ValueError("the chain has changed how it stores a short")
            row["short"].append([whole(0) / TAO, whole(8) / TAO, whole(16) / TAO, whole(LIFT) / TAO])
        elif head in KEYS["long"]:
            row["long"].append([whole(0) / TAO, whole(8) / TAO, whole(16) / TAO])
        elif head == KEYS["price"]:
            row["price"] = whole(0, 16) / 2**64
        elif head == KEYS["depth"]:
            row["depth"] = whole(0) / TAO
    for row in out.values():
        row["short"].sort(), row["long"].sort()
    return {n: row for n, row in sorted(out.items()) if row["short"] or row["long"]}


def raw(chain: Chain) -> list:
    if (PALLET, SHORTS[0]) not in chain.meta.storage:
        return []
    keys = [k for head in KEYS["short"] + KEYS["long"] for k in chain.keys(head)]
    ids = sorted({k[66:70] for k in keys if k[:66] in KEYS["short"]})
    return chain.ask("state_queryStorageAt", keys + [KEYS[x] + n for x in ("price", "depth") for n in ids], chain.hash)[0]["changes"] if keys else []


def limits(chain: Chain) -> dict:
    """What the chain allows shorts today. An older chain without loans allows none."""
    if (PALLET, "ShortParamsStore") not in chain.meta.storage:
        return {}
    rule, on = chain.value(PALLET, "ShortParamsStore"), chain.value(PALLET, "IsShortingEnabled")
    return {"short_limit": rule["max_short_share_bps"] / 1e4 if on else 0.0, "short_days": rule["max_short_duration_blocks"] / 7200, "short_lift": chain.value(PALLET, "ShortFunding") == "Lift"}


def due(row: dict, price: float, alpha: float) -> float:
    """TAO the shorts of one subnet pay into the pot at its removal: what they took out, and their alpha bought back one short at a time."""
    p, a = price if row["price"] is None else row["price"], alpha if row["depth"] is None else row["depth"]
    return sum(min(lift + (q * p * a / (a - q) if q < a else float("inf")), sold + locked + lift) for q, sold, locked, lift in row["short"])


def attach(net, loans: dict):
    """The same reading with its loans: what the shorts will pay, and what the longs took and locked."""
    dues, lifted, longs, price = 0 * net.tao, 0 * net.tao, {}, net.price
    for i, n in enumerate(net.netuid.tolist()):
        if n in loans:
            dues[i] = due(loans[n], price[i], net.alpha[i])
            lifted[i] = sum(x[1] for x in loans[n]["long"])
            if loans[n]["long"]:
                longs[i] = sorted(([x[0], x[2]] for x in loans[n]["long"]), key=lambda x: -x[0] / max(x[1], 1e-300))
    return replace(net, dues=dues, lifted=lifted, longs=longs, loans=loans)
