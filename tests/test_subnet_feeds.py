import unittest

from radar import subnet_feeds as feeds

SEATS = {1: "5AAAAAbbbb", 2: "5BBBBBcccc", 3: "5CCCCCdddd"}


def row(uid, short, block, text):
    return [uid, short, "2026-12-01", "00:00:01", block, 0, 1000.0, text]


class Feeds(unittest.TestCase):
    def test_a_known_key_gives_its_known_address(self):
        alice = bytes.fromhex("d43593c715fdd31c61141abd04a99fd6822c8558854ccde39a5684e7a56da27d")
        self.assertEqual(feeds.address(alice), "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY")

    def test_only_the_newest_open_portfolio_of_a_seated_manager_counts(self):
        book = [row(1, "5AAAAA", 100, "{'_':0,4:0.5,7:0.5}"), row(1, "5AAAAA", 7300, "{'_':0,4:0.25,9:0.05,8:0}"), row(1, "5AAAAA", 9000, "delayed_view_sha1sum_00"),
                row(2, "5BBBBB", 7300, "{'4':0.75}"), row(3, "5XXXXX", 7300, "{4:1.0}"), row(3, "5CCCCC", 1_790_000_000, "{4:1.0}")]
        got = feeds.portfolios(book, SEATS, 14_500)
        self.assertEqual((got["count"], got["sealed"], got["newest"]), (2, 1, 1.0))
        self.assertEqual(got["hold"], {4: [2, 0.5], 9: [1, 0.025]})

    def test_a_changed_layout_is_an_error_not_an_empty_answer(self):
        with self.assertRaises(ValueError):
            feeds.portfolios([row(1, "5AAAAA", 100, "[[4, 0.5]]")], SEATS, 14_500)

    def test_the_risk_feed_is_cut_to_what_the_page_shows(self):
        one = {"output": "max_drawdown", "horizon_seconds": 432000, "median": 716, "mad": 1, "n_submitters": 42}
        feed = {"payload": {"as_of": "2026-12-24", "subnets": [{"netuid": 3, "tier": "A", "consensus": [one, one | {"output": "liquidity_depth"}]}]}}
        self.assertEqual(feeds.forecasts(feed)["subnets"][0]["consensus"], [{k: one[k] for k in ("output", "horizon_seconds", "median", "n_submitters")}])

    def test_only_whole_days_of_customer_use_are_averaged(self):
        rented = {"throughput": {"daily": [{"day": f"2026-12-{d:02}", "gmv_usd": 100.0 * d} for d in range(1, 8)]}}
        used = [{"date": f"2026-12-{d:02}", "usd_amount": 5.0} for d in range(1, 8) for _ in range(2)]
        got = feeds.customers(rented, used, "2026-12-07")
        self.assertEqual(got["51"], {"from": "2026-12-01", "to": "2026-12-06", "days": 6, "usd": 350})
        self.assertEqual(got["64"], {"from": "2026-12-02", "to": "2026-12-06", "days": 5, "usd": 10})

    def test_odd_customer_figures_are_refused(self):
        good = [(f"2026-12-{d:02}", 1.0) for d in range(1, 8)]
        for bad in (("yesterday", 1.0), ("2026-12-03", -1.0), ("2026-12-03", float("nan"))):
            with self.assertRaises(ValueError):
                feeds.whole_days(good + [bad], "2026-12-08", False)
        with self.assertRaises(ValueError):
            feeds.whole_days(good, "2026-12-04", False)


if __name__ == "__main__":
    unittest.main()
