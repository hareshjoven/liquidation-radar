import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from radar import aave_v3, forecast, hourly, logs, oracle, pools, prob, score
from radar.book import Book
from radar.rpc import Rpc, RpcError, topic

FIXTURES = Path(__file__).parent / "fixtures"


def replay(name):
    saved = json.loads(gzip.decompress((FIXTURES / name).read_bytes()))
    rpc = Rpc(state=["http://unused"], logs=["http://unused|1"], workers=1)
    rpc.request = lambda method, params, *a: saved["tape"][json.dumps([method, params])]
    return rpc, saved


class Census(unittest.TestCase):
    def test_health_matches_the_pool(self):
        rpc, saved = replay("aave_v3.json.gz")
        book, check = aave_v3.snapshot(rpc, saved["block"], saved["users"])
        truth = aave_v3.account_data(rpc, saved["block"], saved["users"])
        self.assertEqual(book.users, saved["users"])
        np.testing.assert_allclose(book.health(), truth.health, rtol=1e-7)
        np.testing.assert_allclose(book.debt_usd.sum(1), truth.debt, rtol=1e-7)
        self.assertGreater(check["worst_gap_usd"], 1e6)  # three users are not the whole pool

    def test_event_topics_match_the_chain(self):
        self.assertEqual(topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)"),
                         "0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465bc7359d7dce0")
        self.assertTrue(aave_v3.LIQUIDATION.startswith("0xe413a321"))

    def test_book_round_trip_and_margin(self):
        # 10 ETH at $2,000 with threshold 0.8 against $12,000: liquidatable below $1,500, i.e. at -25%.
        book = Book("x", 1, 2, ["a"], ["eth", "usd"], ["ETH", "USD"], np.array([2000.0, 1.0]),
                    np.array([[10.0, 0]]), np.array([[0, 12000.0]]), np.array([[0.8, 0]]), {"k": 1})
        self.assertAlmostEqual(book.health()[0], 16000 / 12000)
        self.assertAlmostEqual((book.margin @ [0.75, 1])[0], 0)
        with tempfile.TemporaryDirectory() as folder:
            book.save(Path(folder) / "b.npz")
            again = Book.load(Path(folder) / "b.npz")
        np.testing.assert_array_equal(again.margin, book.margin)
        self.assertEqual((again.users, again.params), (book.users, book.params))


class Client(unittest.TestCase):
    def test_failure_raises_and_other_endpoint_covers(self):
        rpc = Rpc(state=["http://bad", "http://good"], logs=["http://unused|1"], attempts=2)
        good = mock.Mock(status_code=200, json=lambda: {"result": "0x10"})
        rpc._post = lambda url, body, timeout: good if "good" in url else mock.Mock(status_code=500)
        self.assertEqual([rpc.block_number() for _ in range(3)], [16] * 3)
        rpc._post = lambda url, body, timeout: mock.Mock(status_code=200, json=lambda: {"error": "limit"})
        with mock.patch("time.sleep"), self.assertRaises(RpcError):
            rpc.logs("0x", [], 0, 5)

    def test_backfill_caches_full_ranges_only(self):
        asked = []

        class Fake:
            map = staticmethod(lambda fn, items: [fn(i) for i in items])

            def logs(self, address, topics, low, high):
                asked.append((low, high))
                return [{"blockNumber": hex(b), "transactionHash": f"0x{b}", "logIndex": "0x0", "address": "0xA",
                         "topics": ["0x1"], "data": "0x"} for b in range(low, high + 1)]

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(logs, "ROOT", Path(folder)):
            first = logs.backfill(Fake(), "t", "0xA", [], 3, 24, step=10)
            again = logs.backfill(Fake(), "t", "0xA", [], 3, 26, step=10)
        self.assertEqual((first.block.tolist(), again.block.tolist()), (list(range(3, 25)), list(range(3, 27))))
        self.assertEqual(asked, [(0, 9), (10, 19), (20, 24), (20, 26)])


class Odds(unittest.TestCase):
    def test_crossing_equals_brute_force(self):
        rng = np.random.default_rng(1)
        shown = np.exp(np.cumsum(rng.normal(0, 0.02, (300, 24, 2)), 1))
        weights = np.column_stack([rng.normal(1, 1, (80, 2)), rng.normal(-1, 1, 80)])
        brute = [np.mean([any(w[0] * a + w[1] * b + w[2] < 0 for a, b in path[:12]) for path in shown]) for w in weights]
        np.testing.assert_allclose(prob.crossing(weights, shown, 12), brute, atol=1e-12)

    def test_common_move(self):
        weights = np.array([[10, 0, -7.5], [-10, 0, 12.0], [5, 0, 1], [0, 0, 1.0]])
        np.testing.assert_allclose(prob.common_move(weights), [0.75, 1.2, 0, np.inf])

    def test_gbm_first_passage_against_simulation(self):
        rng = np.random.default_rng(2)
        walk = np.cumsum(rng.normal(0, 0.1 / np.sqrt(2000), (20000, 2000)).astype(np.float32), 1)
        self.assertAlmostEqual(prob.gbm(np.array([0.9]), 0.1 / np.sqrt(2000), 2000)[0],
                               (walk.min(1) < np.log(0.9)).mean(), delta=0.012)

    def test_climatology_by_hand(self):
        closes = np.array([100, 90, 100, 110, 100.0])  # worst of next two: 0.90, 1.111, 1.00 / best: 1.0, 1.222, 1.1
        np.testing.assert_allclose(prob.climatology(np.array([0.95, 1.05, 0]), closes, 2), [1 / 3, 2 / 3, 0])


