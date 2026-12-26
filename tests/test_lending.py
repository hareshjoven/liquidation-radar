import random
import unittest
from dataclasses import replace
from fractions import Fraction as F

import numpy as np

from radar import lending, payout_rules, subnets
from tests.test_subnets import network


def by_hand(tao, shares, longs):
    """The chain's own order of work: the riskiest long leaves while it took more than its share, then everybody left gets the same."""
    longs = sorted(longs, key=lambda x: -F(x[0]) / F(x[1]))
    while longs:
        each = (tao + sum(F(x[0]) for x in longs)) / (shares + sum(F(x[1]) for x in longs))
        if each * F(longs[0][1]) >= F(longs[0][0]):
            return each, longs
        longs = longs[1:]
    return tao / shares, []


def one(tao, alpha, held, loans, born=0, basket=0, protocol=0):
    net = network()
    n = net.count
    full = lambda v: np.full(n, float(v))
    net = replace(net, tao=full(tao), alpha=full(alpha), held=full(held), basket=full(basket), protocol=full(protocol), quote=full(0.5), born=full(born), fresh_from=10)
    return lending.attach(net, {int(net.netuid[0]): {"short": [], "long": [], "price": None, "depth": None} | loans})


class Lending(unittest.TestCase):
    def test_the_example_in_the_chain_s_documentation(self):
        # 900 TAO left in the pool, 10,000 alpha counted, and one long that took 100 TAO and locked 2,000 alpha.
        old = subnets.payout(one(900, 5, 10_000, {"long": [[100, 0, 2000]]}))
        self.assertAlmostEqual(old[0], 1000 / 12_000, places=12)
        self.assertAlmostEqual(old[1], 900 / 10_000, places=12)
        new = subnets.payout(one(900, 4000, 6000, {"long": [[100, 500, 2000]]}, born=11))
        self.assertAlmostEqual(new[0], 1000 / 12_500, places=12)

    def test_a_short_pays_back_what_it_took_and_buys_its_alpha(self):
        row = {"short": [[100, 45, 135, 50]], "long": [], "price": 0.5, "depth": 1000}
        self.assertAlmostEqual(lending.due(row, 9, 9), 50 + 100 * 0.5 * 1000 / 900)
        self.assertEqual(lending.due(row | {"depth": 100}, 9, 9), 45 + 135 + 50)  # more alpha than the pool holds: all it has
        self.assertAlmostEqual(lending.due(row | {"price": None, "depth": None}, 0.25, 200), 50 + 100 * 0.25 * 2)
        self.assertEqual(lending.due({"short": [[100, 1, 2, 3]] * 2, "price": 1, "depth": 1000}, 1, 1), 12)

    def test_longs_drop_out_in_the_chain_s_order(self):
        rng, gone = random.Random(3), 0
        for _ in range(400):
            tao, held = rng.randint(10, 10_000), rng.randint(10, 10_000)
            longs = [[rng.randint(1, 4000), rng.randint(0, 50), rng.randint(1, 4000)] for _ in range(rng.randint(1, 6))]
            want, left = by_hand(F(tao), F(held), [(x[0], x[2]) for x in longs])
            net = one(tao, 7, held, {"long": longs})
            self.assertAlmostEqual(subnets.payout(net)[0] / float(want), 1, places=12)
            self.assertEqual(want * held + sum(want * F(a) - F(t) for t, a in left), tao)  # holders and longs share out exactly what the pool has
            many = subnets.payout(net, np.outer([0, 0.1, 0.5], net.held))
            for k, part in enumerate((0, 0.1, 0.5)):
                self.assertAlmostEqual(many[k, 0], subnets.payout(net, part * net.held)[0], places=12)
            gone += len(longs) - len(left)
        self.assertGreater(gone, 300)

    def test_nothing_is_paid_where_nobody_holds(self):
        self.assertEqual(subnets.payout(one(900, 5, 0, {"long": [[100, 0, 2000]], "short": [[1, 1, 1, 1]]}))[0], 0)

    def test_undoing_late_buying_still_leaves_nothing_to_gain(self):
        rng, seen = np.random.default_rng(9), 0
        for _ in range(25):
            loans = {"long": [[float(rng.uniform(1, 300)), float(rng.uniform(1, 300)), float(rng.uniform(1, 9e3))] for _ in range(3)],
                     "short": [[float(rng.uniform(1, 200)), 50.0, 150.0, 50.0]]}
            net = one(rng.uniform(100, 5000), rng.uniform(1e3, 1e5), rng.uniform(1e4, 1e5), loans, basket=rng.uniform(0, 9e3), protocol=rng.uniform(0, 1e4))
            for old, funds in ((0, 0), (1, 0), (0, 1), (0.5, 0.5)):
                self.assertLess((payout_rules.late(net, payout_rules.undo, old, funds) / net.tao)[0], 1e-9)
            seen += payout_rules.late(net)[0] > 1e-6
        self.assertGreater(seen, 3)

    def test_shorts_alone_never_push_a_price_below_the_bound(self):
        """Plays the chain's own open in exact fractions: lift alpha and its share of the TAO, sell the alpha back, then check the limit."""
        close = 0
        for seed in range(3000):
            rng = random.Random(seed)
            start, alpha, limit = F(rng.randint(50, 10**6)), F(rng.randint(50, 10**7)), F(rng.choice([1, 5, 20, 50, 100, 300]), 100)
            tao, counted, shorts, size = start, F(0), [], rng.choice([40, 400, 4000])
            for _ in range(rng.randint(1, 60)):
                q = alpha * F(rng.randint(1, size), 10_000)
                slow = tao / alpha * F(rng.choice([100, rng.randint(50, 130)]), 100)
                lift = q * tao / alpha
                sold = (tao - lift) * q / alpha
                after = tao - lift - sold
                if counted + max(sold, q * slow) + lift <= limit * min(tao, after):
                    counted, tao = counted + max(sold, q * slow) + lift, after
                    shorts.append([q, sold, 3 * sold, lift])
            self.assertGreaterEqual(tao * (1 + limit), start)
            close += tao * (1 + limit) < start * F(102, 100)
            net = replace(one(tao, alpha, 1, {"short": [[float(v) for v in x] for x in shorts]}), short_limit=float(limit))
            self.assertAlmostEqual(subnets.shorted(net)[0] / float(start / alpha / (1 + limit)), 1, places=9)
            if shorts:  # settled at the price they left behind: many small ones owe less than they took, but as one they never do
                q, took = sum(x[0] for x in shorts), sum(x[1] for x in shorts)
                self.assertGreaterEqual(q * tao / (alpha - q) if q < alpha else took, took)
        self.assertGreater(close, 300)

    def test_what_splitting_a_short_is_worth(self):
        for limit, want in ((0.01, 0.000025), (0.2, 0.0074), (1, 0.0767)):
            tao, alpha, taken, owed, n = 1.0, 1.0, 0.0, 0.0, 20_000
            step, q = 1 - (1 + limit) ** (-0.5 / n), 0.0
            for _ in range(n):
                sold = tao * (1 - step) * step
                tao, taken, q = tao * (1 - step) ** 2, taken + sold, q + step
            self.assertAlmostEqual(tao, 1 / (1 + limit), places=9)
            owed = lending.due({"short": [[step, 1, 1, 0]] * n, "price": tao, "depth": 1.0}, 0, 0)
            self.assertAlmostEqual(taken - owed, (1 - tao - tao * np.log(1 + limit)) / 2, places=5)
            self.assertAlmostEqual(taken - owed, want, delta=want * 0.03)
            whole = lending.due({"short": [[q, 1, 1, 0]], "price": tao, "depth": 1.0}, 0, 0)
            self.assertGreater(whole, taken)
            if limit == 0.2:
                self.assertAlmostEqual(whole / owed, 1.100, places=3)

    def test_the_stored_records_are_read_by_position(self):
        n, who = (300).to_bytes(2, "little").hex(), "ab" * 48
        whole = lambda *v: b"".join(int(x * 1e9).to_bytes(8, "little") for x in v)
        short = whole(3, 1.5, 4.5) + bytes(lending.LIFT - 24) + whole(1.25)
        k = lending.KEYS
        rows = [[k["short"][0] + n + who, "0x" + (short + b"\0").hex()], [k["long"][1] + n + who, "0x" + (whole(7, 8, 9) + bytes(100)).hex()],
                [k["price"] + n, "0x" + (2**63).to_bytes(16, "little").hex()], [k["depth"] + n, "0x" + whole(12).hex()], [k["price"] + "0100", "0x" + bytes(16).hex()], [k["short"][0] + "0200" + who, None]]
        self.assertEqual(lending.decode(rows), {300: {"short": [[3, 1.5, 4.5, 1.25]], "long": [[7, 8, 9]], "price": 0.5, "depth": 12}})
        with self.assertRaises(ValueError):
            lending.decode([[rows[0][0], "0x" + (short + bytes(3)).hex()]])


if __name__ == "__main__":
    unittest.main()
