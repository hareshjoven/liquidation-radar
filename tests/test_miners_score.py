import unittest

import numpy as np
import pandas as pd

from radar import miners_score as m

BASE = np.array([.03, .12, .7, .12, .03])
T0 = 20_600 * 86400


def world(rng, skill, batches=16 * 24, steps=12):
    """Outcomes drawn from a truth that the crowd sees with the given skill."""
    tilt = rng.normal(0, .6, (batches, 5))
    tilt -= tilt.mean(1, keepdims=True)
    truth = m.combine(np.tile(BASE, (batches, 1)), tilt, skill)
    hit = (truth.cumsum(1) < rng.random((batches, 1))).sum(1).clip(0, 4)
    saved = T0 + 2400 + 3600 * np.arange(batches)
    return saved, saved + steps * 300, np.tile(BASE, (batches, 1)), tilt, hit


class Score(unittest.TestCase):
    def test_finds_real_skill_and_not_luck(self):
        good = [m.judge(*world(np.random.default_rng(s), 1.5), draws=1000)["pass"] for s in range(20)]
        luck = [m.judge(*world(np.random.default_rng(s), 0.0), draws=1000)["pass"] for s in range(200)]
        self.assertGreaterEqual(np.mean(good), .9)
        self.assertLessEqual(np.mean(luck), .05)

    def test_a_weight_never_sees_its_own_day_or_an_open_outcome(self):
        saved, known, ours, view, hit = world(np.random.default_rng(1), 1.0)
        before = m.judge(saved, known, ours, view, hit, 10)["weights"]
        d = (T0 // 86400) + 8
        late = known > d * 86400
        changed = np.where(late, 4 - hit, hit)
        after = m.judge(saved, known, ours, view, changed, 10)["weights"]
        self.assertEqual({k: v for k, v in before.items() if k <= d}, {k: v for k, v in after.items() if k <= d})
        self.assertNotEqual(before, after)

    def test_habits_and_copies_do_not_count(self):
        rows = []
        for b in range(30):
            for k in range(4):
                p = np.roll([.6, .2, .1, .06, .04], k)
                rows.append({"file": f"{b:03d}", "hk": f"m{k}", "eth": p.tolist()})
            rows += [{"file": f"{b:03d}", "hk": f"copy{j}", "eth": [.05, .05, .1, .2, .6] if b == 29 else [.2] * 5} for j in range(9)]
        views = m.crowd(pd.DataFrame(rows), "eth")
        self.assertEqual(min(views), "024")
        np.testing.assert_allclose(views["029"], 0, atol=1e-12)  # four steady miners outvote nine copies of one loud one

    def test_outcome_uses_only_prices_up_to_the_start_for_its_yardstick(self):
        rng = np.random.default_rng(2)
        t = T0 + 300 * np.arange(900)
        close = pd.Series(np.exp(np.cumsum(rng.normal(0, .001, 900))), t)
        saved = int(t[800]) - 20
        start, sigma, _ = m.outcome(close, saved, 12)
        self.assertEqual(start, t[800])
        bent = close.copy()
        bent.iloc[801:] *= 1.5
        self.assertEqual(m.outcome(bent, saved, 12), (start, sigma, 4))
        self.assertEqual(m.outcome(close, int(t[800]), 12)[0], t[800])
        self.assertIsNone(m.outcome(close.drop(t[500]), saved, 12))
        self.assertIsNone(m.outcome(close.iloc[:805], saved, 12))


if __name__ == "__main__":
    unittest.main()
