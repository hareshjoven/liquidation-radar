# Race model: rules written before the test

Written 25 December 2026 (SGT), before the model was fitted and before any held-out result existed.

## Idea

The replay (`docs/H3_RESULT.md`) showed that counting crossed positions overstates real liquidations 1.9 to 3.3 times. Price-only odds
treat a borrower as frozen for 24 hours. The race model adds the owner: on every simulated price path, the chance that the
owner acts first (repays, tops up, borrows more, withdraws) depends on the health factor along that path. Formula: top of `radar/race.py`.

## Seen before writing

- Daily liquidated totals for the past 12 months and the hourly totals of 5-6 February and 4 December 2026 (from the replay).
- No match between a past book and later owner actions or liquidations.

## Data

- Aave v3 core on Ethereum, debt of at least $1,000, health factor at least 1. One book every 8,700 blocks (about 29 hours) from
  block 24,300,000 to 26,690,000: 275 books. Each book is read from archive state and its debt must match the protocol's total.
- Owner actions: `Supply`, `Withdraw`, `Borrow`, `Repay`. Outcome: a `LiquidationCall` for the account within 24 hours (7,200 blocks).
- Prices: the pools of amendment A2. The asset-to-factor map is one fixed map from December 2026 (it uses no outcomes).

## Split

- **Fit:** books before 1 September 2026. The last fit book ends more than 24 hours before the first test book.
- **Test:** books from 1 September 2026 on. Opened once, after the code and the fitted numbers are saved and hashed.
- Forecasts for a book use only prices before it.

## Methods compared on the test books

1. `radar`: the current price-only odds (4,000 paths). 2. `clim` and 3. `gbm`: its baselines.
4. `platt`: `radar` recalibrated on the fit books (logit, floor 1/8000). This separates "the odds were too high" from "the race helps".
5. `boost`: LightGBM on the fit books, given the radar odds, health, distance, debt, volatility and the same account activity.
6. `race`: 2,000 paths, everything fitted on the fit books only.

## Score and verdict

Mean log loss at 24 h with probabilities clipped to [1/8000, 1 - 1/8000], as in H1. Intervals: 10,000 bootstrap draws of whole books in
blocks of five neighbouring books (seed 0).

- **Pass:** `race` has a lower log loss than all of `radar`, `clim`, `gbm` and `platt`, and each 95% interval of the difference excludes zero.
- **Strong pass:** the same against `boost`.
- Otherwise it fails, is not used for headline odds, and the failure is shown on the dashboard.
- Reported next to it: Brier score, expected against observed liquidations, a reliability table, the result without the three
  books with the most liquidations.

Choices inside the fit period (knots, number of paths, features) may be made with fit books only. Every version tried is listed in the result note.
After a pass the race odds are logged hourly next to the radar odds, and H1 is still judged on the radar odds alone.
