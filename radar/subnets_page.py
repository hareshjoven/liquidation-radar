"""Build the subnet page: a saved reading, the storage keys a browser needs to read the chain itself, and the checks on past removals."""
from __future__ import annotations

import base64
import html
import gzip
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

from radar import lending, miners, rush_test, subnet_feeds, subnets, timelock
from radar.substrate import URLS, Chain, twox

HERE = Path(__file__).parent
ROOT = Path("data/subnets")
OUT = Path("dashboard/subnets.html")
KEPT = Path("evidence/subnets/page.json")
TOP = 160
P = subnets.PALLET
MAPS = {"added": "NetworksAdded", "tao": "SubnetTAO", "alpha": "SubnetAlphaIn", "held": "TotalAlphaStaked", "basket": "SubnetBasketLiveAlpha", "protocol": "SubnetProtocolAlpha", "slow": "SubnetMovingPrice",
        "born": "NetworkRegisteredAt", "first": "FirstEmissionBlockNumber", "halving": "EMAPriceHalvingBlocks", "who": "SubnetIdentitiesV3"}
ONES = {"limit": "SubnetLimit", "immunity": "NetworkImmunityPeriod", "gap": "NetworkRateLimit", "last": "NetworkLastLockCost", "fall": "NetworkLockReductionInterval", "issued": "TotalIssuance",
        "min": "NetworkMinLockCost", "weight": "SubnetMovingAlpha", "fresh": "TaoInRefundDeploymentBlock", "dollar": "TaoUsdPrice"}


def keys(chain: Chain) -> dict:
    ids = [n.to_bytes(2, "little") for n in range(1, TOP + 1)]
    maps = {name: chain._prefix(P, item) for name, item in MAPS.items()} | {"quote": chain._prefix("Swap", "SwapBalancer")}
    ones = {name: chain._prefix(P, item) for name, item in ONES.items()} | {"lastBlock": chain._prefix(P, "LastRateLimitedBlock") + "02",
        "bet": chain._prefix(lending.PALLET, "ShortParamsStore"), "betOn": chain._prefix(lending.PALLET, "IsShortingEnabled"), "betMint": chain._prefix(lending.PALLET, "ShortFunding")}
    usual = int.from_bytes(chain.meta.storage[P, "EMAPriceHalvingBlocks"]["default"], "little")
    return {"maps": maps, "ones": ones, "halving": usual, "loans": lending.KEYS,
            "mix": {"quote": [twox(k, 64).hex() for k in ids], "who": [hashlib.blake2b(k, digest_size=16).digest().hex() for k in ids]}}


def raw(chain: Chain, k: dict) -> list:
    every = [p + (k["mix"][name][n - 1] if name in k["mix"] else "") + n.to_bytes(2, "little").hex() for name, p in k["maps"].items() for n in range(1, TOP + 1)]
    return chain.ask("state_queryStorageAt", every + list(k["ones"].values()), chain.hash)[0]["changes"]


def record(net: subnets.Network) -> dict:
    r = lambda x, d=9: [None if np.isnan(v) else round(float(v), d) for v in x]
    whole = lambda x: [None if np.isnan(v) else int(v) for v in x]
    return {"block": net.block, "time": int(time.time()), "id": whole(net.netuid), "name": net.name, "tao": r(net.tao), "alpha": r(net.alpha), "held": r(net.held), "basket": r(net.basket),
            "protocol": r(net.protocol), "quote": r(net.quote, 15), "slow": r(net.slow, 12), "born": whole(net.born), "started": whole(net.started),
            "halving": whole(net.halving), "limit": net.limit, "immunity": net.immunity, "gap": net.gap, "last": net.last_lock, "lastBlock": net.last_lock_block,
            "fall": net.lock_fall, "min": net.min_lock, "weight": net.weight, "fresh": net.fresh_from, "dollar": net.dollar, "bet": net.short_limit, "betDays": net.short_days, "betLift": net.short_lift, "loans": net.loans}


PLACES = [1, 2, 6, 11, 21, 1000]  # first, 2nd to 5th, 6th to 10th, 11th to 20th, further back


