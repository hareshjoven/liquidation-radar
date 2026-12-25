import json
import unittest
from pathlib import Path

import numpy as np
from eth_abi import decode

from radar import depth
from radar.score import block_at

# Raw eth_call replies from Uniswap's pool, StateView and quoter contracts; see "source" in the file.
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "uniswap_depth.json").read_text())


class RealPools(unittest.TestCase):
    def test_curve_pays_what_the_quoter_pays(self):
        self.assertEqual([p["version"] for p in FIXTURE["pools"]], [3, 4])
        for pool in FIXTURE["pools"]:
            root, tick = decode(["uint160", "int24"], bytes.fromhex(pool["slot0"])[:64])
            nets = {int(t): decode(["uint128", "int128"], bytes.fromhex(x))[1] for t, x in pool["ticks"].items()}
            sqrt = root / 2**96
            paid = depth.paid_out(int(pool["liquidity"], 16), sqrt, tick, nets, pool["zero_sold"])
            price = sqrt**2 if pool["zero_sold"] else sqrt**-2
            middle = np.exp(-(depth.GRID[1:] + depth.GRID[:-1]) / 2) * price
            taken = np.append(0, np.cumsum(np.diff(paid) / middle)) / (1 - pool["fee"] / 1e6)
            quote = int(pool["quote"][:64], 16)
            self.assertAlmostEqual(np.interp(int(pool["sold"]), taken, paid) / quote, 1, delta=1e-4)


class BlockSearch(unittest.TestCase):
    def test_finds_the_last_block_at_or_before_a_time(self):
        rng = np.random.default_rng(0)
        for _ in range(300):
            times = np.cumsum(12 * rng.choice([1, 2, 3], rng.integers(2, 9_500), p=[0.98, 0.015, 0.005])) + 10**9

            class Chain:
                def timestamp(self, block):
                    return int(times[block])

            when = int(rng.integers(times[0], times[-1] + 1))
            last = len(times) - 1
            self.assertEqual(block_at(Chain(), when, 0, last), min(np.searchsorted(times, when, "right") - 1, last - 1))
