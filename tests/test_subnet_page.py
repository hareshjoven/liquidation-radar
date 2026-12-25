import json
import shutil
import subprocess
import unittest
from pathlib import Path

import numpy as np

from radar import subnets

PAGE, RAW, RECORD = Path("dashboard/subnets.html"), Path("data/subnets/raw.json"), Path("data/subnets/record.json")
BLOCKS = [0, 3600, 50_400, 216_000, 432_000]


@unittest.skipUnless(shutil.which("node") and PAGE.exists() and RAW.exists(), "needs node and a built page")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        saved = json.loads(RAW.read_text())
        run = subprocess.run(["node", "tests/subnet_math.js", str(PAGE)], input=json.dumps(saved | {"blocks": BLOCKS}), capture_output=True, encoding="utf8", check=True)
        cls.page, cls.rec = json.loads(run.stdout), json.loads(RECORD.read_text())["record"]
        r, a = cls.rec, lambda x: np.array([np.nan if v is None else v for v in x], float)
        cls.net = subnets.Network(r["block"], r["limit"], r["immunity"], r["gap"], r["last"], r["lastBlock"], r["fall"], r["min"], r["weight"], r["fresh"], a(r["id"]).astype(int), r["name"],
                                  a(r["tao"]), a(r["alpha"]), a(r["held"]), a(r["protocol"]), a(r["quote"]), a(r["slow"]), a(r["born"]), a(r["started"]), a(r["halving"]), r["dollar"])

    def test_the_browser_decodes_the_chain_as_python_does(self):
        for k, v in self.rec.items():
            if k in ("time", "name", "id"):
                continue
            np.testing.assert_allclose(np.array(self.page["s"][k], float), np.array(v, float), rtol=1e-6, atol=1e-9, err_msg=k)
        self.assertEqual(self.page["s"]["id"], self.rec["id"])
        self.assertEqual(self.page["s"]["name"], self.rec["name"])

    def test_the_browser_gets_the_same_answers(self):
        n, p = self.net, self.page
        np.testing.assert_allclose(p["price"], n.price, rtol=1e-6)
        np.testing.assert_allclose(p["payout"], subnets.payout(n), rtol=1e-6)
        self.assertEqual(p["soonest"], subnets.soonest(n))
        for k, b in enumerate(BLOCKS):
            self.assertAlmostEqual(p["lock"][k], subnets.lock_cost(n, b), places=5)
            slow = subnets.ahead(n, b)
            np.testing.assert_allclose(p["ahead"][k], slow, rtol=1e-6)
            self.assertEqual(p["queue"][k], n.netuid[subnets.queue(n, n.block + b, slow)].tolist())
            sold = [subnets.needed(n, i, b)[2] for i in range(n.count)]
            np.testing.assert_allclose(p["needed"][k], [-1 if v == np.inf else v for v in sold], rtol=1e-4, atol=1e-4)


if __name__ == "__main__":
    unittest.main()
