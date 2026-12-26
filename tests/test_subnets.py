import random
import unittest
from fractions import Fraction

import numpy as np

from radar import payout_check, subnet_history, subnets
from radar.substrate import twox, xxh64


def network(**change):
    n = 4
    base = dict(block=1_000_000, limit=4, immunity=1000, gap=100, last_lock=100.0, last_lock_block=999_950, lock_fall=1000, min_lock=1.0,
                weight=0.0003, fresh_from=500_000, netuid=np.arange(1, n + 1), name=list("abcd"), tao=np.array([1000.0, 2000, 3000, 500]),
                alpha=np.array([100_000.0, 100_000, 100_000, 100_000]), held=np.array([200_000.0, 50_000, 100_000, 10_000]),
                basket=np.zeros(n), protocol=np.zeros(n), quote=np.full(n, 0.5), slow=np.array([0.01, 0.02, 0.03, 0.0]),
                born=np.array([1000.0, 2000, 600_000, 999_500]), started=np.array([2000.0, 3000, 601_000, np.nan]), halving=np.full(n, 201_600.0))
    return subnets.Network(**(base | change))


class Shorts(unittest.TestCase):
    def test_places_match_moving_each_price_by_hand(self):
        rng = np.random.default_rng(4)
        n, seen = 30, 0
        for limit in (0.01, 0.2, 1.0, 3.0):
            for lift in (True, False):
                tao = rng.uniform(100, 9000, n)
                net = network(netuid=np.arange(1, n + 1), name=["x"] * n, tao=tao, alpha=rng.uniform(1e5, 9e5, n), held=np.full(n, 1e5), basket=np.zeros(n), protocol=np.zeros(n),
                              quote=rng.uniform(0.45, 0.55, n), slow=rng.choice([0.01, 0.02, 0.05], n), born=rng.integers(1000, 3000, n).astype(float), started=np.where(rng.random(n) < 0.1, np.nan, 4000.0),
                              halving=np.full(n, 201_600.0), short_limit=limit, short_lift=lift, loans={3: {"short": [[1, 5, 9, 6]]}})
                low, blocks = subnets.shorted(net), 5000
                self.assertTrue((low <= net.price).all())
                for i, now, then in subnets.fallen(net, blocks):
                    price = net.price.copy()
                    price[i] = low[i]
                    line = subnets.queue(net, net.block + blocks, subnets.ahead(net, blocks, price)).tolist()
                    self.assertEqual(line.index(i) + 1, then)
                    self.assertEqual(subnets.queue(net, net.block + blocks, subnets.ahead(net, blocks)).tolist().index(i) + 1, now)
                    need = subnets.short_limit_for_last(net, i, blocks)
                    if 0 < need < np.inf:
                        seen += 1
                        for change, last in ((1.001, True), (0.999, False)):
                            slow = subnets.ahead(net, blocks, np.where(np.arange(n) == i, subnets.shorted(net, need * change), net.price))
                            others = [j for j in line if j != i and not np.isnan(net.started[j])]
                            self.assertEqual(slow[i] <= slow[others].min(), last)
        self.assertGreater(seen, 60)


