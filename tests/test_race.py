import unittest
from unittest import mock

import numpy as np
import pandas as pd

from radar import hourly, race, race_fit, score, score_prices
from radar.book import Book


def model():
    moves = np.zeros((2, race.PATH_TERMS + 5))
    moves[:, race.PATH_TERMS] = [-2.5, -3.5]
    moves[0, 0], moves[0, race.PATH_TERMS - 3], moves[1, race.PATH_TERMS - 2] = -4, 6, 3
    rng = np.random.default_rng(1)
    sizes = [[np.sort(rng.normal(0.15, 0.05, 400)) for _ in range(len(race.BINS) + 1)],
             [np.sort(np.maximum(rng.normal(0.04, 0.05, 400), 0)) for _ in range(len(race.BINS) + 1)]]
    return race.Model(moves, np.array([1.0, 30.0, 5.0, -80.0, 0.2, -0.5]), sizes)


class Race(unittest.TestCase):
    def test_exact_sum_equals_playing_the_owner_out(self):
        m, rng = model(), np.random.default_rng(3)
        paths, hours = 60, 24
        price = np.exp(np.cumsum(rng.normal(0, 0.004, (paths, hours * race.STEPS, 1)), 1))
        line, debt = np.array([[1.06, 0.0]]), np.array([[0.0, 1.0]]) * 1
        owed = 50_000.0
        got = race.odds(m, line * owed, debt * owed, price, np.array([[1.0, 0, 0, 0, 0]]), np.zeros(1), np.array([0.05]))[0]

        full = np.concatenate([np.ones((paths, 1)), price[:, :, 0]], 1)
        x = np.log(1.06 * full)
        start = x[:, :-1:race.STEPS]
        low = np.minimum(x[:, 1:].reshape(paths, hours, race.STEPS).min(2), start)
        tail = np.minimum.accumulate(low[:, ::-1], 1)[:, ::-1]

        def kill(v):
            z = race.kill_terms(v, np.full(v.shape, owed), np.full(v.shape, 0.05)) @ m.kill
            return np.where(v >= race.EDGE, 0, 1 / (1 + np.exp(-z)))

        plays = 4000
        pick = np.repeat(np.arange(paths), plays)
        alive, dead = np.ones(len(pick), bool), np.zeros(len(pick), bool)
        for h in range(hours):
            z = np.concatenate([race.path_terms(start[pick, h], start[pick, 0], np.zeros(len(pick))),
                                np.tile([1.0, 0, 0, 0, 0], (len(pick), 1))], 1)
            e = np.exp(z @ m.moves.T)
            a = e / (1 + e.sum(1, keepdims=True))
            u = rng.random(len(pick))
            kind = np.where(u < a[:, 0], 1, np.where(u < a.sum(1), 2, 0))
            safer = tail[pick, h] + rng.choice(m.sizes[0][0], len(pick))
            riskier = rng.choice(m.sizes[1][0], len(pick)) + tail[pick, h] - start[pick, h]
            # every bin holds draws from the same law, so one bin stands for all
            level = np.where(kind == 1, safer, np.where(kind == 2, riskier, low[pick, h]))
            hit = alive & (rng.random(len(pick)) < kill(level))
            dead |= hit
            alive &= ~hit & (kind == 0)
        self.assertGreater(got, 0.02)
        self.assertAlmostEqual(got, dead.mean(), delta=0.006)

    def test_a_still_owner_and_a_certain_kill_give_the_price_only_odds(self):
        m = model()
        m.moves[:] = 0
        m.moves[:, race.PATH_TERMS] = -30
        m.kill = np.array([0.0, 1e5, 0, -1e5, 0, 0])
        price = np.ones((4, 288, 1))
        price[1, 100:] = 0.8
        price[2, 287:] = 0.9
        out = race.odds(m, np.array([[1.2e5, 0]]), np.array([[0, 1e5]]), price, np.array([[1.0, 0, 0, 0, 0]]), np.zeros(1), np.ones(1))
        self.assertAlmostEqual(out[0], 0.25, places=3)

    def test_an_owner_cannot_withdraw_past_the_limit(self):
        m = model()
        m.moves[:] = 0
        m.moves[:, race.PATH_TERMS] = [-30, 5]
        m.kill = np.array([8.0, 0, 0, -1e5, 0, 0])
        m.sizes[1] = [np.full(400, 0.02)] * len(m.sizes[1])
        still, account = np.ones((4, 288, 1)), np.array([[1.0, 0, 0, 0, 0]])
        far = lambda price: race.odds(m, np.array([[1.6e5, 0]]), np.array([[0, 1e5]]), price, account, np.zeros(1), np.ones(1))[0]
        self.assertLess(far(still), 1e-6)
        self.assertGreater(far(np.concatenate([still[:, :144], still[:, 144:] * 0.97], 1)), 0.95)

    def test_a_loan_that_cannot_drift_is_left_alone(self):
        m = model()
        m.kill[5] = -2
        price = np.exp(np.cumsum(np.random.default_rng(0).normal(0, 0.002, (50, 288, 1)), 1))
        tight = np.array([[1.003e5, 0]])
        rest = (price, np.array([[1.0, 0, 0, 0, 0]]), np.zeros(1))
        m.moves[:] = 0
        m.moves[:, race.PATH_TERMS] = -30
        paired = race.odds(m, tight, np.array([[1e5, 0]]), *rest, race.swing(tight, np.array([[1e5, 0]]), price[0]))
        loose = race.odds(m, tight, np.array([[0, 1e5]]), *rest, race.swing(tight, np.array([[0, 1e5]]), price[0]))
        self.assertLess(paired[0], 1e-6)
        self.assertGreater(loose[0], 0.5)

    def test_fits_find_known_numbers(self):
        rng = np.random.default_rng(0)
        n = 60_000
        z = np.concatenate([race.path_terms(rng.uniform(0, 0.8, n), np.full(n, 0.3), np.zeros(n)), np.ones((n, 1))], 1)
        true = np.zeros((2, z.shape[1]))
        true[:, -1], true[0, 0], true[1, race.PATH_TERMS - 2] = [-2, -2.5], -10, 2
        e = np.exp(z @ true.T)
        u, a = rng.random(n), e / (1 + e.sum(1, keepdims=True))
        kind = np.where(u < a[:, 0], 1, np.where(u < a.sum(1), 2, 0))
        found = np.exp(z @ race.fit_moves(z, kind, np.ones(n)).T)
        found /= 1 + found.sum(1, keepdims=True)
        self.assertLess(np.abs(found - a).mean(), 0.01)
        low, debt, sway = rng.uniform(-0.1, 0.03, n), np.full(n, 1e4), np.exp(rng.uniform(-9, -2, n))
        chance = 1 / (1 + np.exp(-(race.kill_terms(low, debt, sway) @ np.array([0.5, 50, 5, -60, 0, -0.5]))))
        k = race.fit_kill(low, debt, sway, (rng.random(n) < chance).astype(float))
        self.assertLess(np.abs(1 / (1 + np.exp(-(race.kill_terms(low, debt, sway) @ k))) - chance).mean(), 0.02)


