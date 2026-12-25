import unittest

import numpy as np
import pandas as pd

from radar import cascade, depth, explore, replay
from radar.depth import GRID, Depth


def book(rows, whole=False):
    coll, debt, lt = (np.array([r[k] for r in rows], float) for k in range(3))
    n = len(rows)
    return cascade.Positions(coll, coll * lt[:, None], debt, np.full(n, 1.05), np.full(n, whole))


def flat(per_log_dollar):
    return Depth(["A", "B"], np.array(per_log_dollar, float)[:, None] * GRID)


def settle(p, outside, sold, d):
    return cascade.settle(p, p.line - p.debt, outside, sold, d)


class Pools(unittest.TestCase):
    def test_constant_liquidity_pays_the_whitepaper_amount(self):
        for zero_sold in (True, False):
            root = 2.0
            out = depth.paid_out(1000.0, root, int(2 * np.log(root) / np.log(1.0001)), {}, zero_sold)
            x = GRID[700]
            low = root * np.exp(-x / 2) if zero_sold else root * np.exp(x / 2)
            self.assertAlmostEqual(out[700], 1000 * (root - low if zero_sold else 1 / root - 1 / low), places=8)

    def test_liquidity_stops_at_the_range_edge(self):
        out = depth.paid_out(1000.0, 1.0, 0, {-1000: 1000, 1000: -1000}, True)
        edge = 1000 * (1 - 1.0001**-500)
        self.assertAlmostEqual(out[-1], edge, places=6)
        self.assertLess(out[100], edge)
        up = depth.paid_out(1000.0, 1.0, 0, {-1000: 1000, 1000: -1000}, False)
        np.testing.assert_allclose(up, out)

    def test_impact_inverts_the_curve_from_any_start(self):
        d = Depth(["A", "B"], np.stack([GRID**2 * 1e6, GRID * 1e5]))
        start, sold = np.array([0.1, 0.2]), np.array([5e4, 1e4])
        end = start + d.impact(start, sold)
        np.testing.assert_allclose(d.sold(end) - d.sold(start), sold, rtol=1e-6)
        np.testing.assert_allclose(d.impact(np.array([-0.1, 0]), np.array([0, 1e9])), [0, 0.7])


class Rule(unittest.TestCase):
    def test_half_then_whole(self):
        p, sold = book([([10_000, 0, 0], [0, 0, 7_900], 0.8)]), np.zeros(2)
        paid = settle(p, np.array([0.02, 0]), sold, None)
        self.assertAlmostEqual(paid, 3_950)
        self.assertAlmostEqual(sold[0], 3_950 * 1.05)
        p, sold = book([([10_000, 0, 0], [0, 0, 7_900], 0.8)]), np.zeros(2)
        self.assertAlmostEqual(settle(p, np.array([0.1, 0]), sold, None), 7_900)

    def test_small_positions_and_compound_go_whole(self):
        p, sold = book([([1_000, 0, 0], [0, 0, 790], 0.8)]), np.zeros(2)
        self.assertAlmostEqual(settle(p, np.array([0.02, 0]), sold, None), 790)
        p, sold = book([([10_000, 0, 0], [0, 0, 7_900], 0.8)], whole=True), np.zeros(2)
        self.assertAlmostEqual(settle(p, np.array([0.02, 0]), sold, None), 7_900)
        self.assertAlmostEqual(sold[0], 10_000 * np.exp(-0.02))

    def test_underwater_position_ends(self):
        p, sold = book([([10_000, 0, 0], [0, 0, 7_900], 0.8)]), np.zeros(2)
        self.assertAlmostEqual(settle(p, np.array([0.5, 0]), sold, None), 10_000 * np.exp(-0.5) / 1.05)

    def test_loops_in_one_factor_sell_nothing(self):
        p, sold = book([([0, 10_000, 0], [0, 9_600, 0], 0.95)]), np.zeros(2)
        self.assertGreater(settle(p, np.zeros(2), sold, None), 0)
        np.testing.assert_allclose(sold, 0, atol=1e-9)


