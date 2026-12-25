import base64
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd

from radar import dashboard, nearest
from tests.test_nearest import world

MATH = Path(__file__).with_name("page_math.js")
ROW = {"time": 1_798_141_163, "block": 1, "positions": 3, "debt_usd": 2500900, "expected_24h": 0.11, "code": "c",
       "preregistration": "p", "checks": {"aave_v3": {"worst_gap_usd": 0.0}}, "files": {"predictions": ["t.parquet", ""]}}


def small_board(seed=0):
    weights, debt, _ = world(seed)
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, 0.002, (12 * 24 * 20, 7)) + rng.normal(0, 0.003, (12 * 24 * 20, 1))
    closes = pd.DataFrame(100 * np.exp(steps.cumsum(0)), columns=nearest.NAMES, index=1_798_000_200 + 300 * np.arange(len(steps)))
    book = SimpleNamespace(protocol="aave_v3", users=[f"0x{i:040x}" for i in range(len(debt))])
    with mock.patch.object(nearest, "matrix", return_value=(weights, debt)), mock.patch.object(nearest, "kept", lambda b, _: b), \
            mock.patch.object(nearest, "crash", return_value=[-0.1] * 7):
        return nearest.board([book], {}, closes, ["2026-02-05"]), weights, debt, closes


def small_film(seed=0):
    need = np.random.default_rng(seed).integers(0, 256, (5, 4)).astype(np.uint8)
    return {"day": "2026-02-05", "dots": [["ETH", 3e5, None]] * 5, "steps": 4, "need": base64.b64encode(need.tobytes()).decode()}, need


def build(folder: Path, board: dict, film: dict) -> tuple[dict, str]:
    table = pd.DataFrame({"protocol": "aave_v3", "user": ["0x" + "a" * 40, "0x" + "b" * 40, "0x</script>" + "c" * 31],
                          "debt": [2e6, 5e5, 1200.0], "health": [1.05, 1.5, 1.2], "main": ["ETH", "BTC", "ETH"],
                          "level": [0.935, 0.6, 0.8], "radar_24h": [0.1, 0.0, 0.01], "radar_1h": 0.0, "clim_24h": 0.05, "gbm_24h": 0.04})
    table.to_parquet(folder / "t.parquet")
    extra = {"board": folder / "board.json", "films": folder / "films.json", "race": folder / "none"}
    extra["board"].write_text(json.dumps(board | {"who": [["0x</script>" + "d" * 31, "aave_v3"]] + board["who"][1:]}))
    extra["films"].write_text(json.dumps([film]))
    with mock.patch.object(dashboard.score, "ledger", return_value=[ROW, ROW | {"time": ROW["time"] + 7200}]), \
            mock.patch.object(dashboard, "FORWARD", folder), mock.patch.object(dashboard, "H3", folder / "none"), \
            mock.patch.object(dashboard, "EXTRA", extra):
        data = dashboard.build(folder / "page" / "index.html")
    return data, (folder / "page" / "index.html").read_text(encoding="utf8")


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.board, cls.weights, cls.debt, cls.closes = small_board()
        cls.film, cls.need = small_film()
        cls.data, cls.page = build(cls.folder, cls.board, cls.film)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_shows_recorded_numbers_and_escapes_them(self):
        blank = dashboard.TEMPLATE.read_text(encoding="utf8")
        self.assertEqual(self.page.count("</script>"), blank.count("</script>"))
        parts = [json.loads(t) for t in re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', self.page, re.S)]
        self.assertEqual(len(parts), 2)
        shown = parts[0] | parts[1]
        self.assertEqual(shown["log"]["missing"], [(ROW["time"] // 3600 + 1) * 3600])
        self.assertEqual([r["debt"] for r in shown["top"]], [2_000_000, 1200, 500_000])
        self.assertNotIn("h3", shown)
        self.assertNotIn("race", shown)
        self.assertNotIn("0x" + "a" * 40, self.page)

    def test_films_unpack_to_the_same_bytes(self):
        steps = np.frombuffer(base64.b64decode(self.data["films"][0]["need"]), np.uint8).reshape(5, 4)
        np.testing.assert_array_equal(np.cumsum(steps, 1, dtype=np.uint8), self.need)

    def test_calendar_keeps_the_worst_window_of_each_day(self):
        moves = (self.closes / self.closes.shift(nearest.DAY) - 1).dropna().iloc[::12]
        broken = ((1 + moves.to_numpy()) @ self.weights[:, :-1].T + self.weights[:, -1] < 0) @ self.debt
        days = moves.index.to_numpy() // 86400
        self.assertEqual([d["day"] for d in self.board["again"]], sorted(set(days.tolist())))
        for d in self.board["again"]:
            self.assertEqual(d["debt"], round(broken[days == d["day"]].max()))
            self.assertAlmostEqual(broken[d["at"]], d["debt"], delta=1)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_game_agrees_with_python(self):
        rng = np.random.default_rng(3)
        moves = np.round(rng.uniform(-0.4, 0.15, (25, 7)), 4)
        sent = json.dumps({"moves": moves.tolist(), "aims": list(range(40))})
        out = json.loads(subprocess.run(["node", str(MATH), str(self.folder / "page" / "index.html")], input=sent, text=True,
                                        capture_output=True, check=True).stdout)
        order = np.argsort(-self.debt)
        weights, debt = self.weights[order].astype("f4").astype(float), self.debt[order].astype("f4").astype(float)
        np.testing.assert_array_equal(np.array(out["weights"]), weights.ravel())
        np.testing.assert_array_equal(np.array(out["debt"]), debt)
        past = np.round((self.closes / self.closes.shift(nearest.DAY) - 1).dropna().iloc[::12].to_numpy() * 1e4)
        np.testing.assert_array_equal(np.array(out["year"]), past.ravel())
        inverse = np.array(self.board["inverse"])
        for move, got in zip(moves, out["moves"]):
            hit = weights[:, :-1] @ (1 + move) + weights[:, -1] < 0
            far = np.sqrt(move @ inverse @ move)
            self.assertEqual(got["count"], hit.sum())
            self.assertAlmostEqual(got["debt"], debt[hit].sum(), delta=1e-6 * debt.sum())
            self.assertAlmostEqual(got["size"], far, places=9)
            self.assertAlmostEqual(got["often"], (past / 1e4 @ inverse @ move / far >= far).mean(), delta=1.5 / len(past))
        root = np.linalg.cholesky(np.array(self.board["cover"]))
        for k, got in enumerate(out["aims"]):
            self.assertEqual(got["left"], 0)
            move = np.array(got["move"]) / (1 + 1e-4)
            self.assertAlmostEqual(weights[k, :-1] @ (1 + move) + weights[k, -1], 0, delta=1e-6 * np.abs(weights[k]).max())
            far, _ = nearest.search(weights[k][None], np.ones(1), root, 1.0)
            if np.isfinite(far):
                self.assertLessEqual(np.sqrt(move @ inverse @ move), far * (1 + 1e-6))


if __name__ == "__main__":
    unittest.main()
