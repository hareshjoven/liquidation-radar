"""Check the payout against what every past removal paid, and against the price before it. Rules: docs/PAYOUT_CHECK.md,
docs/PAYOUT_CHECK_2.md and docs/PAYOUT_CHECK_3.md.

The chain has paid holders in three ways: deposits inside the registration, transfers inside it, and since early 2026 transfers in the blocks after
the removal.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import requests

from radar.subnet_history import ARCHIVE, number
from radar.subnets import DAY, PALLET
from radar.substrate import URLS, Bytes, Metadata, twox

ROOT = Path("data/subnets")
KEEP = ROOT / "payouts"
META = ROOT / "meta"
POOL = {"tao": "SubnetTAO", "alpha": "SubnetAlphaIn", "held": "SubnetAlphaOut", "protocol": "SubnetProtocolAlpha", "born": "NetworkRegisteredAt"}
NEWER, STAKED = "TaoInRefundDeploymentBlock", "TotalAlphaStaked"
BASKET = "0x" + b"modlsubtensrbeta/esc".ljust(32, b"\0").hex()  # holds alpha for the validators' funds; the chain sells it before it pays
DAYS = (1, 7, 30)
GROUP = 10  # blocks read in one request
CROWD = 100  # accounts read in one request
SEEN = {(100, 6693448), (7, 9568318), (57, 9557518), (84, 9546722)}  # read before the second rule was written, as was subnet 86


def key(pallet: str, item: str, n: int | None = None) -> str:
    return "0x" + (twox(pallet.encode(), 128) + twox(item.encode(), 128)).hex() + ("" if n is None else n.to_bytes(2, "little").hex())


def account(n: int) -> bytes:
    """The account that holds subnet n's TAO."""
    return (b"modlsubtensr" + n.to_bytes(2, "little")).ljust(32, b"\0")


def compact(n: int) -> bytes:
    """A count as the chain writes it."""
    return bytes([n << 2]) if n < 64 else (n << 2 | 1).to_bytes(2, "little") if n < 2**14 else (n << 2 | 2).to_bytes(4, "little")


def stakes(raw: str, n: int) -> dict[str, int]:
    """Alpha of subnet n held by each account in the chain's answer to a stake request."""
    b, out = Bytes(bytes.fromhex(raw[2:])), {}
    for _ in range(b.compact()):
        who, total = "0x" + b.take(32).hex(), 0
        for _ in range(b.compact()):
            b.take(64)
            subnet, amount = b.compact(), b.compact()
            for _ in range(4):
                b.compact()
            b.u8()
            total += amount * (subnet == n)
        out[who] = total
    if b.at != len(b.data):
        raise ValueError("unexpected stake format")
    return out


def rate(pool: dict, newer: int) -> float:
    """TAO for each alpha, where `held` counts all alpha outside the pool (the first rule) or only what is staked (the second)."""
    return pool["tao"] / (pool["held"] + pool["protocol"] + (pool["alpha"] if pool["born"] > newer else 0))


def ahead(early: dict, basket: float, staked: float) -> float:
    """TAO that one alpha will be paid, said from the state one block before the removal (the third rule)."""
    spare_tao, spare_alpha, _ = early["more"]
    tao, alpha, q = early["tao"] / 1e9 + spare_tao, early["alpha"] / 1e9 + spare_alpha, early["quote"]
    after = alpha + basket
    return tao * (alpha / after) ** ((1 - q) / q) / (staked - basket + early["protocol"] / 1e9 + (after if early["born"] > early["newer"] else 0))


