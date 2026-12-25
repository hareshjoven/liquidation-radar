"""Would the projection have named each removed subnet days ahead? Rules in docs/SUBNET_BACKTEST.md."""
from __future__ import annotations

import json

import numpy as np

from radar.subnet_history import ARCHIVE, ROOT, TOP, number
from radar.subnets import DAY, PALLET, Network, ahead
from radar.substrate import Chain, twox

AHEAD = (7, 14, 30)
ITEMS = {"born": (PALLET, "NetworkRegisteredAt"), "slow": (PALLET, "SubnetMovingPrice"), "tao": (PALLET, "SubnetTAO"), "alpha": (PALLET, "SubnetAlphaIn"),
         "first": (PALLET, "FirstEmissionBlockNumber"), "halving": (PALLET, "EMAPriceHalvingBlocks"), "quote": ("Swap", "SwapBalancer"), "root": ("Swap", "AlphaSqrtPrice")}
ONES = {"immunity": "NetworkImmunityPeriod", "weight": "SubnetMovingAlpha"}


def old(meta, block: int) -> dict:
    path = ROOT / "before" / f"{block}.json"
    if path.exists():
        return json.loads(path.read_text())
    c, keys = Chain(ARCHIVE, block, meta), {}
    for name, item in ITEMS.items():
        for n in range(1, 129):
            k = n.to_bytes(2, "little")
            keys[c._prefix(*item) + (twox(k, 64) + k if item[0] == "Swap" else k).hex()] = (name, n)
    keys |= {c._prefix(PALLET, item): (name, None) for name, item in ONES.items()}
    out = {name: [None] * (TOP + 1) for name in ITEMS} | {name: None for name in ONES}
    for key, raw in c.ask("state_queryStorageAt", list(keys), c.hash)[0]["changes"]:
        name, n = keys[key]
        if n is None:
            out[name] = raw
        else:
            out[name][n] = raw
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out))
    return out


def network(s: dict, block: int) -> Network:
    ids = [n for n in range(1, TOP + 1) if s["born"][n]]
    row = lambda name, empty=0: np.array([number(s[name][n]) if s[name][n] else empty for n in ids], float)
    none = np.zeros(len(ids))
    first = row("first", np.nan)
    net = Network(block, 128, number(s["immunity"]), 0, 0, 0, 1, 0, number(s["weight"]) / 2**32 if s["weight"] else 0.0003, 0, np.array(ids), [""] * len(ids),
                  row("tao") / 1e9, row("alpha") / 1e9, none, none, none, row("quote", 5e17) / 1e18, row("slow") / 2**32, row("born"), first - 1, row("halving", 201600))
    return net


def price(s: dict, net: Network) -> np.ndarray:
    """Before the weighted pool, the chain kept the square root of the price itself."""
    root = np.array([number(s["root"][n]) / 2**64 if s["root"][n] else 0 for n in net.netuid])
    plain = np.array([not s["quote"][n] for n in net.netuid])
    return np.where(plain & (root > 0), root**2, net.price)


def place(values, able, i) -> int:
    return 1 + int((able & (values < values[i])).sum())


def main():
    now = Chain()
    gone = [r for r in json.loads((ROOT / "handovers.json").read_text()) if r["before"]]
    table = []
    for days in AHEAD:
        for r in gone:
            block = r["taken"] - days * DAY
            s = old(now.meta, block)
            net = network(s, block)
            i = np.flatnonzero((net.netuid == r["netuid"]) & (net.born == r["before"]))
            if not len(i):
                table.append({"days": days, **r, "today": None})
                continue
            able = ~net.protected(r["taken"])
            table.append({"days": days, "netuid": r["netuid"], "taken": r["taken"], "able": int(able.sum()), "today": place(net.slow, able, i[0]),
                          "projected": place(ahead(net, days * DAY, price(s, net)), able, i[0])})
            print(table[-1], flush=True)
    out = {"cases": table, "score": {}}
    rng = np.random.default_rng(0)
    for days in AHEAD:
        t = [r for r in table if r["days"] == days and r["today"]]
        a, b = np.array([r["today"] for r in t]), np.array([r["projected"] for r in t])
        gap = (b - a)[rng.integers(0, len(t), (10000, len(t)))].mean(1)
        low, high = np.percentile(gap, [2.5, 97.5])
        say = lambda x: {"first": int((x == 1).sum()), "five": int((x <= 5).sum()), "median": float(np.median(x)), "mean": float(x.mean())}
        out["score"][days] = {"cases": len(t), "left_out": len(gone) - len(t), "today": say(a), "projected": say(b), "gap": [float(low), float(high)],
                              "pass": bool((b == 1).sum() >= (a == 1).sum() and high < 0)}
        print(days, out["score"][days])
    (ROOT / "backtest.json").write_text(json.dumps(out))


if __name__ == "__main__":
    main()
