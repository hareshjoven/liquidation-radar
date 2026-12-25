import random
import unittest
from dataclasses import replace
from fractions import Fraction

import numpy as np

from radar import payout_rules, subnets
from tests.test_subnets import network


class Rules(unittest.TestCase):
    def test_the_proof_in_exact_fractions(self):
        rng, seen = random.Random(3), set()
        amount = lambda low, high: Fraction(rng.randint(low, high), rng.randint(1, 40))
        for _ in range(5000):
            before, pool, others = amount(1, 9999), amount(1, 9999), amount(0, 9999)
            x = pool * Fraction(rng.randint(1, 999), 1000)
            tao, left, held = before * pool / (pool - x), pool - x, others + x
            cost, price, together = tao - before, tao / left, tao / (left + held)
            self.assertEqual(together * held, tao - tao * left / (left + held))  # what everybody would get by selling together
            self.assertLess(together, price)
            self.assertLessEqual(x * together, cost)
            self.assertEqual(x * together == cost, others == 0)  # no rule can pay more and stay safe from somebody who bought everything
            mine = others * Fraction(rng.randint(0, 1000), 1000)
            self.assertLessEqual((mine + x) * together - cost, mine * before / (pool + others))
            self.assertEqual(x * tao / held > cost, held < pool)  # the older rule hands out free money while fewer tokens are outside than the pool held
            seen.add(held < pool)
            if others:
                rest = (tao - x * together) / others  # with a memory: what those who held for long share
                self.assertGreaterEqual(rest, tao / held)
                self.assertLessEqual(mine * rest + x * together - cost, mine * before / others)
        self.assertEqual(seen, {True, False})

    def test_no_subnet_escapes_both_problems(self):
        rng = np.random.default_rng(4)
        for _ in range(25):
            net = network(tao=rng.uniform(10, 1e5, 4), alpha=rng.uniform(1e3, 1e6, 4), held=rng.uniform(1e4, 3e6, 4), basket=rng.uniform(0, 9e3, 4), protocol=rng.uniform(0, 1e5, 4),
                          quote=rng.uniform(0.4, 0.5, 4), started=np.ones(4))
            got = payout_rules.compare(net)["rules"]
            self.assertEqual([got[k]["neither"] + got[k]["both"] for k in ("older", "newer")], [0, 0])
            self.assertEqual((got["newer"]["free"], got["newer"]["race"]), (0, 4))
            self.assertEqual((got["memory"]["free"], got["memory"]["race"]), (0, got["older"]["race"]))

    def test_the_most_a_late_buyer_can_gain(self):
        net = network(held=np.full(4, 40_000.0), fresh_from=10**12)
        x = np.linspace(0, net.alpha[0] * 0.999, 400_001)
        gain = x * net.tao[0] * net.alpha[0] / (net.alpha[0] - x) / (40_000 + x) - net.tao[0] * x / (net.alpha[0] - x)
        self.assertAlmostEqual(payout_rules.late(net)[0], gain.max(), delta=gain.max() * 1e-4)
        self.assertEqual(payout_rules.late(replace(net, fresh_from=-1)).max(), 0)


if __name__ == "__main__":
    unittest.main()
