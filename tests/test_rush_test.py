import copy
import unittest

import numpy as np

from radar import rush_test as rt
from tests.test_payout_check import removal


def state(tao=800.0, alpha=500.0, held=1000.0, kept=None, basket=0.0):
    return {"tao": tao * 1e9, "alpha": alpha * 1e9, "held": held * 1e9, "protocol": 0, "born": 10, "newer": 100, "quote": 0.5, "kept": kept, "more": [0, 0, basket]}


def past(paid=0.8, last=0.8, start=0.4, n=5, newer=False):
    r = removal(paid=paid, n=n)
    r["pool"]["born"], r["newer"], r["removed"] = 10, newer, 6
    r["price"] = {"0": last, "1": last, "7": start, "30": start}
    return r


class Rules(unittest.TestCase):
    def test_the_way_uses_that_days_payout_and_price(self):
        r = past()
        self.assertAlmostEqual(rt.then(r, state(), "30"), 800 / 1000 / 0.4)  # everything staked, as on the last day
        self.assertAlmostEqual(rt.then(r, state(kept=800.0), "30"), 800 / 800 / 0.4)
        self.assertAlmostEqual(rt.then(r, state(kept=800.0), "30", real=False), 800 / 1000 / 0.4)

    def test_the_funds_are_sold_first(self):
        got = rt.then(past(), state(kept=1000.0, basket=100.0), "30")
        self.assertAlmostEqual(got, 800 * 500 / 600 / 900 / 0.4)

    def test_unreadable_days_are_left_out(self):
        self.assertIsNone(rt.then(past(start=None), state(), "30"))
        self.assertIsNone(rt.then(past(), state(alpha=0), "30"))
        self.assertIsNone(rt.then(past(), state(kept=5.0, basket=5.0), "30"))

    def test_passes_only_when_both_parts_hold(self):
        many = [past(n=n) for n in range(6)]
        states = {rt.name(r): {"30": state(), "7": state(), "1": state()} for r in many}
        self.assertTrue(rt.way(many, states)["passes"])
        worse = copy.deepcopy(many)
        for r in worse[:3]:
            r["price"]["0"] = 0.1  # three of six end further away than they began
        self.assertFalse(rt.way(worse, states)["passes"])

    def test_which_side_moved(self):
        r = past(paid=0.8, last=0.8, start=0.4)
        out = rt.moves([r], {rt.name(r): {"30": state()}})  # price 0.4 to 0.8, payout 0.8 to 0.8
        self.assertEqual((out["above"]["count"], out["below"]["count"]), (1, 0))
        self.assertAlmostEqual(out["above"]["price"], 1.0)
        self.assertAlmostEqual(out["above"]["payout"], 0.0)

    def test_removals_seen_before_are_not_scored(self):
        old, seen, new = past(n=1), past(n=26), past(paid=0.2, n=3, newer=True)
        seen["paid_until"] = 8123781
        out = rt.score([old, seen, new], {})
        self.assertEqual([out[k]["count"] for k in ("fresh", "first", "newer")], [1, 1, 1])
        self.assertIsNone(out["fresh"]["passes"])  # fewer than ten is no answer

    def test_a_tenth_either_way_counts_as_near(self):
        group = [past(paid=p, last=1.0, n=50 + i) for i, p in enumerate((1.1, 1 / 1.1, 1.2, 0.8) * 3)]
        out = rt.score(group, {})["fresh"]
        self.assertEqual((out["count"], out["near"], out["passes"]), (12, 6, False))
        self.assertAlmostEqual(np.log(1.1), rt.NEAR)


if __name__ == "__main__":
    unittest.main()
