import unittest

import numpy as np

from radar import nearest


def world(seed=0, positions=400, assets=7):
    """Long, short and mixed borrowers, all healthy at the start."""
    rng = np.random.default_rng(seed)
    long = rng.exponential(1.0, (positions, assets)) * (rng.random((positions, assets)) < 0.3)
    short = rng.exponential(0.5, (positions, assets)) * (rng.random((positions, assets)) < 0.15)
    weights = np.concatenate([long - short, np.zeros((positions, 1))], 1)
    weights[:, -1] = rng.uniform(0.02, 0.6, positions) * np.abs(weights[:, :-1]).sum(1) - weights[:, :-1].sum(1)
    keep = np.abs(weights[:, :-1]).sum(1) > 0
    loading = rng.normal(size=(assets, 2)) * 0.01 + 0.02
    history = rng.normal(size=(5000, 2)) @ loading.T + rng.normal(size=(5000, assets)) * 0.012
    return weights[keep], rng.lognormal(12, 1.5, keep.sum()), history


class Nearest(unittest.TestCase):
    def test_one_position_matches_the_textbook_distance(self):
        weights, _, history = world()
        cover = np.cov(history.T)
        for row in weights[:12]:
            slope = row[:-1]
            exact = row.sum() / np.sqrt(slope @ cover @ slope)
            far, move = nearest.search(row[None], np.ones(1), np.linalg.cholesky(cover), 1.0)
            if np.isfinite(far) and (-exact * cover @ slope / np.sqrt(slope @ cover @ slope)).min() > nearest.FLOOR:
                self.assertAlmostEqual(far, exact, delta=2e-3 * exact)

    def test_no_random_move_is_shorter(self):
        weights, debt, history = world(1)
        root = np.linalg.cholesky(np.cov(history.T))
        target = debt.sum() * 0.1
        far, move = nearest.search(weights, debt, root, target)
        rng = np.random.default_rng(9)
        inside = nearest.unit(rng.standard_normal((200_000, 7))) * far * 0.99
        near = move @ np.linalg.inv(root).T
        inside[:100_000] = nearest.unit(near + 0.15 * far * rng.standard_normal((100_000, 7))) * far * 0.99
        for part in np.array_split(inside, 40):
            price = np.concatenate([1 + part @ root.T, np.ones((len(part), 1))], 1)
            self.assertLess(((price @ weights.T < 0) @ debt).max(), target)

    def test_nothing_found_is_below_the_proven_floor(self):
        met = 0
        for seed in range(6):
            weights, debt, history = world(seed, 150)
            cover = np.cov(history.T)
            for share in (0.02, 0.1, 0.4):
                low = nearest.floor(weights, debt, cover, share * debt.sum())
                far, _ = nearest.search(weights, debt, np.linalg.cholesky(cover), share * debt.sum())
                self.assertLessEqual(low, far * (1 + 1e-9))
                met += far < 1.25 * low
        self.assertGreater(met, 0)

    def test_the_floor_is_exact_for_one_position_and_infinite_without_enough_debt(self):
        weights, _, history = world()
        cover = np.cov(history.T)
        row = weights[0]
        self.assertAlmostEqual(nearest.floor(row[None], np.ones(1), cover, 1.0), row.sum() / np.sqrt(row[:-1] @ cover @ row[:-1]))
        self.assertEqual(nearest.floor(row[None], np.ones(1), cover, 1.5), np.inf)

    def test_the_move_found_really_reaches_the_target(self):
        weights, debt, history = world(2)
        for row in nearest.study(weights, debt, history, [debt.sum() * f for f in (0.02, 0.1, 0.3)]):
            self.assertGreaterEqual(row["debt"], row["target"])
            self.assertLessEqual(row["distance"], row["search"])
            self.assertLessEqual(row["floor"], row["distance"])
            self.assertGreater(row["floor"], row["distance"] * 0.985)

    def test_finds_rises_when_only_short_borrowers_exist(self):
        weights = np.zeros((1, 8))
        weights[0, 0], weights[0, -1] = -1.0, 1.1
        _, _, history = world(3)
        far, move = nearest.search(weights, np.ones(1), np.linalg.cholesky(np.cov(history.T)), 1.0)
        self.assertGreater(move[0], 0.0999)


if __name__ == "__main__":
    unittest.main()
