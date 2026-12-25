# Do the miners of subnet 123 know something our forecast does not?

Written 25 December 2026, before any miner forecast was compared with an outcome. Changes go in a new file.

## What is recorded
Bittensor subnet 123 (MANTIS) pays miners for forecasts. Each miner publishes an encrypted file and refreshes it about once a minute. The key is a future drand signature, so nobody using the public route can read a file before its time and everybody can afterwards. Locks run from seconds to one week.

Once an hour, at minute 40, `radar/miners.py` saves every file refreshed in the last 15 minutes and adds the SHA-256 of the batch to a hash chain. Files are opened after their round is published. The saved file therefore comes before the outcome, whoever checks it.

## What is scored
Two forecasts, each a probability for five ranges of the coming return:

- ETH over 1 hour (`ETHLBFGS`)
- BTC over 6 hours (`BTCLBFGS`)

The ranges are the subnet's own: below -2, -2 to -1, -1 to 1, 1 to 2, above 2 standard deviations. The deviation is that of past returns of the same length over the trailing 60 hours. Prices are Binance five-minute closes, starting with the first close after the batch was saved.

**Ours:** the share of the radar's 4,000 paths in each range, using prices up to the same moment, plus half a path per range.

**Crowd:** for each miner take the log of its five probabilities (floored at 0.001), subtract that miner's own average over its earlier batches (at least 24), and centre it. This removes habitual bias, which matters because the subnet scores ranges as if they were equally common. Identical forecasts count once. The crowd's view is the median over miners, at least three.

**Combined:** ours x exp(a x crowd view), rescaled to sum to one. The weight `a` is between 0 and 2 and is refitted each UTC day on earlier days only, from the fifth day on.

## Verdict
Batches from the start of the log to 10 January 2027 00:00 UTC. Scored once, after 17 January 2027 01:00 UTC, when the last one-week lock has opened.

- **Pass**, separately for ETH and BTC: the combined forecast has a lower average log loss than ours, and the 95% interval of the difference (10,000 resamples of whole days) excludes zero.
- **Usable live** is a second, separate result: the same test with only miners whose files open within two minutes of being saved.
- That is four tests. All four are published. With about two weeks of data a small real edge could be missed, so a failure means "not shown", not "absent".

Until then the page may show opened forecasts, marked as unscored. They do not touch the liquidation odds.
