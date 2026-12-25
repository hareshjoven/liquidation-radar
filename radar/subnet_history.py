"""Check the removal rule against every subnet number that changed hands since removals began.

One old block shows when each number was last taken, so the walk goes from one handover to the next instead of through every day.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from radar.subnets import PALLET, reward
from radar.substrate import Chain, Metadata

ARCHIVE = ["https://archive.chain.opentensor.ai:443"]
ROOT = Path("data/subnets")
TOP = 160
ITEMS = {"born": "NetworkRegisteredAt", "slow": "SubnetMovingPrice"}
ONES = {"immunity": "NetworkImmunityPeriod", "limit": "SubnetLimit", "start": "NetworkRegistrationStartBlock"}


def number(raw: str | None) -> int:
    return int.from_bytes(bytes.fromhex(raw[2:]), "little") if raw else 0


def snapshot(meta: Metadata, block: int | None) -> dict:
    """When each number was taken and its slow price, at one block. Old blocks are kept on disk."""
    path = ROOT / "handovers" / f"{block}.json"
    if block and path.exists():
        return json.loads(path.read_text())
    c = Chain(ARCHIVE if block else None, block, meta)
    keys = {c._prefix(PALLET, item) + n.to_bytes(2, "little").hex(): (name, n) for name, item in ITEMS.items() for n in range(1, TOP + 1)}
    keys |= {c._prefix(PALLET, item): (name, None) for name, item in ONES.items()}
    out = {name: [0] * (TOP + 1) for name in ITEMS} | {"block": c.block}
    for key, raw in c.ask("state_queryStorageAt", list(keys), c.hash)[0]["changes"]:
        name, n = keys[key]
        if n is None:
            out[name] = number(raw)
        else:
            out[name][n] = number(raw)
    if block:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out))
    return out


def ranking(s: dict, at: int) -> list[int]:
    """Subnets a removal at block `at` could take, first to go first."""
    able = [n for n in range(1, TOP + 1) if s["born"][n] and at >= s["born"][n] + s["immunity"]]
    return sorted(able, key=lambda n: (s["slow"][n], s["born"][n]))


def judge(s: dict, n: int, taken: int) -> dict:
    """What the rule said one block before number `n` got a new owner."""
    order = ranking(s, taken)
    return {"netuid": n, "taken": taken, "before": s["born"][n], "rank": order.index(n) + 1 if n in order else None,
            "named": order[0] if order else None, "able": len(order), "count": sum(map(bool, s["born"])), "limit": s["limit"],
            "slow": s["slow"][n] / 2**32, "next": s["slow"][order[1]] / 2**32 if len(order) > 1 else None}


def emptied(meta: Metadata, n: int, taken: int) -> dict | None:
    """The last block before number `n` was emptied, for a number that stood empty until `taken`."""
    seen = sorted(int(p.stem) for p in (ROOT / "handovers").glob("*.json") if int(p.stem) < taken)
    low = max((b for b in seen if snapshot(meta, b)["born"][n]), default=None)
    if low is None:
        return None
    high = min(b for b in seen if b > low)
    while high - low > 1:
        c = Chain(ARCHIVE, (low + high) // 2, meta)
        there = c.ask("state_getStorage", c._prefix(PALLET, ITEMS["born"]) + n.to_bytes(2, "little").hex(), c.hash)
        low, high = (c.block, high) if there else (low, c.block)
    return snapshot(meta, low)


def locks(count: int = 40) -> None:
    """What the price rule says each registration cost one block before it, against what the chain then recorded."""
    meta, rows, out = Chain().meta, json.loads((ROOT / "handovers.json").read_text())[:count], []
    names = ("NetworkLastLockCost", "NetworkLockReductionInterval", "NetworkMinLockCost", "TotalIssuance", "LastRateLimitedBlock")
    keep = ROOT / "locks"
    keep.mkdir(exist_ok=True)

    def look(block: int) -> list[int]:
        path = keep / f"{block}.json"
        if not path.exists():
            c = Chain(ARCHIVE, block, meta)
            ks = [c._prefix(PALLET, n) + ("02" if n == "LastRateLimitedBlock" else "") for n in names]
            found = dict(c.ask("state_queryStorageAt", ks, c.hash)[0]["changes"])
            path.write_text(json.dumps([number(found[k]) for k in ks]))
        return json.loads(path.read_text())

    # Registrations usually pay some 20 blocks before they get their number. The state just before that says when and how much.
    before = [look(r["taken"] - 1) for r in rows]
    late = [r["taken"] - b[4] < 100 for r, b in zip(rows, before)]
    for i, r in enumerate(rows):
        last, fall, least, issued, since = before[i]
        at, paid = r["taken"], look(r["taken"])[0]
        if late[i]:
            at, paid = since, last
            earlier = before[i + 1] if late[i + 1:i + 2] == [True] else look(at - 1)
            last, since = earlier[0], earlier[4]
        elif paid == last:
            out.append({"taken": r["taken"], "said": None})  # the chain wrote the price down later and never stored the payment's block
            continue
        fall = int(fall * reward(issued / 1e9))
        out.append({"taken": r["taken"], "said": max(2 * last - last // fall * (at - since), least) / 1e9, "paid": paid / 1e9, "at": at, "waited": at - since})
        print(out[-1], flush=True)
    known = [x for x in out if x["said"]]
    right = sum(x["said"] == x["paid"] for x in known)
    (ROOT / "lock.json").write_text(json.dumps({"checked": right, "tried": len(known), "unknown": len(out) - len(known), "rows": out}))
    print(f"{right} of {len(known)} exact, {len(out) - len(known)} without a stored payment block")


def main():
    now = Chain()
    s = snapshot(now.meta, None)
    start, rows, done = s["start"], [], set()
    todo = {(b, n) for n, b in enumerate(s["born"]) if b > start}
    while todo:
        taken, n = max(todo)
        todo.discard((taken, n))
        done.add((taken, n))
        s = snapshot(now.meta, taken - 1)
        todo |= {(b, k) for k, b in enumerate(s["born"]) if b > start} - done
        rows.append(judge(s, n, taken))
        (ROOT / "handovers.json").write_text(json.dumps(rows))
        print(rows[-1], flush=True)
    for i, r in enumerate(rows):
        if not r["before"] and (s := emptied(now.meta, r["netuid"], r["taken"])):
            rows[i] = judge(s, r["netuid"], s["block"] + 1) | {"empty_until": r["taken"]}
            print("emptied earlier", rows[i], flush=True)
    (ROOT / "handovers.json").write_text(json.dumps(rows))
    (ROOT / "done").write_text(str(start))
    held = [r for r in rows if r["before"]]
    print(f"{len(rows)} registrations since block {start}: {len(held)} replaced a subnet, {len(rows) - len(held)} took a new number")
    print(f"the rule named the right subnet {sum(r['rank'] == 1 for r in held)} of {len(held)} times")


if __name__ == "__main__":
    locks() if "locks" in sys.argv else main()
