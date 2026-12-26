"""How far each Bittensor subnet is from being removed, and what its removal would pay.

When the network is full, registering a subnet removes the one with the lowest slow price. So removal needs three things: a full
network, the lowest slow price, and no newcomer's protection. Each is computed here from the chain's own storage and rules
(RaoFoundation/subtensor: coinbase/root.rs get_network_to_prune, staking/stake_utils.rs moving_price_step_with, swap/balancer.rs).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from radar import lending
from radar.substrate import Bytes, Chain

TAO = 1e9
DAY = 7200  # blocks
PALLET = "SubtensorModule"


def fixed(x) -> float:
    return x["bits"] / 2**32 if isinstance(x, dict) else float(x)


def text(x) -> str:
    return bytes.fromhex(x[2:]).decode("utf8", "replace").strip() if x else ""


@dataclass
class Network:
    block: int
    limit: int
    immunity: int
    gap: int                # fewest blocks between two registrations
    last_lock: float        # TAO
    last_lock_block: int
    lock_fall: int          # blocks for the price to fall by one last_lock
    min_lock: float
    weight: float           # weight of today's price in the slow price, each block
    fresh_from: int         # subnets registered after this block also count the pool's own alpha at removal
    netuid: np.ndarray
    name: list[str]
    tao: np.ndarray         # TAO in the pool, which is also the pot at removal
    alpha: np.ndarray       # alpha in the pool
    held: np.ndarray        # alpha staked by its holders; burned alpha is not paid
    basket: np.ndarray      # the part of it in the validators' shared funds, which is sold before a removal pays
    protocol: np.ndarray
    quote: np.ndarray       # the pool's TAO weight
    slow: np.ndarray        # the price that decides who goes
    born: np.ndarray
    started: np.ndarray     # block of the start call, nan if it never came
    halving: np.ndarray
    dollar: float = 0.0
    dues: np.ndarray | float = 0.0             # TAO the shorts pay into the pot at a removal
    lifted: np.ndarray | float = 0.0           # alpha the longs took out of the pool, which newer subnets count back
    longs: dict = field(default_factory=dict)  # for each place in these arrays: [TAO taken out, alpha locked] of its longs, the riskiest first
    loans: dict = field(default_factory=dict)  # every open loan by subnet, as lending.decode gives it
    short_limit: float = 0.0                   # how much the shorts of one subnet may take, as a share of the TAO left in its pool
    short_days: float = 0.0                    # how long a short may stay open
    short_lift: bool = True                    # shorts borrow alpha out of the pool; otherwise the chain mints it

    @property
    def weight_log(self) -> float:
        return np.log1p(-self.weight)

    @property
    def price(self) -> np.ndarray:
        return (1 - self.quote) / self.quote * self.tao / self.alpha

    @property
    def count(self) -> int:
        return len(self.netuid)

    def protected(self, at: int | None = None) -> np.ndarray:
        return (self.block if at is None else at) < self.born + self.immunity


def reward(issued: float) -> float:
    """TAO minted each block: one at first, halved each time half of what was left of the 21 million has been issued."""
    return 0.5 ** np.floor(-np.log2(1 - issued / 21e6))


def read(chain: Chain) -> Network:
    value = lambda item: chain.value(PALLET, item)
    table = lambda item: chain.table(PALLET, item)
    default = lambda item: chain.meta.decode(chain.meta.storage[PALLET, item]["value"], Bytes(chain.meta.storage[PALLET, item]["default"]))
    added, usual = table("NetworksAdded"), default("EMAPriceHalvingBlocks")
    maps = ("SubnetTAO", "SubnetAlphaIn", "TotalAlphaStaked", "SubnetBasketLiveAlpha", "SubnetProtocolAlpha", "SubnetMovingPrice", "NetworkRegisteredAt",
            "FirstEmissionBlockNumber", "EMAPriceHalvingBlocks", "SubnetIdentitiesV3", "SubnetMechanism")
    tao, alpha, held, basket, protocol, slow, born, first, halving, who, kind, pools = chain.rows([(PALLET, m) for m in maps] + [("Swap", "SwapBalancer")], sorted(added))
    ids = sorted(n for n, on in added.items() if on and n)
    if any(kind.get(n) != 1 for n in ids):
        raise ValueError("a subnet without a market price is not covered")
    row = lambda t, scale=1.0, empty=0: np.array([t.get(n, empty) or empty for n in ids], float) / scale
    price = value("TaoUsdPrice") or {}
    return lending.attach(Network(
        block=chain.block, limit=value("SubnetLimit"), immunity=value("NetworkImmunityPeriod"), gap=value("NetworkRateLimit"),
        last_lock=value("NetworkLastLockCost") / TAO, last_lock_block=chain.value(PALLET, "LastRateLimitedBlock", bytes([2])), lock_fall=int(value("NetworkLockReductionInterval") * reward(value("TotalIssuance") / TAO)),
        min_lock=value("NetworkMinLockCost") / TAO, weight=fixed(value("SubnetMovingAlpha")), fresh_from=value("TaoInRefundDeploymentBlock"),
        netuid=np.array(ids), name=[text((who.get(n) or {}).get("subnet_name")) or f"Subnet {n}" for n in ids],
        tao=row(tao, TAO), alpha=row(alpha, TAO), held=row(held, TAO), basket=row(basket, TAO), protocol=row(protocol, TAO),
        quote=np.array([pools[n]["quote"] if n in pools else 5 * 10**17 for n in ids], float) / 1e18,
        slow=np.array([fixed(slow.get(n, 0)) for n in ids]), born=row(born),
        started=np.array([first[n] - 1 if first.get(n) else np.nan for n in ids], float), halving=row(halving, empty=usual),
        dollar=(price.get("accepted") or 0) / TAO, **lending.limits(chain)), lending.decode(lending.raw(chain)))


def queue(net: Network, at: int | None = None, slow: np.ndarray | None = None) -> np.ndarray:
    """Positions in the order they would be removed: lowest slow price first, oldest first on a tie, protected ones left out."""
    slow = net.slow if slow is None else slow
    order = np.lexsort((net.netuid, net.born, slow))
    return order[~net.protected(at)[order]]


def carry(net: Network, blocks: np.ndarray | float) -> np.ndarray:
    """Share of today's slow price that is left after some blocks. The rest follows the market price."""
    b = np.asarray(blocks, float)
    age = np.maximum(net.block - net.started, 0)
    out = np.exp(net.weight_log * (b - net.halving * np.log((age + b + net.halving) / (age + net.halving))))
    return np.where(np.isnan(net.started), 1.0, out)


