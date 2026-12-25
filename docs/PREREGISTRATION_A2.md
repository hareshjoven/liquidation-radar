# Amendment A2: price source

Written on 25 December 2026 (SGT) before the first record that uses it. It is a separate file, so
`docs/PREREGISTRATION.md` and its hash stay as they were. Every record in the new log stores the hash of both.

## Why

The first log takes five-minute prices from Binance Vision. Its Dataset Terms v1.1 allow non-commercial research,
non-monetised education and open evaluation. They do not mention a contest with cash prizes, so we do not rely on them.

## What was seen before writing this

- The hourly records of the first log written so far. None was compared with an outcome.
- The H3 result (dropped).
- Pool prices against the Chainlink prices Aave uses, hourly over 30 days (721 points): the median gap is at most 0.06%
  for six assets and -0.55% for gold. The largest five-minute moves appear in all assets together on known crash days.
- No position's outcome.

## What changes

- **Prices.** Read from Ethereum state every five minutes: Uniswap v3 `slot0` for ETH, BTC, LINK, AAVE, UNI and gold (PAXG),
  Curve TriCRV `last_prices` for CRV. The pool addresses are in `radar/pools.py`.
- **Sampling.** Each grid time uses the block estimated from exact timestamps every 1,000 blocks. A sample more than 60 seconds off is
  dropped and the last good one is carried for at most one hour. Any longer gap stops the record.
- **Dollar conversion.** The pools quote USDC, so Aave's USDC price converts to dollars. It was USDT before.
- **Time.** Records are made at 20 minutes past the hour, in a new log (`data/forward_pools`).

## What stays

The forecaster, both baselines, their constants, the metrics, the clipping and the pass rules. Nothing was refitted or retuned.
H3 stays dropped and is not run again.

## Which log counts

- The new log is the sample for H1, H2 and H4, from its first record to 17 January 2027 00:00 UTC, counting rows whose
  horizon ends by then.
- The first log keeps running and is scored once under its own rules at the same time.
- **Both verdicts are published, whatever they say.** If they disagree, the headline is the worse one.

## Known limit

PAXG trades about 0.5% away from the gold price Aave uses. That is more than the 0.3% oracle step, so the model lets the oracle
move to the pool price in the first step. It affects gold positions only and was also true of the first log.
