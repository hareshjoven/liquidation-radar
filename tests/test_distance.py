import json
import unittest
from pathlib import Path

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

    def test_fifths_are_equal_and_in_order(self):
        t = pd.DataFrame({"year_50": [5.0, 1, 4, 2, 3] * 2, "after": [0, 20e6, 0, 10e6, 0] * 2})
        got = distance_test.fifths(t)
        self.assertEqual([(g["books"], g["from"], g["to"], g["after"], g["big"]) for g in got],
                         [(2, 1, 1, 40e6, 2), (2, 2, 2, 20e6, 2), (2, 3, 3, 0, 0), (2, 4, 4, 0, 0), (2, 5, 5, 0, 0)])

    def test_published_result_follows_from_the_published_books(self):
        root = Path(__file__).resolve().parent.parent
        books = pd.read_csv(root / "evidence" / "distance" / "books.csv")
        result = json.loads((root / "evidence" / "distance" / "result.json").read_text())["target_50m"]
        for name, x in distance_test.danger(books).items():
            self.assertAlmostEqual(result["rho"][name]["value"], distance_test.ranked(x) @ distance_test.ranked(books.after.to_numpy()), places=12)
        first = distance_test.fifths(books)[0]
        page, words = (root / "docs" / "DISTANCE_RESULT.md").read_text(encoding="utf8"), (root / "README.md").read_text(encoding="utf8")
        self.assertIn(f"| {first['after'] / books.after.sum():.1%} | {first['big']} |", page)
        self.assertIn(f"The {first['books']} with the smallest crash came before {first['after'] / books.after.sum():.0%} of the debt liquidated", words)
        for x in result["rho"].values():
            self.assertIn(f"{x['value']:+.3f} ({x['interval'][0]:+.3f} to {x['interval'][1]:+.3f})", page)


if __name__ == "__main__":
    unittest.main()