def ahead(net: Network, blocks: float, price: np.ndarray | None = None) -> np.ndarray:
    """The slow price after some blocks if the market price stays put."""
    keep = carry(net, blocks)
    return keep * net.slow + (1 - keep) * np.minimum(net.price if price is None else price, 1.0)


def sale(net: Network, i: int, price: float) -> tuple[float, float]:
    """Alpha to sell to push the pool's price down to `price`, and the TAO the sellers get. Fees and new emission are left out."""
    now = net.price[i]
    if price >= now:
        return 0.0, 0.0
    if price <= 0:
        return np.inf, net.tao[i]
    power = (1 - net.quote[i]) / net.quote[i]
    grow = (now / price) ** (1 / (1 + power))
    return net.alpha[i] * (grow - 1), net.tao[i] * (1 - grow ** -power)


def needed(net: Network, i: int, blocks: float) -> tuple[float, float, float]:
    """Selling that makes subnet i the next to go after `blocks`, if every other market price stays put.

    Returns the price it must be held at, the alpha sold and the TAO taken out. Infinite when even a price of zero is too slow.
    """
    at = net.block + blocks
    if net.protected(at)[i] or np.isnan(net.started[i]):
        return 0.0, np.inf, np.inf
    slow = ahead(net, blocks)
    others = ~net.protected(at)
    others[i] = False
    line = slow[others].min()
    keep = carry(net, blocks)[i]
    price = (line - keep * net.slow[i]) / (1 - keep) if blocks else (np.inf if net.slow[i] < line else -1.0)
    if price <= 0:
        return 0.0, np.inf, np.inf
    return (float(min(price, net.price[i])), *sale(net, i, price))


def pushed(net: Network, i: int, tao: float) -> float:
    """The market price once `tao` has gone into the pool by buying, or come out of it by selling (below zero). Fees are left out."""
    return net.price[i] * (1 + tao / net.tao[i]) ** (1 / (1 - net.quote[i]))


def place(net: Network, i: int, tao: float, blocks: float) -> tuple[int, int]:
    """Subnet i's place in line after `blocks` if that trade is made now and its price holds, and which subnet is first then."""
    price = net.price.copy()
    price[i] = pushed(net, i, tao)
    line = queue(net, net.block + blocks, ahead(net, blocks, price))
    return int(np.flatnonzero(line == i)[0]) + 1, int(line[0])