def past() -> dict | None:
    path = ROOT / "handovers.json"
    if not (ROOT / "done").exists():
        return None
    rows, start = [r for r in json.loads(path.read_text()) if r["before"]], int((ROOT / "done").read_text())
    saved = json.loads((ROOT / "record.json").read_text())["record"]
    month = time.strftime("%B %Y", time.gmtime(saved["time"] - (saved["block"] - start) * 12))
    right = sum(r["rank"] == 1 for r in rows)
    text = (f"We walked back through every subnet number that changed hands since block {start:,}, in {month}. {len(rows)} subnets were removed. "
            f"One block before each removal we asked the chain's own rule who should go.")
    out = {"right": right, "total": len(rows), "last": np.histogram([r["rank"] for r in rows], PLACES)[0].tolist(), "text": text}
    test = ROOT / "backtest.json"
    if test.exists():
        test = json.loads(test.read_text())
        score, places = test["score"], {}
        for c in test["cases"]:
            places.setdefault(c["days"], []).append(c["today"])
        out["score"] = [{"days": int(d), "places": np.histogram(places[int(d)], PLACES)[0].tolist()} | s for d, s in score.items()]
        good = [d for d, s in score.items() if s["pass"]]
        near, far = score["7"], score["30"]
        out["text"] += (f" Knowing days ahead is harder. A week before, {near['today']['five']} of {near['cases']} were already among the five lowest. A month before, only {far['today']['five']} were. "
                        "We also tried carrying each slow price forward, with market prices held still. "
                        + (f"That passed its test at {', '.join(good)} days." if good else "It did not beat simply reading today's order, so this page leads with today's order."))
    return out


def paid() -> dict | None:
    """What removed subnets really paid, and how often the page's payout rule had it right. Nothing until the whole check has run."""
    path = ROOT / "payouts.json"
    if not path.exists():
        return None
    saved = json.loads(path.read_text())
    ahead, second = saved["summary"]["second"]["ahead"], saved["summary"]["second"]
    dots = [[r["netuid"], round(r["real"]["paid"] / r["real"]["alpha"] / r["price"]["7"], 4)] for r in saved["rows"] if r["price"]["7"] and r["real"]["alpha"]]
    text = (f"We rebuilt the payments of past removals from the chain. The payout rule above, read one block before each removal, was within 0.1% of what holders got in "
            f"{ahead['right']} of {second['removals']} cases. " + ("That passes the test we wrote down before running it. " if ahead["passes"] else "That fails the test we wrote down before running it, which asked for 95%. ")
            + "Each dot is one removed subnet: what one alpha was paid, against its price a week before. Many of them were removed under older rules, so this is a record and not a forecast.")
    return {"text": text, "dots": dots}


def stopped() -> dict | None:
    """Whether the crowd at past removals stopped where the rush says. Nothing until the test in docs/RUSH_TEST.md has been scored."""
    path = ROOT / "rush_test.json"
    if not path.exists():
        return None
    t, control = json.loads(path.read_text()), json.loads((ROOT / "crowd_control_result.json").read_text())
    fresh, way, new = t["fresh"], t["way"], t["newer"]
    text = (f"A month before an older subnet was removed, its payout and its price were typically {np.expm1(way['gap_30']):.0%} apart. At the last block it was {np.expm1(way['gap_0']):.0%}. "
            f"We wrote a test down first, then read {fresh['count']} removals we had not looked at: in {fresh['near']} the last price was within 10% of the payout. "
            f"Of the older subnets that stayed, only {control['stayed_near']:.0%} were that close at the same moments. "
            f"Newer subnets, in yellow, have no brake. In the middle one, those who stayed got {new['median']:.0%} of the last price.")
    return {"text": text, "good": fresh["passes"] and way["passes"], "lines": rush_test.lines()}


