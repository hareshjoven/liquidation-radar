import gzip
import hashlib
import json
import random
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import numpy as np

from radar import facts, payout_rules, subnets
from radar.deck import network

CAPS = [0.01, 0.2, 0.5, 3]
PAGE, CHAIN = Path("dashboard/subnets.html"), Path("tests/fixtures/subnets.json.gz")
BLOCKS = [0, 3600, 50_400, 216_000, 432_000]
LETTERS = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def address(key: bytes, kind: int = 42) -> str:
    body = bytes([kind]) + key
    n, out = int.from_bytes(body + hashlib.blake2b(b"SS58PRE" + body).digest()[:2], "big"), ""
    while n:
        n, k = divmod(n, 58)
        out = LETTERS[k] + out
    return out


def compact(n: int) -> bytes:
    for bits, mode in ((6, 0), (14, 1), (30, 2)):
        if n < 1 << bits:
            return (n << 2 | mode).to_bytes(1 << mode, "little")
    size = max((n.bit_length() + 7) // 8, 4)
    return bytes([size - 4 << 2 | 3]) + n.to_bytes(size, "little")


def stake_list(rows: list[tuple[int, int]]) -> str:
    """The chain's own layout: hotkey, coldkey, subnet, stake, locked, two emissions, drain, registered."""
    each = (b"\x01" * 32 + b"\x02" * 32 + b"".join(map(compact, (n, a, 5, 70_000, 2**40, 0))) + b"\x01" for n, a in rows)
    return "0x" + (compact(len(rows)) + b"".join(each)).hex()


rng = random.Random(7)
KEYS = [bytes(32), b"\xff" * 32] + [rng.randbytes(32) for _ in range(40)]
WRONG = [address(KEYS[5])[:-1] + ("a" if address(KEYS[5])[-1] != "a" else "b"), address(KEYS[6], 0), address(KEYS[7])[:-1], "", "0x" + "ab" * 32, "1" * 64, "z" * 64]
STAKES = [[], [(0, 4_379_956)], [(121, 320_373_732_442_601), (121, 435_961_068_305), (7, 0), (3, 63), (4, 64), (5, 16_383), (6, 16_384), (8, 2**30 - 1), (9, 2**30), (300, 2**52)]]
STAKES.append([(n % 160, rng.randrange(10**15)) for n in range(400)])


@unittest.skipUnless(shutil.which("node") and PAGE.exists(), "needs node and a built page")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        saved = json.loads(gzip.decompress(CHAIN.read_bytes()))
        cls.sold = [0.0 if v is None else v * rng.choice([0, 1e-6, 1e-3, 0.1, 1, 5]) for v in saved["record"]["alpha"]]
        cls.pushes = [(i, rng.choice([-0.3, -0.03, -0.001, 0, 0.001, 0.01, 0.1, 1]) * saved["record"]["tao"][i], rng.choice(BLOCKS[1:])) for i in range(len(cls.sold)) for _ in range(4)]
        cls.climbs = [(i, rng.randrange(1, 60), rng.choice(BLOCKS[1:])) for i in range(len(cls.sold)) for _ in range(4)]
        more = {"caps": CAPS, "push": cls.pushes, "climb": cls.climbs, "blocks": BLOCKS, "addresses": [address(k) for k in KEYS] + WRONG, "stakes": [stake_list(r) for r in STAKES], "sold": cls.sold}
        run = subprocess.run(["node", "tests/subnet_math.js", str(PAGE)], input=json.dumps(saved["raw"] | more), capture_output=True, encoding="utf8", check=True)
        cls.page, cls.rec = json.loads(run.stdout), saved["record"]
        cls.net = network(cls.rec)

    def test_the_page_script_is_valid(self):
        for script in re.findall(r"<script>(.*?)</script>", PAGE.read_text("utf8"), re.S):
            check = subprocess.run(["node", "--check", "-"], input=script.encode(), capture_output=True)
            self.assertEqual(check.returncode, 0, check.stderr.decode()[-300:])

    def test_the_browser_decodes_the_chain_as_python_does(self):
        for k, v in self.rec.items():
            if k in ("time", "name", "id", "loans"):
                continue
            np.testing.assert_allclose(np.array(self.page["s"][k], float), np.array(v, float), rtol=1e-6, atol=1e-9, err_msg=k)
        self.assertEqual(self.page["s"]["id"], self.rec["id"])
        self.assertEqual(self.page["s"]["name"], self.rec["name"])
        got = {n: r | {"short": sorted(r["short"]), "long": sorted(r["long"])} for n, r in self.page["s"]["loans"].items()}
        self.assertEqual(got, self.rec["loans"])
        self.assertGreater(sum(len(r["short"]) + len(r["long"]) for r in got.values()), 20)

    def test_the_browser_gets_the_same_answers(self):
        n, p = self.net, self.page
        np.testing.assert_allclose(p["price"], n.price, rtol=1e-6)
        np.testing.assert_allclose(p["payout"], subnets.payout(n), rtol=1e-6)
        np.testing.assert_allclose(p["stay"], [subnets.payout(n, (n.held[i] - n.basket[i]) * 0.3)[i] for i in range(n.count)], rtol=1e-6)
        for i, got in enumerate(p["rush"]):
            if got is not None:
                self.assertAlmostEqual(got, subnets.rush(n, i), places=6)
        for got, rules in zip(p["lure"], (payout_rules.older(n), payout_rules.newer(n))):
            want = n.price / subnets.payout(rules)
            np.testing.assert_allclose([v for v in got if v is not None], [w for v, w in zip(got, want) if v is not None], rtol=1e-6)
        self.assertEqual(p["soonest"], subnets.soonest(n))
        for k, b in enumerate(BLOCKS):
            self.assertAlmostEqual(p["lock"][k], subnets.lock_cost(n, b), places=5)
            slow = subnets.ahead(n, b)
            if b:
                self.assertEqual(p["feared"][k], subnets.feared(n, b).tolist())
            np.testing.assert_allclose(p["ahead"][k], slow, rtol=1e-6)
            self.assertEqual(p["queue"][k], n.netuid[subnets.queue(n, n.block + b, slow)].tolist())
            sold = [subnets.needed(n, i, b)[2] for i in range(n.count)]
            np.testing.assert_allclose(p["needed"][k], [-1 if v == np.inf else v for v in sold], rtol=1e-4, atol=1e-4)

    def test_the_browser_finds_the_same_reach_of_shorts(self):
        n, month = self.net, 30 * subnets.DAY
        self.assertGreater(n.short_limit, 0)
        for k, cap in enumerate(CAPS):
            np.testing.assert_allclose(self.page["shorted"][k], subnets.shorted(n, cap), rtol=1e-9)
            self.assertEqual([tuple(r) for r in self.page["fallen"][k]], subnets.fallen(n, month, cap))
        want = [subnets.short_limit_for_last(n, i, month) for i in range(n.count)]
        np.testing.assert_allclose(self.page["lastBy"], [-1 if v == np.inf else v for v in want], rtol=1e-6, atol=1e-9)

    def test_the_submission_numbers_follow_from_the_page(self):
        plans = [{"days": 25.5, "total": 9000.0}, {"days": 35.0, "total": 17.4}, {"days": 40.0, "total": 17.0}]
        got, p, s = facts.facts({"record": self.rec, "cost": {"plans": plans}}), self.page, self.page["s"]
        on = [i for i, v in enumerate(p["rush"]) if v is not None and s["held"][i] > s["basket"][i]]
        new = [i for i in on if s["born"][i] > s["fresh"]]
        older, newer = p["lure"]
        lost = sorted(place - then for _, place, then in p["fallen"][CAPS.index(s["bet"])])
        self.assertEqual((got["places taken"], got["trading subnets"], got["newer subnets"]), (len(s["id"]), len(on), len(new)))
        self.assertEqual(got["newer subnets where a rush has no brake"], sum(p["rush"][i] == 1 for i in new))
        self.assertEqual(got["subnets whose own rush puts them first within a week"], sum(p["feared"][BLOCKS.index(7 * subnets.DAY)]))
        self.assertEqual(got["older rule: buying late pays in"], sum(older[i] < 1 for i in on))
        self.assertEqual(got["older rule: a race to sell in"], sum(older[i] > 1 for i in on))
        self.assertEqual(got["newer rule: a race to sell in"], sum(newer[i] > 1 for i in on))
        self.assertEqual(got["our rule: neither problem in"], sum(older[i] <= 1 for i in on))
        self.assertEqual(got["payout over 1% off without the loans in"], sum(v > 0 and abs(b / v - 1) > 0.01 for b, v in zip(p["bare"], p["payout"])))
        self.assertEqual(got["largest fall by shorts alone"], f"{max(1 - a / b for a, b in zip(p['shorted'][CAPS.index(s['bet'])], p['price']) if b):.1%}")
        self.assertEqual((got["places lost to shorts, at most"], got["places lost to shorts, middle case"]), (lost[-1], lost[len(lost) // 2]))
        self.assertEqual(got["could be made the lowest at a limit of 200%"], sum(0 <= v <= 2 for v in p["lastBy"]))
        self.assertEqual(got["payout below the market price in"], sum(p["payout"][i] < p["price"][i] for i in on))
        line = sorted((i for i in range(len(s["id"])) if s["block"] >= s["born"][i] + s["immunity"]), key=lambda i: (s["slow"][i], s["born"][i]))
        self.assertAlmostEqual(got["held in the 20 subnets nearest the exit, $"], sum((s["held"][i] - s["basket"][i]) * p["price"][i] for i in line[:20]) * s["dollar"], delta=1)
        week = p["needed"][BLOCKS.index(7 * subnets.DAY)]
        self.assertEqual(got["a week of selling under $100,000 puts first"], sum(0 <= week[i] * s["dollar"] < 1e5 for i in line[1:]))
        self.assertEqual((got["first removal in a rush, TAO"], got["first removal with patience, TAO"], got["days that takes"]), (9000, 17, 35))

    def test_a_push_lands_where_python_says(self):
        n, seen = self.net, set()
        for (i, tao, b), got in zip(self.pushes, self.page["push"], strict=True):
            if not n.protected(n.block + b)[i]:
                self.assertEqual(got, subnets.place(n, i, tao, b)[0], (i, tao, b))
                seen.add(got)
        self.assertGreater(len(seen), 20)
        for (i, others, b), got in zip(self.climbs, self.page["climb"], strict=True):
            want = subnets.climb(n, i, others, b)
            self.assertAlmostEqual(got, -1 if want == np.inf else want, delta=1e-4 * max(1, abs(got)))

    def test_a_wallet_address_is_read_or_refused(self):
        self.assertEqual(self.page["accounts"], ["0x" + k.hex() for k in KEYS] + [None] * len(WRONG))

    def test_stakes_are_added_up_by_subnet(self):
        for got, rows in zip(self.page["stakes"], STAKES, strict=True):
            want = {}
            for n, a in rows:
                if a:
                    want[n] = want.get(n, 0) + a / 1e9
            got = dict(got)
            self.assertEqual(got.keys(), want.keys())
            for n in want:
                self.assertAlmostEqual(got[n], want[n], delta=1e-6)

    def test_selling_brings_what_python_says(self):
        n = self.net
        for i, (sold, got) in enumerate(zip(self.sold, self.page["sold"], strict=True)):
            if not np.isnan(n.started[i]) and sold:
                price = n.price[i] / (1 + sold / n.alpha[i]) ** (1 / n.quote[i])
                alpha, tao = subnets.sale(n, i, price)
                self.assertAlmostEqual(alpha / sold, 1, places=6)
                self.assertAlmostEqual(got, tao, delta=1e-6 * max(tao, 1e-3))


@unittest.skipUnless(shutil.which("node") and PAGE.exists(), "needs node and a built page")
class Card(unittest.TestCase):
    def test_the_card_for_other_sites(self):
        rec = json.loads(PAGE.read_text(encoding="utf8").split('id="data">')[1].split("</script>")[0])["record"]
        net = network(rec)
        line = [int(i) for i in subnets.queue(net, net.block, subnets.ahead(net, 0))]
        safe = next(i for i in range(net.count) if i not in line)
        nasty = '</b><img src=x onerror=alert(1)>"\''
        asks = [{"at": line[0]}, {"at": line[1]}, {"at": line[-1]}, {"at": safe}, {"at": line[1], "name": nasty}]
        run = subprocess.run(["node", "tests/subnet_card.js", str(PAGE)], input=json.dumps(asks), capture_output=True, encoding="utf8", check=True)
        first, second, last, new, hostile = json.loads(run.stdout)
        self.assertIn("First in line to be removed", first)
        self.assertIn(f"2nd of {len(line)} in line", second)
        self.assertIn(f"of {len(line)} in line", last)
        self.assertIn("Protected as a newcomer until", new)
        for text in (first, second, last):
            self.assertEqual(text.count("<rect"), len(line))
            self.assertEqual(text.count("var(--hot)"), 1)
        self.assertNotIn("var(--hot)", new)
        self.assertIn(f'href="https://example.org/subnets.html#{rec["id"][line[1]]}"', second)
        self.assertNotIn("<img", hostile)
        self.assertEqual(hostile.count("<"), second.count("<"))


if __name__ == "__main__":
    unittest.main()
