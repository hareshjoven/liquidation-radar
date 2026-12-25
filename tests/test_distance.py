import unittest

import numpy as np
import pandas as pd

from radar import distance_test, nearest
from radar.book import Book


def frame(after, **columns):
    n = len(after)
    base = {f"{k}_{m}": np.zeros(n) for k in ("year", "week", "together") for m in (50, 10, 250)}
    noise = np.random.default_rng(1)
    base |= {k: noise.random(n) for k in ("calm", "near", "before", "together_50")} | {"after": after}
    return pd.DataFrame(base | columns)


class Search(unittest.TestCase):
    def test_same_answer_as_the_dashboard(self):
        rng = np.random.default_rng(3)
        k = len(nearest.NAMES)
        coll = rng.lognormal(12, 1.5, (400, k)) * (rng.random((400, k)) < 0.3)
        debt = coll.sum(1) * rng.uniform(0.4, 0.97, 400)
        weights = np.column_stack([coll, -debt])
        weights, debt = weights[debt > 0], debt[debt > 0]
        mix = rng.standard_normal((k, k))
        root = np.linalg.cholesky(0.0004 * (mix @ mix.T / k + np.eye(k)))
        for share in (0.05, 0.3):
            slow = nearest.search(weights, debt, root, share * debt.sum())[0]
            self.assertAlmostEqual(distance_test.search(weights, debt, root, share * debt.sum()), slow, places=9)


class Score(unittest.TestCase):
    def test_perfect_warning_passes_and_reversed_fails(self):
        after = np.random.default_rng(0).lognormal(15, 2, 200)
        s = distance_test.score(frame(after, year_50=-after, week_50=after), draws=300)
        self.assertAlmostEqual(s["rho"]["year"]["value"], 1)
        self.assertTrue(s["year"]["means_something"] and s["year"]["says_more"])
        self.assertAlmostEqual(s["rho"]["week"]["value"], -1)
        self.assertFalse(s["week"]["means_something"] or s["week"]["says_more"])
        self.assertEqual((s["auc"]["year"], s["auc"]["week"]), (1, 0))

    def test_unreachable_counts_as_farthest(self):
        after = np.array([1.0, 2, 3, 4, 5] * 4)
        far = np.where(after == 1, np.inf, -after)
        self.assertGreater(distance_test.score(frame(after, year_50=far), draws=50)["rho"]["year"]["value"], 0.99)

    def test_repaid_counts_only_its_window_in_dollars(self):
        book = Book("aave_v3", 100, 0, [], ["0xA", "0xb"], ["A", "B"], np.array([2.0, 10.0]), *(np.zeros((0, 2)),) * 3)
        taken = pd.DataFrame({"block": [100, 101, 110, 111], "debt": ["0xa", "0xa", "0xb", "0xb"], "debt_raw": ["5000", "3000", "70", "70"]})
        self.assertEqual(distance_test.repaid(taken, book, 100, 110, {"0xa": 3, "0xb": 1}), 3 * 2 + 7 * 10)


if __name__ == "__main__":
    unittest.main()
