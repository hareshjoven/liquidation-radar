"""What the chain's two payout rules, and one that undoes late buying, would mean for every trading subnet. Proof in docs/PAYOUT_RULES.md."""
import json
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import subnets


def older(net: subnets.Network) -> subnets.Network:
    return replace(net, fresh_from=10**12)


def newer(net: subnets.Network) -> subnets.Network:
    return replace(net, fresh_from=-1)


def funded(net: subnets.Network) -> np.ndarray:
    """TAO left in each pool once the chain has sold the shared funds' alpha."""
    return net.tao * (net.alpha / np.maximum(net.alpha + net.basket, 1e-300)) ** ((1 - net.quote) / net.quote)


def undo(net: subnets.Network, recent: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Our rule: TAO for each alpha bought in the last week, and for each alpha held longer. `recent` is how much was bought.

    The shared funds' alpha is sold first. Late alpha then gets an equal share, or what selling all of it back would bring if that is less."""
    net, power = older(net), (1 - net.quote) / net.quote
    pool = net.alpha + net.basket
    more = np.divide(recent, pool, out=np.zeros_like(pool), where=pool > 0)
    each, back = subnets.payout(net), -funded(net) * np.expm1(-power * np.log1p(more))
    without = replace(net, tao=funded(net) - back, alpha=pool + recent, held=net.held - net.basket - recent, basket=np.zeros_like(pool))
    undone = recent * each > back
    return np.where(undone, np.divide(back, recent, out=np.zeros_like(back), where=recent > 0), each), np.where(undone, subnets.payout(without), each)


def lows(kept: tuple, week: int, before, now) -> tuple:
    """What our rule needs per holder: (week, least held in it, least held in the week before). Call it only when a balance changes, or to read it."""
    then, this, last = kept
    if week > then:
        this, last = before, this if week == then + 1 else before
    return week, min(this, now), last


def late(net: subnets.Network, rule=lambda after, x: (subnets.payout(after),) * 2, old: float = 0, funds: float = 0) -> np.ndarray:
    """Most TAO that somebody could gain in each subnet by buying just before a removal and being paid out, if nobody else trades.

    They may already own some of the older alpha and of the shared funds, given as shares. The gain is linear in both."""
    share = np.geomspace(1e-9, 0.999, 3000)[:, None]
    x, cost = share * net.alpha, net.tao * np.expm1(-(1 - net.quote) / net.quote * np.log1p(-share))
    after = replace(net, tao=net.tao + cost, alpha=net.alpha - x, held=net.held + x)
    own = lambda n, each: old * (net.held - net.basket) * each + funds * (n.tao - funded(n))
    recent, long = rule(after, x)
    return np.nanmax(x * recent - cost + own(after, long) - own(net, rule(net, 0 * net.alpha)[1]), axis=0, initial=0)


def compare(net: subnets.Network) -> dict:
    on = np.flatnonzero(~np.isnan(net.started) & (net.held > net.basket) & (net.alpha > 0))
    old, new, out = older(net), newer(net), {}
    stop = {k: np.array([subnets.rush(n, i) for i in on]) for k, n in (("older", old), ("newer", new))}
    gain = {"older": late(old)[on], "newer": late(new)[on]}
    stop["undo"], gain["undo"] = stop["older"], late(old, lambda after, x: undo(after, x))[on]
    for k in stop:
        free, race = gain[k] > 1e-6, stop[k] > 0
        out[k] = {"free": int(free.sum()), "race": int(race.sum()), "neither": int((~free & ~race).sum()), "both": int((free & race).sum()),
                  "furthest": float(stop[k].max()), "gain": float(gain[k].sum())}
    young, held = on[net.born[on] > net.fresh_from], net.held - net.basket
    return {"block": net.block, "count": len(on), "rules": out, "young": len(young),
            "paid": {k: float((subnets.payout(n) * held)[young].sum()) for k, n in (("older", old), ("newer", new))}}


def main() -> None:
    from .deck import network
    saved = json.loads(Path("data/subnets/record.json").read_text())["record"]
    r = compare(network(saved))
    print(f"block {r['block']:,}, {time.strftime('%d %B %Y', time.gmtime(saved['time']))}, {r['count']} trading subnets\n")
    print("| Rule | Buying just before pays off | Holders would race to sell | Neither | Furthest a race goes |\n| --- | --- | --- | --- | --- |")
    for k, name in (("older", "Older: share it among holders"), ("newer", "Newer: count the pool's tokens too"), ("undo", "Ours: undo late buying first")):
        v = r["rules"][k]
        print(f"| {name} | {v['free']} | {v['race']} | {v['neither']} | {'never stops' if v['furthest'] == 1 else format(v['furthest'], '.0%') + ' sold'} |")
    print(f"\n{r['young']} subnets under the newer rule: {r['paid']['newer']:,.0f} TAO to holders, {r['paid']['older']:,.0f} under the older one")


if __name__ == "__main__":
    main()
