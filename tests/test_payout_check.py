import json
import unittest
from unittest import mock

import numpy as np

from radar import payout_check as pc, payout_report


def removal(paid=0.8, basket=0.0, kept=1000.0, n=5):
    """A made-up removal: 1,000 staked alpha, 800 TAO in the pool."""
    early = {"tao": 800e9, "alpha": 500e9, "protocol": 0, "born": 10, "newer": 100, "quote": 0.5, "more": [0, 0, 0]}
    return {"netuid": n, "paid_until": 7, "early": early, "pool": {"held": 1000e9}, "price": dict.fromkeys(("0", "1", "7", "30"), 0.4), "rate": paid,
            "said": 800, "total": 800, "top": [{"said": 80, "paid": 80}],
            "real": {"staked": kept - basket, "kept": kept, "basket": basket, "rate": 0.8, "paid": 100 * paid, "alpha": 100.0, "top": [[100.0, 100 * paid]]}}


class Reading(unittest.TestCase):
    def test_counts_are_written_as_the_chain_reads_them(self):
        for n in (0, 63, 64, 100, 2**14 - 1, 2**14, 2**29):
            self.assertEqual(pc.Bytes(pc.compact(n)).compact(), n)

    def test_only_the_asked_subnet_is_added_up(self):
        entry = lambda n, amount: bytes(64) + b"".join(map(pc.compact, (n, amount, 0, 0, 0, 0))) + b"\1"
        raw = pc.compact(2) + b"\1" * 32 + pc.compact(3) + entry(5, 700) + entry(6, 999) + entry(5, 30) + b"\2" * 32 + pc.compact(0)
        self.assertEqual(pc.stakes("0x" + raw.hex(), 5), {"0x" + "01" * 32: 730, "0x" + "02" * 32: 0})
        with self.assertRaises(ValueError):
            pc.stakes("0x" + raw.hex() + "00", 5)

    def test_a_partly_refused_request_asks_again_for_the_rest_only(self):
        reply = lambda *items: mock.Mock(status_code=200, json=lambda: list(items))
        good = lambda i: {"id": i, "result": f"r{i}"}
        bad = lambda i: {"id": i, "error": {"code": -32004, "message": "later"}}
        past = pc.Past()
        with mock.patch.object(pc.time, "sleep"), mock.patch.object(past.session, "post", side_effect=[reply(good(2), bad(0), bad(1)), reply(good(1), good(0))]) as post:
            self.assertEqual(past.many([("m", k) for k in "abc"]), ["r0", "r1", "r2"])
        self.assertEqual([[x["id"] for x in call.kwargs["json"]] for call in post.call_args_list], [[0, 1, 2], [0, 1]])
        self.assertEqual(past.waited, 20)

    def test_payments_are_followed_back_to_the_removal(self):
        pot, a, b = "0x" + pc.account(5).hex(), "0x" + "0a" * 32, "0x" + "0b" * 32
        send = lambda who, amount, source=pot: {"phase": "end", "event": ("Balances", [("Transfer", {"from": source, "to": who, "amount": amount})])}
        gone = lambda n: {"phase": "end", "event": ("SubtensorModule", [("NetworkRemoved", [n])])}
        chain = {100: [send(b, 9)], 101: [send(b, 77), gone(5), send(a, 1)], 103: [send(a, 3), send(a, 50, b), send("0x6d6f646c" + "00" * 28, 8)], 104: [gone(6)], 114: [send(b, 4)]}
        past = mock.Mock(events=lambda blocks: {x: chain.get(x, []) for x in blocks})
        self.assertEqual(pc.payments(past, 5, 114), (101, [(101, a, 1), (103, a, 3), (114, b, 4)]))