class Past:
    """Old blocks, from a free node that limits how often it may be asked: one request a second, with questions grouped."""
    GAP = 1.0

    def __init__(self):
        self.session, self.metas, self.hashes, self.last = requests.Session(), {}, {}, 0.0
        self.requests, self.waited = 0, 0

    def many(self, asks: list[tuple], url: str = ARCHIVE[0]) -> list:
        """The answers to several questions, each a method and its parameters, in one request."""
        if not asks:
            return []
        body = [{"jsonrpc": "2.0", "id": i, "method": m, "params": list(p)} for i, (m, *p) in enumerate(asks)]
        done, failed, problem = {}, 0, None
        while failed < 6:
            time.sleep(max(0.0, self.last + self.GAP - time.monotonic()))
            try:
                r = self.session.post(url, timeout=60, json=[x for x in body if x["id"] not in done])
                self.last, self.requests = time.monotonic(), self.requests + 1
                if r.status_code == 429:
                    pause = int(r.headers.get("retry-after", 60)) + 1
                    self.waited += pause
                    time.sleep(pause)
                    continue
                answers = r.json()
                before = len(done)
                done |= {x["id"]: x["result"] for x in answers if "result" in x}
                if len(done) == len(asks):
                    return [done[i] for i in range(len(asks))]
                problem = next(x["error"] for x in answers if "error" in x)
                if problem["code"] == -32004:  # its allowance for old blocks is used up for now
                    self.waited += 20
                    time.sleep(20)
                    continue
                failed = failed + 1 if len(done) == before else 0
            except (requests.RequestException, ValueError, KeyError, TypeError, StopIteration) as error:
                self.last, problem, failed = time.monotonic(), error, failed + 1
            time.sleep(2 + 2 * failed)
        raise RuntimeError(f"{asks[0][0]}: {problem}")

    def ask(self, method: str, *params):
        return self.many([(method, *params)])[0]

    def know(self, blocks) -> None:
        new = sorted(set(blocks) - self.hashes.keys())
        self.hashes.update(zip(new, self.many([("chain_getBlockHash", b) for b in new], URLS[0])))  # any node knows these, so the archive is not asked

    def hash(self, block: int) -> str:
        self.know([block])
        return self.hashes[block]

    def raw(self, block: int, *keys: str) -> list:
        return self.raws({block: keys})[block]

    def raws(self, wanted: dict) -> dict[int, list]:
        """Stored values at several blocks, in one request."""
        self.know(wanted)
        got = self.many([("state_queryStorageAt", list(keys), self.hashes[b]) for b, keys in wanted.items()])
        return {b: [dict(x[0]["changes"])[k] for k in keys] for (b, keys), x in zip(wanted.items(), got)}

    def pools(self, blocks: list[int], n: int) -> dict[int, dict]:
        """The subnet's pool and what else its payout depends on."""
        tail = n.to_bytes(2, "little")
        swap = [key("Swap", item) + twox(tail, 64).hex() + tail.hex() for item in ("SwapBalancer", "BalancerTaoReservoir", "BalancerAlphaReservoir")]
        keys = [*(key(PALLET, item, n) for item in POOL.values()), key(PALLET, STAKED, n), key(PALLET, NEWER), key(PALLET, "SubnetOwner", n),
                *swap, key(PALLET, "SubnetBasketLiveAlpha", n)]
        out = {}
        for b, got in self.raws(dict.fromkeys(blocks, keys)).items():
            kept, newer, owner, quote, *more = got[len(POOL):]
            out[b] = dict(zip(POOL, map(number, got))) | {"kept": number(kept) / 1e9 if kept else None, "newer": number(newer) if newer else 2**63,  # before the rule existed no subnet was newer
                                                         "owner": owner, "quote": number(quote) / 1e18 if quote else 0.5, "more": [number(x) / 1e9 if x else 0 for x in more]}
        return out

    def prices(self, blocks: list[int], n: int) -> list[float]:
        self.know(blocks)
        got = self.many([("state_call", "SwapRuntimeApi_current_alpha_price", "0x" + n.to_bytes(2, "little").hex(), self.hashes[b]) for b in blocks])
        return [number(x) / 1e9 for x in got]

    def stakes(self, holders: list[str], block: int, n: int) -> dict[str, int]:
        """Alpha of subnet n held by each account."""
        out = {}
        for k in range(0, len(holders), CROWD):
            some = holders[k:k + CROWD]
            asked = "0x" + compact(len(some)).hex() + "".join(who[2:] for who in some)
            out |= stakes(self.ask("state_call", "StakeInfoRuntimeApi_get_stake_info_for_coldkeys", asked, self.hash(block)), n)
        return {who: out.get(who, 0) for who in holders}

    def events(self, blocks: list[int]) -> dict[int, list]:
        """Each block's events."""
        self.know(range(min(blocks) - 1, max(blocks) + 1))
        raws = dict(zip(blocks, self.many([("state_getStorage", key("System", "Events"), self.hashes[b]) for b in blocks])))
        # Events are written by the version that ran the block, which is the one stored at its parent.
        # Versions only go up, so when the first and last block share one, so do all between them.
        ask = lambda some: [x["specVersion"] for x in self.many([("state_getRuntimeVersion", self.hashes[b - 1]) for b in some])]
        versions = ask(sorted({min(blocks), max(blocks)}))
        versions = versions[:1] * len(blocks) if len(set(versions)) == 1 else ask(blocks)
        out = {}
        for block, version in zip(blocks, versions):
            if version not in self.metas:
                path = META / f"{version}.gz"
                if not path.exists():
                    META.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(gzip.compress(bytes.fromhex(self.ask("state_getMetadata", self.hashes[block - 1])[2:])))
                self.metas[version] = Metadata(gzip.decompress(path.read_bytes()))
            meta = self.metas[version]
            out[block] = meta.decode(meta.storage["System", "Events"]["value"], Bytes(bytes.fromhex(raws[block][2:])))
        return out