def short_out(net: Network) -> np.ndarray:
    """TAO the open shorts have taken out of each pool."""
    return np.array([sum(x[1] + x[3] for x in net.loans.get(int(n), {}).get("short", [])) for n in net.netuid], float)


def shorted(net: Network, limit: float | None = None) -> np.ndarray:
    """The lowest price shorts alone can bring each subnet to, however many there are and whatever their sizes. docs/SHORT_LIMIT.md has the proof."""
    limit = net.short_limit if limit is None else limit
    left = np.minimum((1 + short_out(net) / net.tao) / (1 + limit), 1)
    return net.price * left ** (1 if net.short_lift else 1 / (1 - net.quote))


def fallen(net: Network, blocks: float, limit: float | None = None) -> list[tuple[int, int, int]]:
    """For every trading subnet in line after `blocks`: its row, its place, and its place if shorts alone hold its price as low as they can."""
    slow, low, keep = ahead(net, blocks), shorted(net, limit), carry(net, blocks)
    line, out = queue(net, net.block + blocks, slow), []
    for k, i in enumerate(line):
        if not np.isnan(net.started[i]):
            mine, rest = keep[i] * net.slow[i] + (1 - keep[i]) * min(low[i], 1), slow[line]
            tie = (rest == mine) & ((net.born[line] < net.born[i]) | (net.born[line] == net.born[i]) & (net.netuid[line] < net.netuid[i]))
            out.append((int(i), k + 1, int(((rest < mine) | tie)[line != i].sum()) + 1))
    return out


def short_limit_for_last(net: Network, i: int, blocks: float) -> float:
    """The smallest limit at which shorts alone can make subnet i the lowest of the trading subnets in line after `blocks`. Infinite if none can."""
    line = [j for j in queue(net, net.block + blocks) if j != i and not np.isnan(net.started[j])]
    if net.protected(net.block + blocks)[i] or np.isnan(net.started[i]) or not line:
        return np.inf
    keep = carry(net, blocks)[i]
    price = (ahead(net, blocks)[line].min() - keep * net.slow[i]) / (1 - keep)
    if price <= 0:
        return np.inf
    return float((1 + short_out(net)[i] / net.tao[i]) * (net.price[i] / price) ** (1 if net.short_lift else 1 - net.quote[i]) - 1) if price < net.price[i] else 0.0


def climb(net: Network, i: int, places: int, blocks: float) -> float:
    """Least buying, in TAO, that puts `places` others ahead of subnet i in line after `blocks`. Infinite if no price does."""
    others = ~net.protected(net.block + blocks)
    others[i] = False
    if np.isnan(net.started[i]) or places > others.sum():
        return np.inf
    keep = carry(net, blocks)[i]
    price = (np.sort(ahead(net, blocks)[others])[places - 1] - keep * net.slow[i]) / (1 - keep)
    return np.inf if price > 1 else float(net.tao[i] * (max(price / net.price[i], 1) ** (1 - net.quote[i]) - 1))


def payout(net: Network, sold: float | np.ndarray = 0.0) -> np.ndarray:
    """TAO paid for each alpha if the subnet were removed now, or zero where nobody holds any. The chain sells the shared funds' alpha into the pool first.

    `sold` is alpha that other holders have sold into the pool just before. Open loans are settled as the chain does it: shorts pay what they owe
    into the pot, and a long's locked alpha gets an equal share of a pot that has the TAO it took back in it, less that TAO. A long that took more
    than its share gets nothing more and counts for nothing."""
    alpha = net.alpha + net.basket + sold
    tao = net.tao * np.divide(net.alpha, alpha, out=np.ones_like(alpha), where=alpha > 0) ** ((1 - net.quote) / net.quote)
    pot, shares = tao + net.dues, net.held - net.basket - sold + net.protocol + np.where(net.born > net.fresh_from, alpha + net.lifted, 0)
    paid = np.divide(pot, shares, out=np.zeros_like(pot), where=net.held - net.basket > sold)
    for i, owed in net.longs.items():
        took, locked = np.array(owed).T
        rest = lambda x: np.append(x[::-1].cumsum()[::-1], 0)  # over the longs that are left when the riskiest have dropped out
        each = (pot[..., i, None] + rest(took)) / np.maximum(shares[..., i, None] + rest(locked), 1e-300)
        with np.errstate(over="ignore"):  # where nobody holds any, and that answer is dropped below
            fine = np.concatenate([each[..., :-1] * locked >= took, np.ones_like(each[..., :1], bool)], -1).argmax(-1)
        paid[..., i] = np.where(paid[..., i] > 0, np.take_along_axis(each, fine[..., None], -1)[..., 0], 0)
    return paid