class Hashes(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual(xxh64(b""), 0xEF46DB3751D8E999)
        self.assertEqual(twox(b"System", 128).hex(), "26aa394eea5630e07c48ae0c9558cef7")
        self.assertEqual(twox(b"Account", 128).hex(), "b99d880ec681799c0cf30e8886371da9")


class Rules(unittest.TestCase):
    def test_slow_price_matches_block_by_block(self):
        net = network(started=np.array([999_000.0, 3000, 601_000, np.nan]))
        slow, price = net.slow.copy(), np.minimum(net.price, 1)
        for b in range(1, 5001):
            age = net.block + b - net.started
            step = np.where(np.isnan(age), 0, net.weight * age / (age + net.halving))
            slow = (1 - step) * slow + step * price
        np.testing.assert_allclose(subnets.ahead(net, 5000), slow, rtol=1e-5)
        self.assertEqual(slow[3], 0)

    def test_queue_skips_the_protected_and_breaks_ties_by_age(self):
        net = network()
        self.assertEqual(list(subnets.queue(net)), [0, 1, 2])
        self.assertEqual(list(subnets.queue(net, net.block + 500)), [3, 0, 1, 2])
        self.assertEqual(list(subnets.queue(network(slow=np.array([0.02, 0.02, 0.01, 0])))), [2, 0, 1])

    def test_a_sale_keeps_the_pool_rule(self):
        for quote in (0.5, 0.4):
            net = network(quote=np.full(4, quote))
            sold, got = subnets.sale(net, 1, net.price[1] / 3)
            tao, alpha = net.tao[1] - got, net.alpha[1] + sold
            self.assertAlmostEqual((1 - quote) / quote * tao / alpha, net.price[1] / 3)
            self.assertAlmostEqual(alpha ** (1 - quote) * tao ** quote, net.alpha[1] ** (1 - quote) * net.tao[1] ** quote, places=5)
        self.assertEqual(subnets.sale(net, 1, 1.0), (0.0, 0.0))

    def test_the_needed_sale_just_reaches_the_line(self):
        net = network(immunity=10_000)
        price, sold, got = subnets.needed(net, 1, 5000)
        self.assertTrue(0 < got < net.tao[1])
        held = net.price.copy()
        held[1] = price
        after = subnets.ahead(net, 5000, held)
        self.assertAlmostEqual(after[1], after[0])
        self.assertEqual(subnets.needed(net, 0, 5000)[2], 0)

    def test_what_cannot_be_reached_is_infinite(self):
        net = network(slow=np.array([0.0001, 0.02, 0.03, 0.0]), tao=np.array([10.0, 2000, 3000, 500]))
        self.assertEqual(subnets.needed(net, 2, 10)[2], np.inf)
        self.assertEqual(subnets.needed(net, 3, 10)[2], np.inf)

    def test_a_push_keeps_the_pool_rule(self):
        for quote in (0.5, 0.4):
            net = network(quote=np.full(4, quote))
            for tao in (300.0, -300.0):
                price = subnets.pushed(net, 1, tao)
                alpha = (1 - quote) / quote * (net.tao[1] + tao) / price
                self.assertAlmostEqual(alpha ** (1 - quote) * (net.tao[1] + tao) ** quote, net.alpha[1] ** (1 - quote) * net.tao[1] ** quote, places=5)
            self.assertAlmostEqual(subnets.sale(net, 1, subnets.pushed(net, 1, -300.0))[1], 300)

    def test_selling_and_buying_reach_exactly_the_places_they_promise(self):
        net = network(immunity=10_000)
        got = subnets.needed(net, 1, 5000)[2]
        self.assertEqual(subnets.place(net, 1, -got * 1.001, 5000), (1, 1))
        self.assertEqual(subnets.place(net, 1, -got * 0.999, 5000), (2, 0))
        for others in (1, 2):
            tao = subnets.climb(net, 0, others, 5000)
            self.assertGreater(tao, 0)
            self.assertEqual([subnets.place(net, 0, tao * x, 5000)[0] for x in (0.999, 1.001)], [others, others + 1])
        self.assertEqual(subnets.climb(net, 1, 1, 5000), 0)
        self.assertEqual(subnets.climb(net, 0, 3, 5000), np.inf)
        self.assertEqual(subnets.climb(net, 3, 1, 5000), np.inf)
        self.assertEqual(subnets.climb(network(slow=np.array([0.0001, 0.9, 0.9, 0])), 0, 1, 10), np.inf)

    def test_payout_counts_the_pool_only_for_newer_subnets(self):
        got = subnets.payout(network())
        self.assertAlmostEqual(got[0], 1000 / 200_000)
        self.assertAlmostEqual(got[2], 3000 / 200_000)
        self.assertEqual(subnets.payout(network(held=np.array([0.0, 1, 1, 1])))[0], 0)

    def test_the_shared_funds_are_sold_before_holders_are_paid(self):
        got = subnets.payout(network(basket=np.array([25_000.0, 0, 25_000, 10_000])))
        self.assertAlmostEqual(got[0], 1000 * 0.8 / 175_000)
        self.assertAlmostEqual(got[2], 3000 * 0.8 / (75_000 + 125_000))
        self.assertEqual(got[3], 0)  # nobody but the funds holds any

    def test_a_rush_for_the_exit_stops_where_staying_pays_as_well(self):
        net = network()
        self.assertAlmostEqual(subnets.rush(net, 0), (200_000 - 100_000) / 2 / 200_000)  # (held - pool) / 2 when the pool weighs both sides equally
        self.assertEqual(subnets.rush(net, 1), 0)  # fewer tokens held than in the pool: staying already pays more
        self.assertEqual(subnets.rush(net, 2), 1)  # a newer subnet
        self.assertEqual(subnets.rush(network(held=np.array([0.0, 1, 1, 1])), 0), 0)

    def test_a_rush_can_make_its_own_fear_come_true(self):
        net = network(protocol=np.array([0.0, 0, 0, 0]), slow=np.array([0.01, 0.012, 0.03, 0.0]), born=np.array([1000.0, 2000, 600_000, 1_400_000]))
        week = 7 * subnets.DAY
        got = subnets.feared(net, week)
        for i in range(3):
            stop = subnets.rush(net, i) * net.held[i]
            out = net.tao[i] * (1 - net.alpha[i] / (net.alpha[i] + stop))
            rank = subnets.place(net, i, 0, week)[0]
            self.assertEqual(got[i], rank > 1 and subnets.place(net, i, -out, week)[0] == 1)
        self.assertTrue(got.any())

    def test_nobody_in_a_newer_subnet_gains_by_staying(self):
        rng = random.Random(5)
        amount = lambda low, high: Fraction(rng.randint(low, high), rng.randint(1, 50))
        for _ in range(5000):
            tao, pool, held, funds, protocol = amount(1, 9999), amount(1, 9999), amount(1, 9999), rng.choice((0, amount(0, 999))), rng.choice((0, amount(0, 999)))
            sold = held * Fraction(rng.randint(0, 999), 1000)
            stay = lambda s: tao * pool / (pool + s + funds) / (held - s + protocol + pool + s + funds)
            self.assertGreater(tao * pool / (pool + sold) ** 2, stay(sold))
            self.assertGreaterEqual(stay(sold), stay(held * Fraction(999, 1000)))  # and those who sell later only make staying worse
            stake = (held - sold) * Fraction(rng.randint(1, 20), 20)  # one holder selling a stake of any size at once
            each, last = tao * pool / ((pool + sold) * (pool + sold + stake)), stake == held - sold and not funds and not protocol
            (self.assertEqual if last else self.assertGreater)(each, stay(sold))
            out, left = tao * sold / (pool + sold), tao * pool / (pool + sold) / (held + pool) * (held - sold)
            self.assertEqual(out + left, tao * held / (held + pool))  # with no funds or protocol tokens, holders together get the same

    def test_the_stopping_point_is_the_only_one(self):
        rng = random.Random(6)
        for _ in range(300):
            net = network(tao=np.full(4, rng.uniform(1, 1e5)), alpha=np.full(4, rng.uniform(1e3, 1e6)), held=np.full(4, rng.uniform(1e3, 3e6)), basket=np.full(4, rng.uniform(0, 900)),
                          protocol=np.full(4, rng.uniform(0, 1e5)), quote=np.full(4, rng.uniform(0.4, 0.6)))
            free, power, stop = net.held[0] - net.basket[0], 1 / net.quote[0], subnets.rush(net, 0)
            for share in np.linspace(0, 0.999, 60):
                more = net.price[0] * (net.alpha[0] / (net.alpha[0] + share * free)) ** power > subnets.payout(net, share * free)[0]
                if abs(share - stop) > 1e-6:
                    self.assertEqual(more, share < stop)

    def test_when_a_rush_starts_and_never_stops_at_any_weights(self):
        rng, seen = random.Random(7), set()
        for _ in range(500):
            net = network(tao=np.full(4, 1000.0), alpha=np.full(4, rng.uniform(1e3, 1e6)), held=np.full(4, rng.uniform(1e3, 3e6)), basket=np.full(4, rng.choice((0, rng.uniform(0, 900)))),
                          protocol=np.full(4, rng.choice((0, rng.uniform(0, 1e5)))), quote=np.full(4, rng.uniform(0.3, 0.7)))
            pool, funds, held, chain, r = net.alpha[0], net.basket[0], net.held[0] - net.basket[0], net.protocol[0], (1 - net.quote[0]) / net.quote[0]
            never = r * (1 + funds / (pool + held)) ** r * (1 + (chain + funds) / (pool + held))
            starts = r * (1 + funds / pool) ** r * (held + chain) / pool
            if abs(never - 1) > 1e-6:
                self.assertEqual(subnets.rush(net, 2) == 1, never > 1)
            if abs(starts - 1) > 1e-6:
                self.assertEqual(subnets.rush(net, 0) > 0, starts > 1)
            seen |= {("never", never > 1), ("starts", starts > 1)}
        self.assertEqual(len(seen), 4)

    def test_payout_known_before_subnet_57_was_removed(self):
        early = {"tao": 1107842496834, "alpha": 587525239745329, "protocol": 70615680938887, "born": 8057320, "newer": 8334450, "quote": 0.5, "more": [0, 0, 0]}
        paid = 0.0015537519679697967  # what every holder but the owner got for one alpha
        self.assertLess(abs(payout_check.ahead(early, 54473.580450515, 636367.108123703) / paid - 1), 1e-5)

    def test_registration_price_and_soonest_removal(self):
        self.assertAlmostEqual(subnets.lock_cost(network(), 450), 150)
        self.assertEqual(subnets.lock_cost(network(), 10**6), 1)
        self.assertEqual(subnets.soonest(network()), 50)
        self.assertEqual(subnets.soonest(network(limit=6)), 250)


class Past(unittest.TestCase):
    def test_ranking(self):
        blank = lambda: [0] * (subnet_history.TOP + 1)
        s = {k: blank() for k in ("born", "slow")} | {"immunity": 100}
        for n, born, slow in ((1, 10, 5), (2, 20, 3), (3, 950, 1), (4, 5, 3)):
            s["born"][n], s["slow"][n] = born, slow
        self.assertEqual(subnet_history.ranking(s, 1000), [4, 2, 1])
        self.assertEqual(subnet_history.ranking(s, 1050), [3, 4, 2, 1])


if __name__ == "__main__":
    unittest.main()


class Reward(unittest.TestCase):
    def test_halves_when_half_of_what_is_left_has_been_issued(self):
        self.assertEqual([subnets.reward(x) for x in (0, 10.4e6, 10.6e6, 15.7e6, 15.8e6)], [1, 1, 0.5, 0.5, 0.25])


class Cheapest(unittest.TestCase):
    def test_matches_trying_every_plan(self):
        import itertools
        net = network()
        net.gap, net.lock_fall, net.min_lock, net.last_lock, net.last_lock_block = 2700, 7200, 1.0, 40.0, net.block - 900
        for days in (1.5, 2.5):
            total, when = subnets.cheapest(net, 3, np.array([days]))[0]
            low = np.inf
            for w in itertools.product(range(0, int(days * 8) + 1), repeat=3):
                if sum(w) > days * 8 or w[0] < 2 or min(w[1:]) < 3:
                    continue
                last, spent = 40.0, 0.0
                for j, g in enumerate(w):
                    last = max(2 * last - last * (g + (j == 0)) / 8, 1.0)
                    spent += last
                low = min(low, spent)
            self.assertAlmostEqual(total, low, delta=low * 0.01)
            self.assertLessEqual(when[-1], days)

    def test_too_soon_is_refused(self):
        net = network()
        net.gap, net.lock_fall, net.min_lock, net.last_lock, net.last_lock_block = 2700, 7200, 1.0, 40.0, net.block - 900
        self.assertIsNone(subnets.cheapest(net, 3, np.array([0.5]))[0])