class Forecast(unittest.TestCase):
    def test_volatility_scales_to_today(self):
        rng = np.random.default_rng(3)
        n = 120 * 288
        sigma = np.where(np.arange(n) < n - 10 * 288, 0.001, 0.003)
        closes = pd.DataFrame({"A": np.exp(np.cumsum(rng.normal(0, 1, n) * sigma))})
        end = np.log(forecast.paths(closes, 2000)[:, -1, 0]).std()
        self.assertAlmostEqual(end / (0.003 * np.sqrt(288)), 1, delta=0.25)

    def test_same_window_for_every_price(self):
        rng = np.random.default_rng(4)
        one = np.cumsum(rng.normal(0, 0.001, 60 * 288))
        out = np.log(forecast.paths(pd.DataFrame({"A": np.exp(one), "B": np.exp(2 * one)}), 200))
        np.testing.assert_allclose(out[..., 1], 2 * out[..., 0], atol=1e-8)

    def test_oracle_waits_for_deviation_or_heartbeat(self):
        spot = np.array([0.997, 0.994, 0.992, 0.991])[None, :, None]
        shown = forecast.as_oracle(spot, np.ones(1), np.array([0.005]), heartbeat=2)
        np.testing.assert_allclose(shown[0, :, 0], [1, 0.994, 0.994, 0.991])

    def test_assets_follow_the_price_they_track(self):
        rng = np.random.default_rng(5)
        eth, other = np.exp(np.cumsum(rng.normal(0, 0.01, (2, 500)), 1))
        stale = np.repeat(other[::20], 20)  # a feed that updates once in 20 readings
        table = pd.DataFrame({"eth": eth, "btc": other, "steth": eth * 1.2, "slow_btc": stale, "usd": 1.0, "dead": 0.0})
        self.assertEqual(oracle.follow(table, {"ETH": "eth", "BTC": "btc"}),
                         {"eth": "ETH", "btc": "BTC", "steth": "ETH", "slow_btc": "BTC", "usd": "USD", "dead": "USD"})


class PoolPrices(unittest.TestCase):
    @staticmethod
    def reply(stamp, eth=2000.0):
        root = lambda ratio: int(ratio**0.5 * 2**96)
        raw = [stamp, root(1e12 / eth), root(25 * 1e10), root(0.005), root(0.05), root(0.002), root(4000e-12),
               int(0.4e18), int(eth * 1e18)]
        rows = [(True, x.to_bytes(32, "big")) for x in raw]
        return "0x" + pools.encode(["(bool,bytes)[]"], [rows]).hex()

    def test_prices_by_hand(self):
        stamp, *got = pools.priced(self.reply(77))
        self.assertEqual(stamp, 77)
        np.testing.assert_allclose(got, [2000, 50000, 10, 100, 4, 0.4, 4000], rtol=1e-9)

    def test_failed_read_is_a_gap_not_a_zero(self):
        rows = [(True, (5).to_bytes(32, "big"))] * 8 + [(False, b"")]
        got = pools.priced("0x" + pools.encode(["(bool,bytes)[]"], [rows]).hex())
        self.assertTrue(np.isnan(got[1:]).all())

    def test_unanswered_calls_go_to_the_next_endpoint(self):
        net = pools.Batches(["http://a", "http://b"], workers=1, size=3)
        asked = []

        def post(url, json, timeout):
            asked.append((url, [c["id"] for c in json]))
            return mock.Mock(json=lambda: [{"id": c["id"], "result": c["params"][0]} for c in json if url == "http://b" or c["id"] == 1])

        net.session.post = post
        with mock.patch("time.sleep"):
            self.assertEqual(list(net.run("m", [["x"], ["y"], ["z"]])), [["x", "y", "z"]])
        self.assertEqual(asked, [("http://a", [0, 1, 2]), ("http://b", [0, 2])])

    def test_only_missing_times_are_read_and_late_samples_are_read_once_more(self):
        zero, read = 1_700_000_100, []
        when = lambda block: zero + 12 * block
        stuck = 75  # stays late however often it is read

        def one(method, params):
            if method == "eth_getBlockByNumber":
                return [{"timestamp": hex(when(int(b, 16)))} for b, _ in params]
            read.extend(int(b, 16) for _, b in params)
            off = {**dict.fromkeys(range(40, 60), 90), stuck: 90, stuck - 8: 200}
            return [self.reply(when(int(b, 16)) + off.get(int(b, 16), 0)) for _, b in params]

        net = pools.Batches(["http://a"], workers=1)
        net.one = one
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "p.parquet"
            pools.update(None, zero - 300, 100, when(100), path, net)
            self.assertEqual((sorted(read[:5]), sorted(read[5:])), ([0, 25, 50, 75, 100], [42, 67]))
            samples = pools.update(None, zero - 300, 125, when(125), path, net)
            self.assertEqual(samples.seen[when(50)] - when(50), -6)
            self.assertGreater(abs(samples.seen[when(stuck)] - when(stuck)), pools.LATE)
            with mock.patch.object(pools, "Batches", return_value=net):
                table = pools.closes(None, zero - 300, 125, when(125), path)
        self.assertEqual(len(table), 6)
        self.assertFalse(table.isna().any().any())