class FixedPoint(unittest.TestCase):
    rows = [([10_000, 0, 0], [0, 0, 10_000 * 0.8 * np.exp(-k / 100)], 0.8) for k in range(1, 30)]

    def test_no_impact_equals_static_and_impact_only_adds(self):
        falls, hour = np.linspace(0, 0.095, 24)[:, None] * [1, 0], np.arange(24) // 12
        static = cascade.run(book(self.rows), falls, hour, None)
        np.testing.assert_allclose(cascade.run(book(self.rows), falls, hour, flat([1e15, 1e15])), static)
        self.assertGreater(cascade.run(book(self.rows), falls, hour, flat([1e6, 1e6])).sum(), static.sum())

    def test_result_is_a_fixed_point(self):
        p, sold, d = book(self.rows), np.zeros(2), flat([1e6, 1e6])
        out = np.array([0.05, 0.0])
        settle(p, out, sold, d)
        price = np.append(np.exp(-(out + d.impact(out, sold))), 1)
        self.assertTrue((p.line @ price >= p.debt @ price).all())
        again = sold.copy()
        self.assertEqual(settle(p, out, again, d), 0)
        np.testing.assert_array_equal(again, sold)

    def test_skipping_unreachable_rows_changes_nothing(self):
        rng = np.random.default_rng(1)
        rows = [(c, c @ [0.8, 0.7, 0.9] * rng.uniform(0.3, 1.1) * rng.dirichlet([0.4] * 3), 0.8)
                for c in rng.exponential(1e4, (400, 3))]
        start, d = book(rows), flat([3e7, 2e7])
        falls, hour = np.abs(np.cumsum(rng.normal(0, 0.01, (48, 2)), 0)), np.arange(48) // 12
        p, margin, sold, slow = book(rows), start.line - start.debt, np.zeros(2), np.zeros(4)
        for k in range(48):
            if k % 12 == 0:
                sold[:] = 0
            slow[hour[k]] += cascade.settle(p, margin, falls[k], sold, d)
        self.assertGreater(slow.sum(), 0)
        np.testing.assert_allclose(cascade.run(start, falls, hour, d), slow, rtol=1e-9)

    def test_impact_resets_each_hour(self):
        falls, hour = np.zeros((24, 2)), np.arange(24) // 12
        falls[5:, 0] = 0.05
        self.assertEqual(cascade.run(book(self.rows), falls, hour, flat([1e6, 1e6]))[1], 0)

    def test_reproduction_number_of_a_known_book(self):
        # One dollar sold lowers A by 1/L; a 1% fall forces the one position at its edge to sell half its debt times 1.05.
        rows = [([10_000, 0, 0], [0, 0, 7_990], 0.8)]
        r, k = cascade.reproduction(book(rows), flat([1e6, 1e6]), [0.0])
        self.assertAlmostEqual(r[0], 7_990 / 2 * 1.05 / 1e4)
        self.assertEqual(k[0, 0, 1], 0)
        crossed = [([10_000, 0, 0], [0, 0, 7_990], 0.8), ([0, 10_000, 0], [7_990, 0, 0], 0.8)]
        _, k = cascade.reproduction(book(crossed), flat([1e6, 1e6]), [0.0])
        self.assertEqual(k[0, 0, 1], 0)
        self.assertGreater(k[0, 1, 1], 0)


class Verdict(unittest.TestCase):
    def rows(self, fixed):
        seen = np.full(72, 1e6)
        return pd.DataFrame({"observed": seen, "static": seen / 4, "fixed": seen * fixed})

    def test_better_equal_and_worse(self):
        self.assertEqual(replay.verdict(self.rows(1.0), 200)["verdict"], "supported")
        self.assertEqual(replay.verdict(self.rows(0.25), 200)["verdict"], "dropped")
        self.assertEqual(replay.verdict(self.rows(9.0), 200)["verdict"], "dropped")

    def test_false_alarm_hours_count(self):
        rows = pd.DataFrame({"observed": 0.0, "static": 0.0, "fixed": np.full(72, 1e6)})
        out = replay.verdict(rows, 200)
        self.assertEqual((out["hours"], out["verdict"]), (72, "dropped"))



class Explore(unittest.TestCase):
    def test_the_driving_factor_carries_the_eigenvalue(self):
        r, share = explore.spectrum(np.array([[0.5, 0.0], [9.0, 0.1]]))
        self.assertAlmostEqual(r, 0.5)
        np.testing.assert_allclose(share, [1, 0], atol=1e-12)
        r, share = explore.spectrum(np.array([[0.0, 0.4], [0.9, 0.0]]))
        self.assertAlmostEqual(r, 0.6)
        np.testing.assert_allclose(share, [0.5, 0.5])


if __name__ == "__main__":
    unittest.main()