class Rules(unittest.TestCase):
    def test_selling_the_shared_funds_lowers_the_payout(self):
        early = removal()["early"]
        self.assertAlmostEqual(pc.ahead(early, 0, 1000), 0.8)
        self.assertAlmostEqual(pc.ahead(early, 500, 1000), 400 / 500)  # half the TAO is sold for, half the claims are gone
        self.assertAlmostEqual(pc.ahead(early, 125, 1000), 640 / 875)
        self.assertAlmostEqual(pc.ahead(early | {"born": 200}, 125, 1000), 640 / (875 + 625))
        self.assertAlmostEqual(pc.ahead(early | {"more": [200, 0, 0]}, 0, 1000), 1.0)

    def test_misses_count_against_a_rule(self):
        rows = [removal(n=k) for k in range(1, 20)] + [removal(paid=0.7, n=30)]
        got = pc.score(rows)
        self.assertEqual((got["removals"], got["right"], got["ahead"]["right"]), (20, 19, 19))
        self.assertTrue(got["passes"] and got["ahead"]["passes"])
        rows[0] = removal(paid=0.7, n=1)
        self.assertFalse(pc.score(rows)["ahead"]["passes"])

    def test_removals_seen_before_the_rule_are_kept_apart(self):
        seen = removal(n=57) | {"paid_until": 9557518}
        got = pc.score([seen, removal(n=86), removal()])
        self.assertEqual((got["removals"], got["already_seen"]), (1, [2, 2]))

    def test_a_removal_that_paid_nobody_is_a_miss(self):
        r = removal()
        r["real"] |= {"alpha": 0, "paid": 0, "top": []}
        self.assertEqual((pc.third(r), pc.second(r)["total"]), (float("inf"), float("inf")))


class TestReport(unittest.TestCase):
    """Made-up removals: the report and the page must say pass or fail as the numbers do."""

    def rows(self, wrong):
        rng, out = np.random.default_rng(4), []
        for k in range(40):
            early = {"tao": 1e12 * rng.uniform(1, 9), "alpha": 1e15 * rng.uniform(1, 3), "protocol": 1e14, "quote": rng.uniform(.4, .6), "born": k % 2, "newer": 0, "more": [0, 0, 0]}
            basket, staked = (k % 3) * 2e4, rng.uniform(5e5, 2e6)
            rate = pc.ahead(early, basket, staked + basket)
            alpha, paid = staked * .9, staked * .9 * rate * (1.01 if k < wrong else 1)
            out.append({"netuid": k + 1, "removed": 9_000_000 + k, "paid_until": 9_000_009 + k, "early": early, "pool": {"held": staked * 1.4e9, "alpha": early["alpha"] + (basket + 1234 * (k == 1)) * 1e9}, "rate": rate, "said": paid, "total": paid,
                        "top": [{"said": 1, "paid": 1}], "price": {"0": rate, "1": rate, "7": rate * (.5 + k / 40), "30": None if k < 5 else rate},
                        "real": {"kept": staked + basket, "staked": staked, "basket": basket, "rate": rate, "paid": paid, "alpha": alpha, "top": [[1, rate]]}})
        return out

    def test_it_says_pass_or_fail_as_the_numbers_do(self):
        for wrong, says in ((2, "Passed"), (3, "Failed")):
            rows = self.rows(wrong)
            saved = {"summary": {"asked": 41, "first": pc.summary(rows), "second": pc.score(rows)}, "rows": rows}
            text = payout_report.report(json.loads(json.dumps(saved)))
            line = next(x for x in text.splitlines() if x.startswith("| Third"))
            self.assertIn(f"{40 - wrong} of 40", line)
            self.assertIn(says, line)
            self.assertIn("40 of 41 removals could be read", text)
            self.assertEqual(sum(x.count("| 0.9901% |") for x in text.split("Where the third")[1].split("##")[0].splitlines()), wrong)
            self.assertIn(f"| 7 days before | 40 | {np.median([r['real']['paid'] / r['real']['alpha'] / r['price']['7'] for r in rows]):.0%} |", text)
            self.assertIn("| 30 days before | 35 |", text)
            self.assertEqual([x.split("|")[-2].strip() for x in text.splitlines() if "| 0.9901% |" in x], ["0", "1,234", "0"][:wrong])
