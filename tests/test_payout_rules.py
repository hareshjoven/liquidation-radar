import itertools
import random
import unittest
from dataclasses import replace
from decimal import Decimal, localcontext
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

    def test_the_whole_proposal_with_loans_and_other_late_buyers(self):
        """One trader against everybody else: older holders, other recent buyers, owners of the shared funds, and loans of both kinds opened by others."""
        with localcontext(prec=90):
            self.play(Fraction, (1, 1, 2, 3), 0, 4000)
            self.play(Decimal, [Decimal(x) for x in ("0.2", "0.5", "0.98", "1.02", "1.7")], Decimal("1e-80"), 1500)  # pool weights whose powers are not fractions

    def play(self, number, powers, near, times):
        rng, seen = random.Random(21), set()
        amount = lambda low, high: number(rng.randint(low, high)) / rng.randint(1, 9)
        for _ in range(times):
            tao, start, power = amount(1, 300), amount(1, 300), rng.choice(powers)
            worth = lambda tokens: tao * (start / tokens) ** power
            funds, dues, old, new = (rng.choice((0, amount(1, top))) for top in (300, 60, 300, 90))
            longs, late = ([(amount(1, 60), amount(1, 200)) for _ in range(rng.randint(0, 2))] for _ in range(2))
            mine = rng.choice((0, amount(1, 300)))
            kept = mine * rng.choice((0, 1, number(rng.randint(1, 19)) / 20))
            sold, x = mine - kept, (start + mine - kept) * rng.randint(1, 19) / 20
            ends = []
            for bought in (0, x):
                pool = start + sold - bought + funds
                recent, older = payout_rules.split(worth(pool), lambda n: worth(pool) - worth(pool + n), dues, old + kept, new + bought, longs, late)
                owed = [older * a - t for t, a in longs] + [recent * a - t for t, a in late]
                ends.append((older * old, recent * new, worth(start + sold - bought) - worth(pool), *(max(0, o) for o in owed), recent * bought + older * kept + tao - worth(start + sold - bought)))
                out = sum(ends[-1])
                self.assertLessEqual(out, tao + dues + near)
                if old + kept:
                    self.assertGreaterEqual(out, tao + dues - near)  # all of it is shared out, and never more
                self.assertLessEqual(recent, older + near if old + kept or any(o > 0 for o in owed[:len(longs)]) else recent)
            for was, now in zip(ends[0][:-1], ends[1][:-1]):
                self.assertGreaterEqual(now, was - near)  # nobody else gets less
            self.assertLessEqual(ends[1][-1], ends[0][-1] + near)  # so the trader can't get more
            seen.add((old + kept > 0, new > 0, bool(longs), bool(late), funds > 0))
        self.assertEqual(len(seen), 32)

    def test_no_safe_rule_is_kinder_to_recent_buyers(self):
        """Pay recent alpha a little more than ours does, and either a buyer who owns the shared funds or a holder who moves tokens to a new wallet gains."""
        rng, seen = random.Random(5), set()
        amount = lambda low, high: Fraction(rng.randint(low, high), rng.randint(1, 9))
        for _ in range(2000):
            tao, pool, funds, older, new = amount(1, 300), amount(1, 300), rng.choice((0, amount(1, 300))), amount(1, 300), amount(1, 300)
            worth = lambda tokens: tao * pool / tokens
            left, back = worth(pool + funds), worth(pool + funds) - worth(pool + funds + new)
            more = payout_rules.split(left, lambda x: back, 0, older, new)[0] * Fraction(1001, 1000)
            bought = more * new - (worth(pool) - worth(pool + new)) + (worth(pool) - left) - (worth(pool + new) - worth(pool + funds + new))
            moved = more * new - left * new / (older + new)
            self.assertGreater(max(bought, moved), 0)
            seen.add((bought > 0, moved > 0))
        self.assertGreaterEqual(len(seen), 2)

    def test_the_split_is_the_one_the_table_uses(self):
        rng = np.random.default_rng(2)
        for _ in range(100):
            net = network(tao=rng.uniform(10, 1e5, 4), alpha=rng.uniform(1e3, 1e6, 4), held=rng.uniform(1e4, 3e6, 4), basket=rng.uniform(0, 9e3, 4), protocol=rng.uniform(0, 1e5, 4), quote=rng.uniform(0.3, 0.7, 4))
            new = rng.uniform(0, 0.99, 4) * (net.held - net.basket)
            recent, long = payout_rules.undo(net, new)
            for i in range(4):
                left, power, pool = payout_rules.funded(net)[i], (1 - net.quote[i]) / net.quote[i], net.alpha[i] + net.basket[i]
                got = payout_rules.split(left, lambda x: left * (1 - (pool / (pool + x)) ** power), 0, net.held[i] - net.basket[i] - new[i] + net.protocol[i], new[i])
                np.testing.assert_allclose(got, (recent[i], long[i]))

    def test_one_small_record_per_holder_is_enough_to_know_who_bought_late(self):
        """Nothing held for less than the span counts as held for long, everything held for two spans does, and one purchase waits exactly one."""
        draw, span, written = random.Random(9), 10, 0
        for _ in range(3000):
            held, now, kept, seen = draw.randrange(5), 100, None, []
            seen.append((0, held))
            for _ in range(draw.randrange(1, 25)):
                now += draw.choice((0, 1, 1, 2, 5, 9, 10, 11, 20, 45))
                after = max(0, held + draw.randrange(-3, 4))
                was, kept = kept, payout_rules.touch(kept, now, held, after, span)
                if was is None and after <= held:
                    self.assertIsNone(kept)  # selling from a quiet row stores nothing
                held = after
                seen.append((now, held))
                for later in (0, 1, 9, 10, 25):
                    state = payout_rules.settle(kept, now + later, held, span)
                    long = held if state is None else state[1]
                    least = lambda back: min([h for t, h in seen if t <= now + later - back][-1:] + [h for t, h in seen if t > now + later - back])
                    self.assertLessEqual(long, least(span))
                    self.assertGreaterEqual(long, least(2 * span))
                    written += long < held
            one = payout_rules.touch(None, 500, held, held + 7, span)
            self.assertEqual([payout_rules.settle(one, 500 + t, held + 7, span) for t in (9, 10)], [(500, held, held + 7), None])
        self.assertGreater(written, 1000)

    def test_age_goes_with_stake_that_moves(self):
        """Several rows trade and send stake to each other. Each really holds lots with dates, and gives up the newest first."""
        draw, span, moved, late = random.Random(12), 10, 0, 0
        for _ in range(4000):
            now, lots, kept = 100, [[[0, draw.randrange(9)]] for _ in range(3)], [None] * 3
            held = lambda i: sum(n for _, n in lots[i])

            def take(i, n):
                out = []
                for lot in sorted(lots[i], reverse=True):
                    part = min(n, lot[1])
                    n, lot[1] = n - part, lot[1] - part
                    out.append([lot[0], part])
                lots[i] = [x for x in lots[i] if x[1]]
                return [x for x in out if x[1]]

            for _ in range(draw.randrange(1, 20)):
                now += draw.choice((0, 0, 1, 2, 5, 9, 10, 11, 20))
                i, j = draw.sample(range(3), 2)
                before, n = held(i), draw.randrange(1, 6)
                if draw.random() < 0.4:
                    lots[i].append([now, n])
                    kept[i] = payout_rules.touch(kept[i], now, before, before + n, span)
                elif before >= n and draw.random() < 0.6:
                    theirs, was = held(j), kept[:]
                    lots[j] += take(i, n)
                    kept[i], kept[j] = payout_rules.move(kept[i], kept[j], now, before, n, theirs, None, span)
                    long = lambda k, record, amount, at: amount if (x := payout_rules.settle(record, at, amount, span)) is None else x[1]
                    self.assertEqual(sum(long(k, was[k], x, now) for k, x in ((i, before), (j, theirs))), long(i, kept[i], held(i), now) + long(j, kept[j], held(j), now))
                    for at in range(now, now + 25):  # nobody can make a holder's own stake count later by sending them some
                        self.assertGreaterEqual(long(j, kept[j], held(j), at), long(j, was[j], theirs, at))
                    moved += 1
                elif before >= n:
                    take(i, n)
                    kept[i] = payout_rules.touch(kept[i], now, before, before - n, span)
                for k in range(3):
                    state = payout_rules.settle(kept[k], now, held(k), span)
                    counted, old = held(k) if state is None else state[1], sum(n for t, n in lots[k] if t <= now - span)
                    self.assertLessEqual(counted, old)  # nothing counts as held for long before it is
                    late += counted < held(k)
        self.assertGreater(min(moved, late), 1000)
        gave, got = payout_rules.move((50, 30, 60), None, 55, 100, 80, 0, 40, span)  # shares worth twice as much on the other side
        self.assertEqual((gave, got), (None, (50, 5, 20)))

    def test_no_order_of_trades_and_moves_makes_new_tokens_look_old(self):
        """Every state that two or three rows holding a few tokens can reach, by any buying, selling, sending and waiting of any length."""
        long = lambda held, kept: held if kept is None else kept[1]
        for rows, most, span in ((2, 4, 3), (3, 3, 2), (2, 3, 4)):
            def tidy(state, wait=0):
                now = [(h, payout_rules.settle(k, wait, h, span)) for h, k in state]
                return tuple(sorted(((h, k and (k[0] - wait, *k[1:])) for h, k in now), key=repr))

            todo = [(tidy([(h, None) for h in held]), (sum(held),) * span) for held in itertools.product(range(most + 1), repeat=rows) if sum(held) <= most]
            seen = set(todo)
            while todo:
                state, past = todo.pop()  # `past` is how many tokens there were in all after each of the last `span` blocks
                total = sum(h for h, _ in state)
                self.assertLessEqual(sum(long(*r) for r in state), min(*past, total))
                self.assertTrue(all(k is None or k[1] <= k[2] <= h for h, k in state))
                found = [(tidy(state, 1), (*past[1:], total))]
                for i, (held, kept) in enumerate(state):
                    rest = state[:i] + state[i + 1:]
                    found += [(tidy([*rest, (to, payout_rules.touch(kept, 0, held, to, span))]), past) for to in range(most - total + held + 1)]
                    for j, (theirs, record) in enumerate(rest):
                        for sent in range(1, held + 1):
                            gave, got = payout_rules.move(kept, record, 0, held, sent, theirs, span=span)
                            found.append((tidy([*rest[:j], *rest[j + 1:], (held - sent, gave), (theirs + sent, got)]), past))
                new = set(found) - seen
                seen |= new
                todo += new
            self.assertGreater(len(seen), 1000)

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