class RaceVerdict(unittest.TestCase):
    def table(self, best):
        rng = np.random.default_rng(0)
        n = 60 * 200
        p = np.where(rng.random(n) < 0.1, 0.3, 0.001)
        t = pd.DataFrame({"block": np.repeat(np.arange(60), 200), "hit": (rng.random(n) < p).astype(float)})
        for name in ("radar", "clim", "gbm", "platt", "boost", "race"):
            t[name + "_24h"] = p if name in best else 0.03
        return t

    def test_pass_needs_a_clear_lead_over_every_rival(self):
        out = race_fit.report(self.table({"race"}), 2000)
        self.assertEqual((out["pass"], out["strong"], out["books"]), (True, True, 60))
        out = race_fit.report(self.table({"race", "boost"}), 2000)
        self.assertEqual((out["pass"], out["strong"]), (True, False))
        self.assertFalse(race_fit.report(self.table({"race", "platt"}), 2000)["pass"])


class Barrier(unittest.TestCase):
    def test_a_dip_between_two_readings_counts(self):
        margin = np.array([[1500.0, -1200.0], [2000.0, -1200.0], [0.0, -0.0]])
        ratio = np.array([[0.9, 1.0], [0.79, 1.0], [1.1, 1.0]])
        self.assertEqual(score_prices.ever_below(margin, ratio).tolist(), [True, False, False])
        with self.assertRaisesRegex(ValueError, "no oracle price"):
            score_prices.ever_below(margin, ratio * [np.nan, 1])
        self.assertFalse(score_prices.ever_below(margin[:, :1] * 0, ratio[:, :1] * np.nan).any())

    def test_rows_keep_their_order_and_compound_prices_stay_in_the_market_quote(self):
        weth = hourly.WETH
        aave = Book("aave_v3", 100, 0, ["a", "b"], [weth], ["WETH"], np.array([2000.0]), np.array([[1.0], [1.0]]),
                    np.array([[0.0], [0.0]]), np.array([[0.8], [0.8]]))
        comet = Book("comet_weth", 100, 0, ["c"], [weth, "0xlst"], ["WETH", "LST"], np.array([2000.0, 2200.0]),
                     np.array([[0.0, 10.0]]), np.array([[9.5, 0.0]]), np.array([[0, 0.9]]))
        seen = pd.DataFrame({weth: [2000.0, 1000.0], f"comet_weth:{weth}": [1.0, 1.0], "comet_weth:0xlst": [1.1, 1.0]}, [125, 150])
        table = pd.DataFrame({"protocol": ["comet_weth", "aave_v3"], "user": ["c", "b"]})
        with mock.patch.object(score_prices, "books_of", return_value=[aave, comet]):
            check = score_prices.crossings(seen)
            self.assertEqual(check({"block": 100}, table, 160).tolist(), [True, False])
            self.assertEqual(check({"block": 100}, table, 149).tolist(), [False, False])


class Changes(unittest.TestCase):
    def test_crps_matches_the_double_sum(self):
        x = np.random.default_rng(0).normal(size=80)
        slow = np.abs(x - 0.3).mean() - np.abs(x[:, None] - x[None]).mean() / 2
        self.assertAlmostEqual(score_prices.crps(x, 0.3), slow)
        self.assertEqual(score_prices.crps(np.full(5, 2.0), 5.0), 3.0)


if __name__ == "__main__":
    unittest.main()
