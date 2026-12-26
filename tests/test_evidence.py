import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from radar import evidence, miners, subnets_page

RULES = {"PREREGISTRATION.md": "dab59d02477ac44a034711aa2ab68297b23da9f892941e908bcf92684be31865",
         "RACE_TEST.md": "5f8b70674702acef23adfc560440dd5122b647d193ba263adc7607f4681abc6b",
         "MINERS_TEST.md": "7f91a8bc65e382099011511a8e99ba61a518e78e5082cbbf4f99ef675bebb155",
         "DISTANCE_TEST.md": "0c6a1beb71a34a27947da7caef363664eedd2cae0702ba37cae83995676541f9",
         "SUBNET_BACKTEST.md": "6f3c00b436500317a7960089b680d2660f70c67cffc13b59f3a884afe31bf9f6"}


class Evidence(unittest.TestCase):
    def test_logs_are_whole_and_written_by_the_code_beside_them(self):
        for name in evidence.LOGS:
            self.assertGreater(evidence.check(name), 0)

    def test_rules_are_unchanged(self):
        for name, want in RULES.items():
            self.assertEqual(evidence.sha((evidence.HERE / "docs" / name).read_bytes()), want, name)

    def test_a_clone_without_our_files_still_tells_the_whole_past(self):
        with tempfile.TemporaryDirectory() as empty, mock.patch.object(subnets_page, "ROOT", Path(empty)), mock.patch.object(miners, "HOME", Path(empty)):
            told = subnets_page.history()
        self.assertEqual((told["past"]["right"], told["past"]["total"]), (68, 68))
        self.assertEqual((told["payout"]["ahead"]["right"], told["payout"]["removals"]), (58, 61))
        self.assertTrue(told["stopped"]["good"] and told["paid"]["dots"] and told["sealed"]["list"] and told["checked"]["tried"])

    def test_past_subnet_checks_say_what_the_readme_says(self):
        load = lambda name: json.loads((evidence.OUT / "subnets" / name).read_text())
        pushed = [r for r in load("handovers.json") if r.get("rank") is not None]
        self.assertEqual((len(pushed), sum(r["rank"] == 1 for r in pushed)), (68, 68))
        prices = load("prices.json")
        known = [r for r in prices["rows"] if r["said"]]
        self.assertEqual((len(known), sum(r["said"] == r["paid"] for r in known), prices["unknown"]), (36, 36, 4))

    def test_the_projection_scores_follow_from_its_cases(self):
        saved = json.loads((evidence.OUT / "subnets" / "backtest.json").read_text())
        for days, score in saved["score"].items():
            rows = [r for r in saved["cases"] if r["days"] == int(days)]
            self.assertEqual((len(rows), score["cases"], score["pass"]), (68, 68, False))
            for who in ("today", "projected"):
                places = [r[who] for r in rows]
                self.assertEqual((sum(x == 1 for x in places), sum(x <= 5 for x in places)), (score[who]["first"], score[who]["five"]))
                self.assertAlmostEqual(sum(places) / 68, score[who]["mean"])
        said = (evidence.HERE / "docs" / "SUBNET_BACKTEST_RESULT.md").read_text(encoding="utf8")
        for days, s in saved["score"].items():
            t, q = s["today"], s["projected"]
            row = f"| {days} days | {t['first']} | {q['first']} | {t['five']} | {q['five']} | {t['mean']:.1f} | {q['mean']:.1f} | {s['gap'][0]:.2f} to {s['gap'][1]:+.2f} |"
            self.assertIn(row, said)

    def test_an_edited_entry_is_caught(self):
        real = evidence.OUT
        with tempfile.TemporaryDirectory() as folder:
            try:
                evidence.OUT = Path(folder)
                shutil.copytree(real / "first-log", evidence.OUT / "first-log")
                path = evidence.OUT / "first-log" / "log.jsonl"
                lines = path.read_text().splitlines()
                row = json.loads(lines[1])
                row["expected_24h"] += 0.001
                lines[1] = json.dumps(row, sort_keys=True)
                path.write_bytes(("\n".join(lines) + "\n").encode())
                with self.assertRaises(ValueError):
                    evidence.check("first-log")
            finally:
                evidence.OUT = real


if __name__ == "__main__":
    unittest.main()