def rush(net: Network, i: int) -> float:
    """If a removal were certain: the share of the holders' alpha that would be sold before staying for the payout pays as well. 1 if it never does.

    What the next alpha brings, divided by the payout, only falls as more is sold, so there is at most one such point."""
    free, power = net.held[i] - net.basket[i], (1 - net.quote[i]) / net.quote[i]
    leave = lambda x: net.price[i] * (net.alpha[i] / (net.alpha[i] + x)) ** (1 + power) > payout(net, x)[i]
    if free <= 0 or not leave(0.0):
        return 0.0
    low, high = 0.0, 1 - 1e-9
    if leave(high * free):
        return 1.0
    for _ in range(50):
        half = (low + high) / 2
        low, high = (half, high) if leave(half * free) else (low, half)
    return low


def feared(net: Network, blocks: float) -> np.ndarray:
    """Subnets whose own rush for the exit would make them the next to go after `blocks`, if its price holds."""
    out, safe, slow = np.zeros(net.count, bool), net.protected(net.block + blocks), ahead(net, blocks)
    for i in np.flatnonzero(~safe & ~np.isnan(net.started)):
        others = ~safe & (np.arange(net.count) != i)
        if others.any() and slow[i] >= slow[others].min():
            sold = rush(net, i) * (net.held[i] - net.basket[i])
            out[i] = net.price[i] * (net.alpha[i] / (net.alpha[i] + sold)) ** (1 / net.quote[i]) < needed(net, i, blocks)[0]
    return out


def lock_cost(net: Network, blocks: float) -> float:
    """What registering costs some blocks from now if nobody registers first."""
    passed = net.block + blocks - net.last_lock_block
    return max(2 * net.last_lock - net.last_lock / net.lock_fall * passed, net.min_lock)


def soonest(net: Network) -> int:
    """Fewest blocks until a removal can happen: every free place filled as fast as the rules allow, then one more."""
    places = max(net.limit - net.count, 0)
    return int(max(net.last_lock_block + net.gap - net.block, 0) + places * net.gap)


STEP = 900  # blocks, an eighth of a day


def cheapest(net: Network, count: int, days: np.ndarray) -> list[tuple[float, list[float]] | None]:
    """Least TAO that `count` registrations cost if the last one must land within each number of days and nobody else registers.

    Each registration doubles the price, which then falls in a straight line, so waiting is worth money. Works backwards over the price
    level and the time left. Returns the cost of the best plan and its days, or None if the rules don't allow it that fast.
    """
    least, longest = -(-net.gap // STEP), -(-2 * net.lock_fall // STEP)
    steps = int(max(days) * DAY // STEP)
    level = np.linspace(np.log(net.min_lock), np.log(max(net.last_lock, net.min_lock)) + count * np.log(2) + 0.1, 400)
    price = lambda last, passed: np.maximum(2 * last - last * passed / net.lock_fall, net.min_lock)
    best = np.zeros((1, steps + 1, len(level)))
    gaps = np.arange(least, longest + 1)
    cost = price(np.exp(level)[None], gaps[:, None] * STEP)
    for _ in range(count - 1):
        now = np.full((steps + 1, len(level)), np.inf)
        at = np.clip((np.log(cost) - level[0]) / (level[1] - level[0]), 0, len(level) - 1.001)
        low = at.astype(int)
        for g, c, k, w in zip(gaps, cost, low, at - low):
            if g > steps:
                break
            rest = best[-1][:steps + 1 - g]
            with np.errstate(invalid="ignore"):
                now[g:] = np.fmin(now[g:], c + rest[:, k] * (1 - w) + rest[:, k + 1] * w)
        best = np.concatenate([best, now[None]])

    def plan(limit: int):
        last, passed, t, total, when = net.last_lock, net.block - net.last_lock_block, 0, 0.0, []
        for k in range(count - 1, -1, -1):
            waits = np.arange(max(0, -(-(net.gap - passed) // STEP)), limit - t + 1)
            if not len(waits):
                return None
            c = price(last, passed + waits * STEP)
            then = np.array([np.interp(np.log(x), level, best[k][limit - t - w]) for x, w in zip(c, waits)])
            j = int(np.argmin(c + then))
            if not np.isfinite(c[j] + then[j]):
                return None
            t, last, passed, total = t + int(waits[j]), float(c[j]), 0, total + float(c[j])
            when.append(t * STEP / DAY)
        return total, when

    return [plan(int(d * DAY // STEP)) for d in days]