def sealed(count: int = 6) -> dict | None:
    """A few of the latest sealed forecasts, spread over their opening times. Only distinct, valid ones among those already open."""
    files = sorted(miners.HOME.glob("*.json.gz"))
    if not files:
        return None
    batch = json.loads(gzip.decompress(files[-1].read_bytes()))
    log = [json.loads(line) for line in (miners.HOME / "log.jsonl").read_text().splitlines()]
    opened = {r["hk"]: r for r in map(json.loads, (miners.HOME / "opened.jsonl").read_text().splitlines()) if r["file"] == files[-1].name}
    ready, seen = [], set()
    for p in batch:
        said = opened.get(p["hk"], {}).get("btc")
        if said and tuple(said) not in seen:
            seen.add(tuple(said))
            ready.append(p)
    later = sorted((p for p in batch if p["hk"] not in opened), key=lambda p: p["round"])
    spread = lambda rows, n: [rows[i] for i in sorted({round(k * (len(rows) - 1) / max(n - 1, 1)) for k in range(n)})] if rows else []
    pack = lambda h: base64.b64encode(bytes.fromhex(h)).decode()
    chosen = spread(ready, count // 2) + spread(later, count - count // 2)
    return {"saved": log[-1]["saved"], "miners": len(batch), "batches": len(log), "hash": log[-1]["sha256"],
            "list": [{"hk": p["hk"], "round": p["round"], "opens": timelock.opens_at(p["round"]), "owner": p["owner"], "pke": p["pke"],
                      "lock": pack(p["time"]), "nonce": pack(p["nonce"]), "text": pack(p["text"])} for p in chosen]}


def ours() -> dict:
    """What the page says about the past, from our own files. Each part is None where they are missing."""
    lock, paid_file = ROOT / "lock.json", ROOT / "payouts.json"
    return {"past": past(), "paid": paid(), "stopped": stopped(), "sealed": sealed(),
            "checked": {k: v for k, v in json.loads(lock.read_text()).items() if k in ("checked", "tried", "unknown")} if lock.exists() else None,
            "payout": json.loads(paid_file.read_text())["summary"]["second"] if paid_file.exists() else None}


def history() -> dict:
    """The same with the gaps filled from evidence/, so that a page built from a clone says all that ours does."""
    kept = json.loads(KEPT.read_text(encoding="utf8")) if KEPT.exists() else {}
    return {k: v or kept.get(k) for k, v in ours().items()}


def build(saved: bool = False) -> None:
    path = ROOT / "record.json"
    if saved:
        data = json.loads(path.read_text())
    else:
        chain = Chain()
        k = keys(chain)
        net = subnets.read(chain)
        free = max(net.limit - net.count, 0)
        first = np.ceil(subnets.soonest(net) / subnets.DAY * 2) / 2
        days = np.unique(np.concatenate([[first], np.arange(np.ceil(first), 61)]))
        plans = subnets.cheapest(net, free + 1, days)
        data = {"record": record(net), "keys": k, "top": TOP, "urls": [miners.SUBNET_RPC, *URLS],
                "cost": {"block": net.block, "count": free + 1, "plans": [{"days": float(d), "total": round(p[0], 1), "when": p[1]} for d, p in zip(days, plans) if p]}}
        data["feeds"] = subnet_feeds.read(net.block)
        ROOT.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        (ROOT / "raw.json").write_text(json.dumps({"block": net.block, "changes": raw(chain, k), "loans": lending.raw(chain)}))
    told = history()
    data["cost"] |= told["checked"] or {}
    page = (HERE / "subnets.html").read_text(encoding="utf8")
    style = re.search(r"<style>(.*?)</style>", (HERE / "dashboard.html").read_text(encoding="utf8"), re.S)[1]
    text = json.dumps(data | {k: told[k] for k in ("past", "paid", "stopped", "sealed")} | {"beacon": miners.DRAND, "risk": subnet_feeds.RISK}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    r = data["record"]
    old = [i for i, b in enumerate(r["born"]) if r["block"] >= b + r["immunity"]]
    who = r["name"][min(old, key=lambda i: (r["slow"][i], r["born"][i], r["id"][i]))] if old else "Nobody"
    OUT.write_text(page.replace("/*WHO*/", html.escape(who)).replace("/*STYLE*/", style.strip()).replace("/*OPENER*/", (HERE / "opener.js").read_text(encoding="utf8")).replace("/*DATA*/", text), encoding="utf8", newline="\n")
    print(f"{OUT}: {OUT.stat().st_size / 1024:.0f} KB at block {data['record']['block']:,}")


if __name__ == "__main__":
    build("saved" in sys.argv)
