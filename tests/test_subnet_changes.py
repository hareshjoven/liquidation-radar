import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from radar import subnet_changes as changes
from radar.subnets import Network

A = "{http://www.w3.org/2005/Atom}"


def network(slow, block=1_000_000, limit=20, ids=None, born=None, name=None, started=None, immunity=1000):
    n = len(slow)
    one = np.ones(n)
    return Network(block=block, limit=limit, immunity=immunity, gap=100, last_lock=100.0, last_lock_block=block - 50, lock_fall=1000, min_lock=1.0,
                   weight=0.0003, fresh_from=0, netuid=np.array(ids or range(1, n + 1)), name=name or [f"net{k}" for k in ids or range(1, n + 1)], tao=1000 * one,
                   alpha=1e5 * one, held=1e5 * one, basket=0 * one, protocol=0 * one, quote=.5 * one, slow=np.array(slow, float),
                   born=np.array(born or [1000 + k for k in range(n)], float), started=np.array(started or [2000] * n, float), halving=201_600 * one)


def told(*nets):
    """Kinds and numbers of what each reading after the first adds, with the state saved and loaded between them as it is on the site."""
    state, out = None, []
    for t, net in enumerate(nets):
        new = changes.advance(state and json.loads(json.dumps(state)), net, 1000 + t)
        out.append([(e["kind"], e["id"]) for e in new["entries"] if e["block"] == net.block])
        state = new
    return out[1:], state


class Changes(unittest.TestCase):
    base = [.01, .02, .03, .04]

    def test_nothing_changed_says_nothing(self):
        self.assertEqual(told(network(self.base), network(self.base, 1_000_300))[0], [[]])

    def test_a_new_first_place_and_the_one_that_left_it(self):
        out, state = told(network(self.base), network([.025, .02, .03, .04], 1_000_300))
        self.assertEqual(sorted(out[0]), [("first", 2), ("left", 1)])
        entry = next(e for e in state["entries"] if e["kind"] == "first")
        self.assertIn("from net1 (1)", entry["text"])
        self.assertFalse(next(e for e in state["entries"] if e["kind"] == "left")["main"])

    def test_two_level_prices_do_not_flap(self):
        readings = [network([.02 * (1 + .001 * (-1) ** k), .02, .03, .04], 1_000_000 + k) for k in range(12)]
        self.assertEqual(told(*readings)[0], [[]] * 11)
        slow = [network([.01 + .002 * k, .02, .03, .04], 1_000_000 + k) for k in range(12)]
        self.assertEqual(sum(told(*slow)[0], []).count(("first", 2)), 1)

    def test_two_zero_prices_go_by_age(self):
        out, _ = told(network([.5, 0], born=[1000, 5000]), network([0, 0], 1_000_300, born=[1000, 5000]))
        self.assertIn(("first", 1), out[0])

    def test_a_number_taken_over_is_a_removal_and_a_newcomer(self):
        out, state = told(network(self.base, limit=4), network([0, .02, .03, .04], 1_000_300, limit=4, born=[1_000_200, 1001, 1002, 1003], name=["fresh", "b", "c", "d"], started=[np.nan, 2000, 2000, 2000]))
        self.assertEqual(sorted(out[0]), [("first", 2), ("new", 1), ("removed", 1)])
        gone = next(e for e in state["entries"] if e["kind"] == "removed")
        self.assertEqual((gone["title"], gone["born"]), ("net1 (1) was removed", 1000))
        self.assertIn("The next registration can remove it", next(e for e in state["entries"] if e["kind"] == "first")["text"])

    def test_the_removed_keep_a_feed(self):
        _, state = told(network(self.base), network(self.base[1:], 1_000_300, ids=[2, 3, 4], born=[1001, 1002, 1003]))
        with tempfile.TemporaryDirectory() as folder:
            changes.write(state, Path(folder), "https://site.example")
            self.assertIn("net1 (1) was removed", (Path(folder) / "1.xml").read_text(encoding="utf8"))
            self.assertEqual(len(list(Path(folder).glob("*.xml"))), 5)

    def test_protection_trading_and_a_full_network(self):
        born, wait = [1000, 1001, 1002, 999_500], [2000, 2000, 2000, np.nan]
        before = network([.01, .02, .03, 0], limit=5, born=born, started=wait)
        after = network([.01, .02, .03, .015], 1_000_600, limit=4, born=born, started=[2000, 2000, 2000, 1_000_100])
        out, state = told(before, after, network(self.base, 1_000_900, limit=5, born=born))
        self.assertEqual(sorted(out[0]), [("full", 1), ("open", 4), ("started", 4)])
        self.assertIn("2nd place of 4", next(e for e in state["entries"] if e["kind"] == "open")["text"])
        self.assertEqual(out[1], [("room", 1)])

    def test_bands_are_told_once_and_only_to_the_subnet(self):
        line = [.01 * (k + 1) for k in range(15)]
        at = lambda place, block: network(line[:14] + [.01 * place - .005], 1_000_000 + block)
        out, state = told(at(15, 1), at(10, 2), at(11, 3), at(12, 4), at(13, 5), at(4, 6), at(6, 7), at(7, 8), at(15, 9))
        mine = [[k for k, n in step if n == 15] for step in out]
        self.assertEqual(mine, [["near"], [], [], ["away"], ["near"], [], ["away"], ["away"]])
        self.assertFalse(any(e["main"] for e in state["entries"] if e["kind"] in ("near", "away")))

    def test_an_older_block_is_refused(self):
        with self.assertRaises(ValueError):
            told(network(self.base), network(self.base))

    def test_hostile_names_stay_text(self):
        name = ["</title><script>x</script>&\"'", "a\x00\x1b\u202eb\n\n<b>", "x" * 500, "\u200b"]
        _, state = told(network(self.base, name=name), network(self.base[::-1], 1_000_300, name=name))
        for n in (None, 1, 2, 3, 4):
            text = changes.atom(state, "https://site.example", n)
            root = ET.fromstring(text)
            self.assertNotIn("<script", text)
            self.assertNotRegex(text, "[\x00-\x09\x0b-\x1f\u200b\u202e]")
            self.assertTrue(all(len(x.text) < 90 for x in root.iter(A + "title")))
        self.assertEqual(changes.clean(name[1]), "ab <b>")
        self.assertIn("Subnet 4 (4)", changes.atom(state, "https://site.example", 4))

    def test_feeds_are_valid_and_marks_never_change(self):
        _, state = told(network(self.base), network([.025, .02, .03, .04], 1_000_300))
        first = ET.fromstring(changes.atom(state, "https://site.example"))
        for tag in ("id", "title", "updated"):
            self.assertEqual(len(first.findall(A + tag)), 1)
        ids = [e.find(A + "id").text for e in first.iter(A + "entry")]
        self.assertEqual(len(ids), len(set(ids)))
        later = changes.advance(json.loads(json.dumps(state)), network([.025, .02, .03, .01], 1_000_600), 5000)
        self.assertTrue(set(ids) < {e.find(A + "id").text for e in ET.fromstring(changes.atom(later, "https://site.example")).iter(A + "entry")})


if __name__ == "__main__":
    unittest.main()