class Scoring(unittest.TestCase):
    HOUR = 1_800_000_000

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for name, value in (("FORWARD", self.folder), ("END", self.HOUR + 40 * 86400)):
            patch = mock.patch.object(score, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, days):
        """One row a day: 40 accounts, the first liquidated 100 blocks later. radar knows it, the baselines do not."""
        previous, hits = "", []
        for d in range(days):
            users = [f"0x{d}_{i}" for i in range(40)]
            odds = np.where(np.arange(40) == 0, 0.9, 0.001)
            table = pd.DataFrame({"protocol": "aave_v3", "user": users, "debt": 5000.0, "health": 1.1})
            for h in ("1h", "24h"):
                table["radar_" + h], table["clim_" + h], table["gbm_" + h] = odds, 0.025, 0.05
            table.loc[39, "debt"] = 10.0
            name = f"{d}.parquet"
            table.to_parquet(self.folder / name)
            row = {"time": self.HOUR + d * 86400, "block": 1000 + d * 7200,
                   "files": {"predictions": [name, hourly.digest(self.folder / name)]},
                   "previous": score.hashlib.sha256(previous.encode()).hexdigest()}
            previous = json.dumps(row, sort_keys=True)
            with (self.folder / "ledger.jsonl").open("a", newline="\n") as out:
                out.write(previous + "\n")
            hits += [(row["block"] + 100, users[0]), (row["block"], users[1]), (row["block"] + 7201, users[2])]
        return pd.DataFrame(hits, columns=["block", "user"]).assign(protocol="aave_v3")

    def chain(self):
        rpc = mock.Mock()
        rpc.block_number.return_value = 10**7
        rpc.timestamp.side_effect = lambda block: self.HOUR + (block - 1000) * 12
        return rpc

    def test_known_answer(self):
        with mock.patch.object(score, "events", return_value=self.write(31)):
            out = score.score(self.chain(), "24h")
        self.assertEqual((out["positions"], out["accounts_liquidated"], out["days_with_liquidations"]), (31 * 39, 31, 31))
        self.assertAlmostEqual(out["radar"]["log"], -(np.log(0.9) + 38 * np.log(0.999)) / 39)
        self.assertAlmostEqual(out["clim"]["log"], -(np.log(0.025) + 38 * np.log(0.975)) / 39)
        self.assertEqual(out["verdict"], "pass")

    def test_little_data_is_inconclusive(self):
        with mock.patch.object(score, "events", return_value=self.write(4)):
            self.assertIn("inconclusive", score.score(self.chain(), "24h")["verdict"])

    def test_nothing_is_scored_before_the_sample_ends(self):
        self.write(3)
        rpc = self.chain()
        rpc.block_number.return_value = 1000 + 5 * 7200
        with self.assertRaisesRegex(RuntimeError, "sample ends"):
            score.score(rpc, "24h")

    def test_rows_ending_after_the_sample_are_left_out(self):
        with mock.patch.object(score, "events", return_value=self.write(31)), \
                mock.patch.object(score, "END", self.HOUR + 10 * 86400):
            self.assertEqual(score.score(self.chain(), "24h")["hours"], 10)

    def test_edited_predictions_are_caught(self):
        self.write(3)
        pd.DataFrame({"a": [1]}).to_parquet(self.folder / "1.parquet")
        with self.assertRaisesRegex(ValueError, "changed after"):
            score.ledger()

    def test_edited_ledger_is_caught(self):
        self.write(3)
        path = self.folder / "ledger.jsonl"
        path.write_text(path.read_text().replace('"block": 1000', '"block": 1001'), newline="\n")
        with self.assertRaisesRegex(ValueError, "chain broken"):
            score.ledger()


if __name__ == "__main__":
    unittest.main()
