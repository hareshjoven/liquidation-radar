import itertools
import unittest

import numpy as np
from scipy.optimize import nnls

from radar import must, nearest
from tests.test_nearest import world


def shortest(pull):
    """The shortest y with pull @ y >= 1 in every row, by a standard solver. None if there is none."""
    # min |y| with A y >= 1 is the residual of a nonnegative least squares problem (Lawson and Hanson, 1974).
    e = np.concatenate([pull.T, np.ones((1, len(pull)))])
    u, _ = nnls(e, np.append(np.zeros(pull.shape[1]), 1.0))
    r = e @ u - np.append(np.zeros(pull.shape[1]), 1.0)
    return None if abs(r[-1]) < 1e-12 else np.linalg.norm(-r[:-1] / r[-1])


def pulls(weights, root):
    return -(weights[:, :-1] @ root) / weights.sum(1)[:, None]


class Must(unittest.TestCase):
    def test_how_far_the_cap_reaches(self):
        """In the plane of `a` and the cap's axis the cap is a piece of a disc, and its best point is on the arc."""
        turn = np.linspace(-np.pi, np.pi, 400_001)
        for h, g, along, length in itertools.product((0.0, 0.5, 1.9, 1.999), (2.0,), (-1.4, -0.3, 0.0, 0.7, 1.45, 1.5), (1.5,)):
            x, y = g * np.cos(turn), g * np.sin(turn)
            arc = (along * x + np.sqrt(length**2 - along**2) * y)[x >= h]
            self.assertAlmostEqual(must.most(along, length, h, g), arc.max(), places=4)

    def test_agrees_with_trying_every_group_of_borrowers(self):
        checked = 0
        for seed in range(12):
            weights, debt, history = world(seed, 14, 3)
            weights, debt = weights[:9], debt[:9]
            n = len(debt)
            root = np.linalg.cholesky(np.cov(history.T))
            pull = pulls(weights, root)
            for share in (0.3, 0.6, 0.85):
                target = share * debt.sum()
                sizes = [shortest(pull[list(g)]) for k in range(1, n + 1)
                         for g in itertools.combinations(range(n), k) if debt[list(g)].sum() >= target]
                exact = min((s for s in sizes if s is not None), default=None)
                if exact is None:
                    continue
                far, move, low, _ = must.pin(weights, debt, root, target, 50 * exact, 50 * exact * root[:, 0], -np.inf)
                self.assertGreater(low, 0)
                self.assertLessEqual(low, exact * (1 + 1e-9))
                self.assertGreaterEqual(low, exact * (1 - 1e-3))
                checked += 1
        self.assertGreater(checked, 25)

    def test_the_crash_it_returns_breaks_enough(self):
        for seed in range(4):
            weights, debt, history = world(seed, 300)
            root = np.linalg.cholesky(np.cov(history.T))
            for share in (0.05, 0.3):
                target = share * debt.sum()
                start = nearest.search(weights, debt, root, target)
                far, move, low, _ = must.pin(weights, debt, root, target, *start, nearest.FLOOR, 0.01)
                self.assertLessEqual(far, start[0])
                self.assertAlmostEqual(np.linalg.norm(np.linalg.solve(root, move)), far)
                self.assertGreaterEqual(debt[weights @ np.append(1 + move * (1 + 1e-9), 1) < 0].sum(), target)
                self.assertGreaterEqual(move.min(), nearest.FLOOR)

    def test_no_random_move_beats_the_size_it_proves(self):
        rng, met = np.random.default_rng(5), 0
        for seed in range(4):
            weights, debt, history = world(seed, 120, 4)
            root = np.linalg.cholesky(np.cov(history.T))
            pull = pulls(weights, root)
            for share in (0.1, 0.3):
                target = share * debt.sum()
                start = nearest.search(weights, debt, root, target)
                far, move, low, _ = must.pin(weights, debt, root, target, *start, -np.inf, 0.01)
                if not low:
                    continue
                met += 1
                way = nearest.unit(np.linalg.solve(root, move) / far + rng.choice([0.03, 0.3, 3], (60_000, 1)) * rng.standard_normal((60_000, 4)))
                self.assertLess(((way * low * (1 - 1e-9) @ pull.T >= 1) @ debt).max(), target)
        self.assertGreater(met, 5)

    def test_a_shorter_move_past_the_price_limit_is_neither_used_nor_ruled_out(self):
        weights, root = np.array([[1.0, 0.5, -0.9]]), np.eye(2) * 0.01
        exact = shortest(pulls(weights, root))
        way = -np.array([2.0, 1.0]) / np.sqrt(5)
        limit = 0.01 * exact * way.min() * 0.99
        far, _, low, _ = must.pin(weights, np.ones(1), root, 1.0, exact * 1.05, exact * 1.05 * root @ way, limit)
        self.assertEqual((far, low), (exact * 1.05, 0.0))
        far, _, low, _ = must.pin(weights, np.ones(1), root, 1.0, exact * 1.05, exact * 1.05 * root @ way, limit * 1.02)
        self.assertAlmostEqual(far, exact)
        self.assertAlmostEqual(low, exact, delta=1e-4 * exact)

    def test_gives_up_honestly(self):
        weights, debt, history = world(1, 300)
        root = np.linalg.cholesky(np.cov(history.T))
        start = nearest.search(weights, debt, root, debt.sum() * 0.3)
        self.assertEqual(must.pin(weights, debt, root, debt.sum() * 0.3, *start, nearest.FLOOR, 1e-6, stop=2)[2], 0)

    def test_a_target_nobody_can_reach_is_ruled_out(self):
        weights, debt, history = world(2, 50)
        root = np.linalg.cholesky(np.cov(history.T))
        far, _, low, _ = must.pin(weights, debt, root, debt.sum() * 1.01, 30.0, 30 * root[:, 0], -np.inf, 0.01)
        self.assertEqual((far, low), (30.0, 30 * 0.99))


if __name__ == "__main__":
    unittest.main()
