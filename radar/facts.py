"""Every dated number the submission text uses, worked out from the saved reading: python -m radar.facts"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from radar import deck, lending, payout_rules, subnets

MONTH = 30 * subnets.DAY


def facts(saved: dict) -> dict:
    net, plans = deck.network(saved["record"]), saved["cost"]["plans"]
    rules = payout_rules.compare(net)
    young = [i for i in np.flatnonzero(~np.isnan(net.started) & (net.held > net.basket) & (net.born > net.fresh_from))]
    bare, true = subnets.payout(lending.attach(net, {})), subnets.payout(net)
    off = [i for i, n in enumerate(net.netuid.tolist()) if n in net.loans and true[i] and abs(bare[i] / true[i] - 1) > 0.01]
    lost = [place - then for _, place, then in subnets.fallen(net, MONTH)]
    near, kept = subnets.queue(net)[:20], (net.held - net.basket) * net.price * net.dollar
    margin = [float(subnets.needed(net, i, 7 * subnets.DAY)[2]) * net.dollar for i in subnets.queue(net)[1:]]
    cheap = next(p for p in plans if p["total"] <= 1.05 * min(q["total"] for q in plans))
    return {
        "Bittensor block": net.block,
        "read on (UTC)": time.strftime("%d %B %Y %H:%M", time.gmtime(saved["record"]["time"])),
        "places": net.limit,
        "places taken": net.count,
        "trading subnets": rules["count"],
        "newer subnets": len(young),
        "newer subnets where a rush has no brake": sum(subnets.rush(net, i) == 1 for i in young),
        "subnets whose own rush puts them first within a week": int(subnets.feared(net, 7 * subnets.DAY).sum()),
        "older rule: buying late pays in": rules["rules"]["older"]["free"],
        "older rule: a race to sell in": rules["rules"]["older"]["race"],
        "newer rule: a race to sell in": rules["rules"]["newer"]["race"],
        "our rule: neither problem in": rules["rules"]["undo"]["neither"],
        "payout over 1% off without the loans in": len(off),
        "limit on shorts": f"{net.short_limit:.0%}",
        "largest fall by shorts alone": f"{1 - float((subnets.shorted(net) / net.price)[net.price > 0].min()):.1%}",
        "places lost to shorts, at most": max(lost),
        "places lost to shorts, middle case": int(np.median(lost)),
        "could be made the lowest at a limit of 200%": sum(subnets.short_limit_for_last(net, i, MONTH) <= 2 for i in range(net.count)),
        "first removal in a rush, TAO": round(plans[0]["total"]),
        "first removal with patience, TAO": round(cheap["total"]),
        "days that takes": round(cheap["days"]),
        "payout below the market price in": int((true < net.price)[~np.isnan(net.started) & (net.held > net.basket)].sum()),
        "held in the 20 subnets nearest the exit, $": round(float(kept[near].sum())),
        "a week of selling under $100,000 puts first": sum(m < 1e5 for m in margin),
        "days a newcomer is protected": round(net.immunity / subnets.DAY),
    }


if __name__ == "__main__":
    for name, value in facts(json.loads(Path("data/subnets/record.json").read_text())).items():
        print(f"{name:55} {value:,}" if isinstance(value, int) and name != "days that takes" else f"{name:55} {value}")
