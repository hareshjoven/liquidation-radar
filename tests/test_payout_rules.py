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
        self.assertEqual(seen, {True, False})

    def test_undoing_late_buying_leaves_nothing_to_gain(self):
        rng, seen = random.Random(9), set()
        amount = lambda low, high: Fraction(rng.randint(low, high), rng.randint(1, 9))
        for _ in range(4000):  # one person with some old tokens, a part of the shared funds and several wallets, buying and selling in any order
            tao, start, long, funds, chain = amount(1, 300), amount(1, 300), amount(1, 300), rng.choice((0, amount(1, 300))), rng.choice((0, amount(1, 99)))
            worth = lambda tokens: tao * start / tokens
            pool, mine = start, long * rng.choice((0, 1, Fraction(rng.randint(1, 19), 20)))
            now = [mine] + [Fraction(0)] * rng.randint(0, 3)
            least = now[:]
            for _ in range(rng.randint(1, 6)):
                k, part = rng.randrange(len(now)), Fraction(rng.randint(1, 19), 20)
                move = pool * part if rng.random() < 0.55 else -now[k] * rng.choice((part, 1))
                pool, now[k] = pool - move, now[k] + move
                least[k] = min(least[k], now[k])
            late, kept = sum(now) - sum(least), sum(least)
            held = long - mine + sum(now) + chain
            if held == late:
                continue
            each, back = worth(pool + funds) / held, worth(pool + funds) - worth(pool + funds + late)
            undone = late * each > back
            paid, rest = (back, worth(pool + late + funds) / (held - late)) if undone else (late * each, each)
            sold, part = mine - kept, rng.choice((0, Fraction(1, 20), 1))
            got = tao - worth(pool) + paid + kept * rest + part * (worth(pool) - worth(pool + funds))
            before = worth(start + sold + funds) / (long + chain - sold)
            waited = tao - worth(start + sold) + kept * before + part * (worth(start + sold) - worth(start + sold + funds))
            self.assertLessEqual(got, waited)  # never better than buying nothing
            self.assertGreaterEqual(rest, before)  # and nobody else gets less for it
            self.assertGreaterEqual(worth(pool) - worth(pool + funds), worth(start + sold) - worth(start + sold + funds))
            if undone:
                self.assertEqual(rest, before)
            seen.add((undone, funds > 0, len(now) > 1))
        self.assertEqual(len(seen), 8)

    def test_two_numbers_per_holder_are_enough_to_know_who_bought_late(self):
        """They give the least held since the start of the week before, so nothing bought in the last seven days counts as held for longer."""
        draw = random.Random(9)
        for _ in range(300):
            held, day, kept, seen = [draw.randrange(5)], 0, None, []
            kept = (0, held[0], held[0])
            seen = [(0, held[0])]
            for _ in range(draw.randrange(1, 25)):
                day += draw.choice((0, 1, 1, 2, 5, 9, 20))
                now = max(0, held[-1] + draw.randrange(-3, 4))
                kept = payout_rules.lows(kept, day // 7, held[-1], now)
                held.append(now)
                seen.append((day, now))
                since = max(0, (day // 7 - 1) * 7)
                carried = [h for d, h in seen if d < since][-1:]
                self.assertEqual(min(kept[1:]), min(carried + [h for d, h in seen if d >= since]))

    def test_the_undo_rule_pays_out_what_the_pool_holds(self):
        rng = np.random.default_rng(6)
        for _ in range(200):
            net = network(tao=rng.uniform(10, 1e5, 4), alpha=rng.uniform(1e3, 1e6, 4), held=rng.uniform(1e4, 3e6, 4), basket=rng.uniform(0, 9e3, 4), protocol=np.zeros(4), quote=rng.uniform(0.3, 0.7, 4))
            recent = rng.uniform(0, 1, 4) * (net.held - net.basket)
            new, long = payout_rules.undo(net, recent)
            power = (1 - net.quote) / net.quote
            pool = net.alpha + net.basket
            left = net.tao * (net.alpha / pool) ** power
            back = left * (1 - (pool / (pool + recent)) ** power)
            undone, each = new * (1 + 1e-9) < long, subnets.payout(payout_rules.older(net))
            np.testing.assert_allclose((new * recent)[undone], back[undone])
            np.testing.assert_allclose(new[~undone], each[~undone])
            np.testing.assert_allclose(long * (net.held - net.basket - recent) + new * recent, left)

    def test_owning_older_tokens_or_shared_funds_does_not_help_either(self):
        rng, helped = np.random.default_rng(8), 0
        for _ in range(25):
            net = payout_rules.older(network(tao=rng.uniform(10, 1e5, 4), alpha=rng.uniform(1e3, 1e6, 4), held=rng.uniform(1e4, 3e6, 4), basket=rng.uniform(0, 9e3, 4),
                                             protocol=rng.uniform(0, 1e5, 4), quote=rng.uniform(0.3, 0.7, 4)))
            for old, funds in ((0, 0), (0, 1), (1, 0), (1, 1), (0.3, 0.6)):
                self.assertLess((payout_rules.late(net, payout_rules.undo, old, funds) / net.tao).max(), 1e-9)
                self.assertLess((payout_rules.late(replace(net, protocol=0 * net.protocol), payout_rules.undo, old, funds) / net.tao).max(), 1e-9)  # nor if the chain's own tokens get nothing
                helped += (payout_rules.late(net, old=old, funds=funds) > 1e-6).sum()
        self.assertGreater(helped, 0)  # under the older rule it sometimes does

    def test_no_subnet_escapes_both_problems(self):
        rng = np.random.default_rng(4)
        for _ in range(25):
            net = network(tao=rng.uniform(10, 1e5, 4), alpha=rng.uniform(1e3, 1e6, 4), held=rng.uniform(1e4, 3e6, 4), basket=rng.uniform(0, 9e3, 4), protocol=rng.uniform(0, 1e5, 4),
                          quote=rng.uniform(0.4, 0.5, 4), started=np.ones(4))
            got = payout_rules.compare(net)["rules"]
            self.assertEqual([got[k]["neither"] + got[k]["both"] for k in ("older", "newer")], [0, 0])
            self.assertEqual((got["newer"]["free"], got["newer"]["race"]), (0, 4))
            self.assertEqual((got["undo"]["free"], got["undo"]["race"]), (0, got["older"]["race"]))

    def test_the_most_a_late_buyer_can_gain(self):
        net = network(held=np.full(4, 40_000.0), fresh_from=10**12)
        x = np.linspace(0, net.alpha[0] * 0.999, 400_001)
        gain = x * net.tao[0] * net.alpha[0] / (net.alpha[0] - x) / (40_000 + x) - net.tao[0] * x / (net.alpha[0] - x)
        self.assertAlmostEqual(payout_rules.late(net)[0], gain.max(), delta=gain.max() * 1e-4)
        self.assertEqual(payout_rules.late(replace(net, fresh_from=-1)).max(), 0)


if __name__ == "__main__":
    unittest.main()