def parts(event: dict) -> tuple[str, dict | list]:
    inner = event["event"][1][0]
    return inner if isinstance(inner, tuple) else (inner, {})


def payments(past: Past, n: int, last: int) -> tuple[int, list[tuple[int, str, int]]]:
    """The block in which subnet n was taken off the list, and every payment to a holder or the owner, in order, as block, account and amount.

    Payments can go on for some blocks after the removal, so this reads back from the last one until it meets the removal.
    """
    me, found, first = account(n), {}, None
    low = last
    while first is None:
        group = past.events(list(range(low - GROUP + 1, low + 1)) if low < last else [last])
        found |= group
        first = max((b for b, events in group.items() for e in events if parts(e)[0] == "NetworkRemoved" and parts(e)[1][0] == n), default=None)
        low = min(group) - 1
        if last - low > 2000:
            raise RuntimeError("no removal found")
    out = []
    for block, events in sorted(found.items()):
        if block < first:
            continue
        inside = next((str(e["phase"]) for e in events if parts(e)[0] == "NetworkRemoved"), None)
        if block == first != last:  # anything sent before the removal is someone's ordinary sale
            events = events[next(i for i, e in enumerate(events) if parts(e)[0] == "NetworkRemoved" and parts(e)[1][0] == n):]
        sent = [(e, *parts(e)) for e in events if parts(e)[0] in ("Transfer", "Deposit")]
        moved = [(block, x["to"], x["amount"]) for e, kind, x in sent if kind == "Transfer" and x["from"] == "0x" + me.hex()
                 and (str(e["phase"]) == inside or first != last) and not x["to"].startswith("0x6d6f646c")]
        if not moved and first == last:
            moved = [(block, x["who"], x["amount"]) for e, kind, x in sent if kind == "Deposit" and str(e["phase"]) == inside]
        out += moved
    return first, out


def look(past: Past, n: int, last: int) -> dict:
    """One removal: what the formula says, what was paid, and the price before."""
    first, paid = payments(past, n, last)
    before = min((b for b, _, _ in paid), default=last) - 1
    pools = past.pools(sorted({first - 1, before}), n)
    pool, early = pools[before], pools[first - 1]
    newer, owner = pool["newer"], pool["owner"]
    each = rate(pool, newer)
    holders = {}
    for _, who, amount in paid:
        holders[who] = holders.get(who, 0) + amount
    alpha = past.stakes(list(dict.fromkeys([*holders, BASKET])), first - 1, n)
    basket = alpha.pop(BASKET)
    staked = sum(alpha.values())
    others = sorted(holders.keys() - {owner}, key=holders.get, reverse=True)
    real = {"staked": staked / 1e9, "kept": early["kept"], "basket": basket / 1e9, "rate": rate(pool | {"held": staked}, newer) if staked else None,
            "paid": sum(holders[w] for w in others) / 1e9, "alpha": sum(alpha[w] for w in others) / 1e9, "holders": {w: [alpha[w], holders[w]] for w in holders},
            "owner": [alpha.get(owner, 0) / 1e9, holders.get(owner, 0) / 1e9], "top": [[alpha[w] / 1e9, holders[w] / 1e9] for w in others[:3]]}
    refund = 0
    if owner in holders:  # subnets from before the start block also give the owner their deposit back
        extra = holders[owner] - alpha[owner] * each
        if extra > 0.001 * holders[owner] + 1000:
            refund, holders[owner] = extra, holders[owner] - extra
    top = sorted(holders, key=holders.get, reverse=True)[:3]
    price = dict.fromkeys(map(str, (0, *DAYS)))
    when = {str(d): first - 1 - d * DAY for d in (0, *DAYS) if first - 1 - d * DAY > pool["born"]}
    price |= zip(when, past.prices(list(when.values()), n))
    return {"netuid": n, "removed": first, "paid_until": last, "pool": pool, "early": early, "newer": pool["born"] > newer, "rate": each, "payments": len(paid),
            "refund": refund / 1e9, "total": sum(holders.values()) / 1e9, "said": each * pool["held"] / 1e9, "real": real,
            "top": [{"alpha": alpha[w] / 1e9, "paid": holders[w] / 1e9, "said": alpha[w] * each / 1e9} for w in top], "price": price}


def off(said: float, paid: float) -> float:
    return abs(said / paid - 1) if paid else np.inf


def verdict(r: dict) -> dict:
    return {"total": off(r["said"], r["total"]), "holders": max((off(x["said"], x["paid"]) for x in r["top"]), default=np.inf)}


