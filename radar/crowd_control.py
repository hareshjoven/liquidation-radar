"""Were the subnets that stayed also priced at their payout? Rules: docs/CROWD_CONTROL.md.

`python -m radar.crowd_control read` reads them, `python -m radar.crowd_control` scores.
"""
from __future__ import annotations

import json
import sys

import numpy as np

from radar.payout_check import DAY, NEWER, PALLET, POOL, ROOT, STAKED, Past, ahead, key, number, twox
from radar.rush_test import NEAR, level, rows

KEPT, MOST, LONG = ROOT / "crowd_control.json", 128, 30 * DAY


def cases() -> list[dict]:
    return [r for r in rows() if not r["newer"] and level(r) and r["early"]["kept"] is not None]


def read() -> None:
    kept, past = json.loads(KEPT.read_text()) if KEPT.exists() else {}, Past()
    for r in cases():
        if str(r["removed"]) in kept:
            continue
        ids = [n for n in range(1, MOST + 1) if n != r["netuid"]]
        keys = [key(PALLET, NEWER)]
        for n in ids:
            tail = n.to_bytes(2, "little")
            keys += [*(key(PALLET, item, n) for item in POOL.values()), key(PALLET, STAKED, n), key("Swap", "SwapBalancer") + twox(tail, 64).hex() + tail.hex(),
                     key(PALLET, "SubnetBasketLiveAlpha", n)]
        got = past.raw(r["removed"] - 1, *keys)
        kept[str(r["removed"])] = {"newer": number(got[0]) if got[0] else 2**63,
                                   "states": {n: [number(x) if x else None for x in got[1 + 8 * k:9 + 8 * k]] for k, n in enumerate(ids)}}
        KEPT.write_text(json.dumps(kept))
    print(len(kept), "blocks,", past.requests, "requests,", past.waited, "s told to wait")


def stayed(r: dict, saved: dict, gone: list[tuple[int, int]]) -> dict[int, float]:
    """Payout against price for every other subnet that qualifies."""
    block, out = r["removed"], {}
    for n, (tao, alpha, held, protocol, born, staked, quote, basket) in saved["states"].items():
        if not (tao and alpha and held and born and staked) or born > saved["newer"] or born > block - LONG:
            continue
        if any(m == int(n) and block <= b <= block + LONG for m, b in gone):
            continue
        q, basket, staked = quote / 1e18 if quote else 0.5, (basket or 0) / 1e9, staked / 1e9
        if staked <= basket:
            continue
        state = {"tao": tao, "alpha": alpha, "protocol": protocol or 0, "born": born, "newer": saved["newer"], "quote": q, "more": [0, 0, basket]}
        out[int(n)] = ahead(state, basket, staked) / ((1 - q) / q * tao / alpha)
    return out


def score(every: list[dict], kept: dict, gone: list[tuple[int, int]]) -> dict:
    near, middle, rank, count = [], [], [], []
    for r in every:
        gaps = np.abs(np.log(list(stayed(r, kept[str(r["removed"])], gone).values())))
        own = abs(np.log(level(r)))
        near.append(float((gaps <= NEAR + 1e-12).mean()))
        middle.append(float(np.median(gaps)))
        rank.append(int((gaps < own).sum()) + 1)
        count.append(len(gaps))
    mine = [abs(np.log(level(r))) for r in every]
    share = float(np.mean([g <= NEAR + 1e-12 for g in mine]))
    return {"blocks": len(every), "removed_near": share, "stayed_near": float(np.mean(near)), "passes": bool(np.mean(near) < share / 2),
            "gap_removed": float(np.median(mine)), "gap_stayed": float(np.median(middle)), "ranks": list(zip(rank, count)), "near": near}


def main() -> None:
    if sys.argv[1:] == ["read"]:
        return read()
    out = score(cases(), json.loads(KEPT.read_text()), [(r["netuid"], r["removed"]) for r in rows()])
    (ROOT / "crowd_control_result.json").write_text(json.dumps(out))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
