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
    """Our rule: TAO for each alpha bought lately, and for each alpha held longer. `recent` is how much was bought.

    The shared funds' alpha is sold first. Late alpha then gets an equal share, or what selling all of it back would bring if that is less."""
    net, power = older(net), (1 - net.quote) / net.quote
    pool = net.alpha + net.basket
    more = np.divide(recent, pool, out=np.zeros_like(pool), where=pool > 0)
    each, back = subnets.payout(net), -funded(net) * np.expm1(-power * np.log1p(more))
    without = replace(net, tao=funded(net) - back, alpha=pool + recent, held=net.held - net.basket - recent, basket=np.zeros_like(pool))
    undone = recent * each > back
    return np.where(undone, np.divide(back, recent, out=np.zeros_like(back), where=recent > 0), each), np.where(undone, subnets.payout(without), each)


SPAN = 14 * 7200  # blocks: how long alpha is held before our rule stops calling it recent


def settle(kept: tuple | None, now: int, held, span: int = SPAN) -> tuple | None:
    """The record as it stands at block `now`, for a holder whose balance has been `held` since it was last touched."""
    if kept is None or now < kept[0] + span:
        return kept
    since, _, then = kept
    return (since + span, then, held) if now < since + 2 * span and then < held else None


def touch(kept: tuple | None, now: int, before, after, span: int = SPAN) -> tuple | None:
    """What our rule needs per holder: (block it began, what counts as held for long, what will `span` later). None if all of it does.

    Call it when a balance changes. Nothing bought less than `span` ago ever counts as held for long, and a single purchase does after exactly `span`."""
    kept = settle(kept, now, before, span)
    since, long, then = kept or (now, before, max(before, after))
    return (since, min(long, after), min(then, after)) if long < after else None


def move(giver: tuple | None, taker: tuple | None, now: int, had, sent, held, got=None, span: int = SPAN) -> tuple[tuple | None, tuple | None]:
    """Both records after a holder of `had` sends `sent` within one subnet to a holder of `held`. Its age goes with it, newest first, as in a sale.

    `got` is what the taker's balance grows by, if it is counted in other units."""
    got, since, now_long, soon = sent if got is None else got, *(settle(giver, now, had, span) or (now, had, had))
    long, then = (max(0, x - had + sent) * got // sent for x in (now_long, soon))
    began, old, next_ = settle(taker, now, held, span) or (since, held, held)
    if since > began:
        then = long  # held since the giver's span began, which is later than the taker's
    return touch(giver, now, had, had - sent, span), (began, old + long, next_ + then) if old + long < held + got else None


def share(pot, tokens, longs):
    """The rate that shares a pot equally among `tokens` and the locked alpha of the longs, each long less the TAO it took. One worth less than it took drops out."""
    longs = sorted(longs, key=lambda x: x[0] / x[1])
    while tokens or longs:
        rate = (pot + sum(t for t, _ in longs)) / (tokens + sum(a for _, a in longs))
        if not longs or rate * longs[-1][1] >= longs[-1][0]:
            return rate
        longs.pop()
    return 0 * pot


def split(left, back, dues, older, recent, longs=(), late=()):
    """The draft proposal's payout for one subnet: (TAO for each recent alpha, TAO for each older one).

    `left` is the TAO in the pool once the shared funds' alpha is sold and `back(x)` what selling x more alpha would bring. `older` counts the chain's own alpha.
    Loans are (TAO taken, alpha locked): `longs` were opened long ago, `late` ones lately."""
    pot, new = left + dues, recent + sum(a for _, a in late)
    each = share(pot, older + recent, [*longs, *late])
    if new:
        each = min(each, back(new) / new)
    return each, share(pot - each * new + sum(min(t, each * a) for t, a in late), older, longs)


def late(net: subnets.Network, rule=lambda after, x: (subnets.payout(after),) * 2, old: float = 0, funds: float = 0) -> np.ndarray:
    """Most TAO that somebody could gain in each subnet by buying just before a removal and being paid out, if nobody else trades.

    They may already own some of the older alpha and of the shared funds, given as shares. For any one size of purchase the gain is linear in both,
    so the most is found where they own none or all of each. What shorts pay is held fixed: the chain prices it by a slow average."""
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
