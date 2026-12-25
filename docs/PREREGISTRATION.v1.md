# Pre-registration

Written on 25 December 2026 before the first forward prediction was logged. Every line of the forward
ledger (`data/forward/ledger.jsonl`) stores the SHA-256 of this file, the SHA-256 of the code, the SHA-256
of its prediction file, and the SHA-256 of the ledger line before it. Changes are added under
"Amendments" with a date; nothing above that heading is edited.

## What was seen before writing this

- One full borrower census (block 26,701,810) and its health factors.
- A backtest of the price forecaster alone on 287 start times in the previous 150 days: "does ETH or BTC
  fall at least X% within 1 h / 24 h". Log loss was 77.5 against 99.6 (climatology) and 93.3 (GBM) at 1 h, and
  301.5 against 332.1 and 325.4 at 24 h (all times 1,000). The model was not tuned on this. It is a backtest, not evidence for the
  claims below.
- No prediction for a position had been compared with an outcome.

## H1. Position odds (main test)

- **Sample.** Hourly ledger rows from the first row to 17 January 2027 00:00 UTC whose horizon has fully passed.
  Positions on Aave v3 core and the six Compound v3 markets on Ethereum with debt of at least $1,000 and health
  factor at least 1 at prediction time. Missed hours stay missing.
- **Outcome.** 1 if the account has a `LiquidationCall` (Aave) or `AbsorbDebt` (Compound) event in that protocol
  in blocks after the prediction block and up to the horizon, otherwise 0.
- **Forecasts.** `radar`, and two baselines that see the same barrier: `clim` (how often the main price moved that
  far in the past 365 days) and `gbm` (driftless Brownian motion with 365-day volatility). For positions with
  several risky assets both baselines move them together.
- **Metric.** Mean log loss, probabilities clipped to [1/8000, 1 - 1/8000] for all three. Brier score and a
  reliability table are reported next to it.
- **Pass.** At 24 h, radar's mean log loss is below both baselines, and the 95% interval of each difference
  excludes zero under a bootstrap over UTC days (10,000 draws, seed 0). 1 h is reported with the same rule as a
  second result.
- **Too little data.** With fewer than 30 distinct liquidated accounts or fewer than 5 days containing one, the result is "inconclusive",
  whatever the numbers say.

## H2. Barrier odds (what the model actually computes)

Owners can repay, so a crossed barrier is not always a liquidation. Same sample, metric and pass rule, but the
outcome is whether the position as it stood at prediction time would have had a health factor below 1 at any
point of the horizon, using the protocol's oracle prices read every 25 blocks.

## H3. Liquidation reproduction number

For liquidations as an epidemic: `K[i, j]` is the dollar volume of asset i sold because of the price fall caused by
selling one dollar of asset j, across all protocols together. `R` is the largest eigenvalue of `K` at a given
price shock. R at or above 1 means forced selling feeds itself.

- **Test.** Rebuild the book from archive state 1 hour before the largest liquidation days of the past 12 months.
  For each hour, predict liquidated volume from the realized *outside* price move (exchange price), once with the static
  barrier count V(s) and once with the fixed point s* = s + I(V(s*)).
- **Kill.** H3 is dropped from the product's claims if the fixed point does not cut the median absolute log error
  of liquidated volume against static V(s), out of sample. The days, thresholds and depth model are fixed in an
  amendment before the first replay is scored.

## H4. Forecaster

Mean CRPS of the 24 h ETH and BTC price change (basis points, Synth's scoring rule) against GBM, on forward ledger hours.
Pass: lower for both assets with a 95% day-bootstrap interval excluding zero.

## Known limits

- Interest accrual and small moves between linked assets (for example wstETH and ETH) are not simulated, so
  leveraged staking loops get odds near zero even with a health factor just above 1.
- Price paths have five-minute steps; a crossing inside a step can be missed.
- Seven prices are modelled (ETH, BTC, LINK, AAVE, UNI, CRV, gold). Every other asset moves with the one it tracked best
  over the past 30 days, or stays fixed in dollars if its own daily moves had a standard deviation under 1%.

## Amendments
