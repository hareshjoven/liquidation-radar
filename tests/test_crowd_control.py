import unittest

from radar import crowd_control as cc
from radar.payout_check import DAY


def state(tao=100, alpha=100, held=300, born=1, staked=200, quote=None, basket=None):
    return [int(tao * 1e9), int(alpha * 1e9), int(held * 1e9), 0, born, staked and int(staked * 1e9), quote, basket]


def removal(netuid, block, level):
    return {"netuid": netuid, "removed": block, "newer": False, "real": {"paid": level, "alpha": 1.0}, "price": {"0": 1.0}}


class TestControl(unittest.TestCase):
    block = 9_000_000

    def ratios(self, states, gone=()):
        return cc.stayed(removal(1, self.block, 1.0), {"newer": 8_334_450, "states": states}, list(gone))

    def test_the_payout_is_held_against_the_pools_own_price(self):
        # 100 TAO for 200 staked tokens is 0.5 each. The pool's price is 1.
        self.assertAlmostEqual(self.ratios({"2": state()})[2], 0.5)
        self.assertAlmostEqual(self.ratios({"2": state(basket=int(100e9))})[2], 0.5)  # 100 more sold halves the TAO, and 100 fewer are paid

    def test_only_those_the_rules_name_are_compared(self):
        near, far = self.block + 5 * DAY, self.block + 31 * DAY
        states = {"2": state(), "3": state(born=8_400_000), "4": state(born=self.block - 29 * DAY), "5": state(tao=0), "6": state(staked=None), "7": state(), "8": state()}
        self.assertEqual(set(self.ratios(states, [(7, near), (8, far), (2, self.block - 9)])), {2, 8})

    def test_the_verdict(self):
        good, bad = state(staked=100), state(staked=200)
        for near, passes in ((1, True), (2, False)):
            saved = {str(self.block): {"newer": 8_334_450, "states": {str(k): good if k < 2 + near else bad for k in range(2, 6)}}}
            out = cc.score([removal(1, self.block, 1.05)], saved, [])
            self.assertEqual((out["passes"], out["stayed_near"], out["removed_near"]), (passes, near / 4, 1.0))
            self.assertEqual(out["ranks"], [(near + 1, 4)])


if __name__ == "__main__":
    unittest.main()
