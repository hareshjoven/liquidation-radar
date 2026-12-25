"""Did past crowds stop where the rush says? Rules: docs/RUSH_TEST.md.

`python -m radar.rush_test read` reads the earlier states from the archive node, `python -m radar.rush_test` scores.
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

from radar.payout_check import DAYS, KEEP, ROOT, Past, ahead
from radar.subnets import DAY

STATES = ROOT / "rush_states.json"
NEAR = np.log(1.1)
# The files that existed when the rules were written: the idea came from these.
FIRST = {tuple(map(int, x.split("-"))) for x in """103-8762377 103-9321588 108-9111252 109-9535925 113-9525121 116-8294730 116-9210631 122-8238082 16-8460646 16-9392862
26-8123781 26-9514324 35-9046689 35-9485520 36-8884357 36-9420558 40-8409860 47-9499919 57-9557518 58-8511017 59-8938769 69-8138182 7-9568318 70-8825568
70-9364302 76-9003842 78-9471122 82-9155259 84-8085297 84-9546722 86-8693281 86-9289317 90-8618670 92-8352006 92-9247818 99-8572056 99-9447219""".split()}
SEEN = FIRST | {(100, 6693448)}


def rows() -> list[dict]:
    return sorted((json.loads(p.read_text()) for p in KEEP.glob("*.json")), key=lambda r: r["removed"])


def name(r: dict) -> str:
    return f"{r['netuid']}-{r['paid_until']}"


def read() -> None:
    """The subnet's pool 1, 7 and 30 days before each removal: one request each, and one for block hashes."""
    kept, past = json.loads(STATES.read_text()) if STATES.exists() else {}, Past()
    for r in rows():
        if name(r) in kept:
            continue
        blocks = {d: r["removed"] - 1 - d * DAY for d in DAYS if r["removed"] - 1 - d * DAY > r["pool"]["born"]}
        got = past.pools(list(blocks.values()), r["netuid"])
        kept[name(r)] = {str(d): got[b] for d, b in blocks.items()}
        STATES.write_text(json.dumps(kept))
    print(len(kept), "removals,", past.requests, "requests,", past.waited, "s told to wait")


def level(r: dict) -> float | None:
    """What one alpha was paid, against the last market price."""
    x, price = r["real"], r["price"]["0"]
    return x["paid"] / x["alpha"] / price if x["alpha"] and price else None


def then(r: dict, state: dict, day: str, real: bool = True) -> float | None:
    """The payout if the subnet had been removed that day, against that day's price. `real` uses the chain's own staked total where there is one."""
    price, out = r["price"][day], state["held"]
    if not price or not state["tao"] or not state["alpha"] or not out or not r["pool"]["held"]:
        return None
    basket = state["more"][2]
    staked = state["kept"] if real and state["kept"] is not None else out / 1e9 * (r["real"]["staked"] + r["real"]["basket"]) / (r["pool"]["held"] / 1e9)
    if staked <= basket:
        return None
    return ahead(state, basket, staked) / price


def lines() -> list[dict]:
    """For the page: each removal's payout against the price 30, 7 and 1 days before, and what was really paid against the last price."""
    states, out = json.loads(STATES.read_text()), []
    for r in rows():
        if level(r):
            s = states.get(name(r), {})
            out.append({"id": r["netuid"], "newer": r["newer"], "at": [round(x, 4) if x else None for x in [*(then(r, s[d], d) if d in s else None for d in ("30", "7", "1")), level(r)]]})
    return out


def way(group: list[dict], states: dict) -> dict:
    pairs = [(abs(np.log(level(r))), abs(np.log(b))) for r in group if level(r) and "30" in states.get(name(r), {}) and (b := then(r, states[name(r)]["30"], "30"))]
    if not pairs:
        return {"count": 0}
    end, start = np.array(pairs).T
    closer = int((end < start).sum())
    out = {"count": len(pairs), "gap_30": float(np.median(start)), "gap_0": float(np.median(end)), "closer": closer,
           "passes": bool(np.median(end) < np.median(start) / 2 and closer >= len(pairs) * 2 / 3)}
    for d in ("7", "1"):
        out[f"gap_{d}"] = float(np.median([abs(np.log(b)) for r in group if d in states.get(name(r), {}) and (b := then(r, states[name(r)][d], d))]))
    return out


def moves(group: list[dict], states: dict) -> dict:
    """Not scored: which side closed the gap in the last 30 days, the price or the payout. Changes as shares, for those that began above and below the price."""
    out = {}
    for side in ("above", "below"):
        both = [(r["price"]["0"] / r["price"]["30"] - 1, level(r) * r["price"]["0"] / (b * r["price"]["30"]) - 1) for r in group
                if level(r) and "30" in states.get(name(r), {}) and (b := then(r, states[name(r)]["30"], "30")) and (b > 1) == (side == "above")]
        out[side] = {"count": len(both)} | (dict(zip(("price", "payout"), np.median(both, 0).tolist())) if both else {})
    return out


def score(every: list[dict], states: dict) -> dict:
    def last(group):
        x = np.array([level(r) for r in group if level(r)])
        return {"count": len(x), "near": int((abs(np.log(x)) <= NEAR + 1e-12).sum()), "median": float(np.median(x)), "middle": np.percentile(x, [25, 75]).tolist()} if len(x) else {"count": 0}
    key = lambda r: (r["netuid"], r["paid_until"])
    old, new = [r for r in every if not r["newer"]], [r for r in every if r["newer"]]
    fresh = last([r for r in old if key(r) not in SEEN])
    fresh["passes"] = None if fresh["count"] < 10 else fresh["near"] >= fresh["count"] * 2 / 3
    both = [(then(r, s, d), then(r, s, d, False)) for r in old for d, s in states.get(name(r), {}).items() if s["kept"] is not None]
    return {"fresh": fresh, "first": last([r for r in old if key(r) in FIRST]), "newer": last(new), "way": way(old, states), "way_unread": way([r for r in old if key(r) not in SEEN], states), "moves": moves(old, states),
            "way_real_total": way([r for r in old if states.get(name(r), {}).get("30", {}).get("kept") is not None], states),
            "estimate_off": float(np.median([abs(b / a - 1) for a, b in both if a and b])) if both else None}


def main() -> None:
    if sys.argv[1:] == ["read"]:
        return read()
    out = score(rows(), json.loads(STATES.read_text()))
    (ROOT / "rush_test.json").write_text(json.dumps(out | {"time": int(time.time())}))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
