# How H2 and H4 will be computed

Written 25 December 2026 (SGT). The new log had one record and nothing had been compared with an outcome. The plan
(`PREREGISTRATION.md`) and amendment A2 fix the samples, metrics and pass rules. This file only fills in details they left open.
Code: `radar/score_prices.py`.

## H2, barrier odds

- Blocks divisible by 25, after the forecast block and up to the last block of the horizon. The final partial step is not read.
- Token amounts and thresholds stay as saved in the record. Interest during the horizon is ignored.
- Aave: `getAssetPrice`. Compound: `getPrice` of the feed saved in the record, in the market's own quote asset. A common quote
  factor does not change which side of 1 the health factor is on.
- A feed that does not answer keeps its last answer. A held asset with no answer at all stops the score.
- The "too little data" rule of H1 applies to crossings: under 30 accounts or under 5 days is inconclusive.

## H4, price forecaster

- The forecast is rebuilt from the prices known at the record's time, with the record's block as the seed: the same 4,000 paths.
- Outcome: the change from the last known five-minute price to the price 24 hours later, in basis points.
- CRPS of a set of draws: mean |x - y| minus half the mean |x - x'|, over all pairs.
- The random walk is the GBM baseline of H1: 365-day volatility, no drift in the log, at 4,000 evenly spaced quantiles.
- A record whose outcome price is missing is left out and counted in the result.