def summary(rows: list[dict]) -> dict:
    v = [verdict(r) for r in rows]
    out = {"removals": len(rows), "right": sum(x["total"] <= 1e-3 and x["holders"] <= 1e-3 for x in v), "total_right": sum(x["total"] <= 1e-3 for x in v),
           "holders_right": sum(x["holders"] <= 1e-3 for x in v), "worst_holder": max(x["holders"] for x in v), "worst_total": max(x["total"] for x in v)}
    for d in map(str, (0, *DAYS)):
        ratio = np.array([r["rate"] / r["price"][d] for r in rows if r["price"][d]])
        out[f"days_{d}"] = {"count": len(ratio), "median": float(np.median(ratio)), "middle": np.percentile(ratio, [25, 75]).tolist(), "waiting_paid": int((ratio > 1).sum())}
    return out


def second(r: dict) -> dict:
    """How far the second rule is from what everyone but the owner was paid."""
    x = r["real"]
    if not x["rate"] or not x["top"]:
        return {"total": np.inf, "holders": np.inf}
    return {"total": off(x["alpha"] * x["rate"], x["paid"]), "holders": max(off(a * x["rate"], paid) for a, paid in x["top"])}


def third(r: dict) -> float:
    """How far the rule that looks ahead is from what one alpha was paid."""
    x = r["real"]
    if not x["alpha"]:
        return np.inf
    # The sum over paid accounts never holds the funds' alpha, which is sold before anyone is paid.
    return off(ahead(r["early"], x["basket"], x["kept"] if x["kept"] is not None else x["staked"] + x["basket"]), x["paid"] / x["alpha"])


def score(rows: list[dict]) -> dict:
    """The second rule's result, on the removals nobody had looked at before it was written."""
    fresh = [r for r in rows if (r["netuid"], r["paid_until"]) not in SEEN and r["netuid"] != 86]
    right = lambda group: sum(max(second(r).values()) <= 1e-3 for r in group)
    kept = [off(r["real"]["kept"], r["real"]["staked"]) for r in rows if r["real"]["kept"]]
    early = [(third(r), r["real"]["basket"] > 0) for r in fresh]
    told = sum(x <= 1e-3 for x, _ in early)
    out = {"removals": len(fresh), "right": right(fresh), "passes": right(fresh) >= 0.95 * len(fresh), "already_seen": [right(r for r in rows if r not in fresh), len(rows) - len(fresh)],
           "ahead": {"right": told, "passes": told >= 0.95 * len(fresh), "median": float(np.median([x for x, _ in early])), "worst": max(x for x, _ in early),
                     "with_basket": [sum(x <= 1e-3 for x, b in early if b), sum(b for _, b in early)]},
           "running_total": {"count": len(kept), "worst": max(kept, default=None)}, "staked_part": float(np.median([r["real"]["staked"] / (r["pool"]["held"] / 1e9) for r in rows if r["pool"]["held"]]))}
    for d in map(str, (0, *DAYS)):  # what was really paid for one alpha, against the price
        ratio = np.array([r["real"]["paid"] / r["real"]["alpha"] / r["price"][d] for r in rows if r["price"][d] and r["real"]["alpha"]])
        out[f"days_{d}"] = {"count": len(ratio), "median": float(np.median(ratio)), "middle": np.percentile(ratio, [25, 75]).tolist(), "waiting_paid": int((ratio > 1).sum())}
    return out


def main():
    KEEP.mkdir(parents=True, exist_ok=True)
    todo = [r for r in json.loads((ROOT / "handovers.json").read_text()) if r["before"]]
    past = Past()
    for i, r in enumerate(todo):
        path = KEEP / f"{r['netuid']}-{r['taken']}.json"
        if not path.exists():
            try:
                began, past.requests, past.waited = time.monotonic(), 0, 0
                path.write_text(json.dumps(look(past, r["netuid"], r["taken"])))
                print(f"{i + 1} of {len(todo)}: subnet {r['netuid']}, {time.monotonic() - began:.0f} s, {past.requests} requests, {past.waited} s told to wait", flush=True)
            except Exception as error:
                print("could not read", r["netuid"], r["taken"], repr(error)[:200], flush=True)
    rows = [json.loads(p.read_text()) for r in todo if (p := KEEP / f"{r['netuid']}-{r['taken']}.json").exists()]
    out = {"asked": len(todo), "first": summary(rows), "second": score(rows)}
    (ROOT / "payouts.json").write_text(json.dumps({"summary": out, "rows": rows}))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main() if len(sys.argv) < 3 else print(json.dumps(look(Past(), int(sys.argv[1]), int(sys.argv[2])), indent=1))
