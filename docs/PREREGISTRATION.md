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

### A1. H3 replay design, written 25 December 2026 (UTC 24 December) before any replay code or result existed

The text above this heading is unchanged; `docs/PREREGISTRATION.v1.md` is a copy of it (SHA-256 `251e62a4...c2681`).
The forward ledger stores the hash of this file every hour, so the first ledger line with the new hash shows
when this amendment existed.

**Seen before writing.** Daily liquidation totals for the past 12 months from an earlier private measurement, which
is how the days were chosen: 4 December 2026 is the largest, 5 and 6 February 2026 the next event. Daily BTC falls on
those days (about 14% on 5 February and on 4 December). No hourly volume, no predicted volume, no pool depth and no
value of R had been seen for any of them.

**Books.** Aave v3 core and the six Compound v3 markets at the last block at or before 23:00 UTC on the evening before each day:
24,386,615 (for 5 February), 24,393,766 (6 February) and 26,552,765 (4 December). Positions with at least $100 of debt. Each day is
replayed from its own book to 24:00 UTC. The hour from 23:00 is simulated but not scored, which leaves 72 scored hours.

**Outside price.** Binance spot five-minute closes against USDT for the seven priced factors, divided by the close at the
book time. Every other asset follows the factor given by the rule in "Known limits", from oracle prices of the 30 days
before the book. Dollar assets stay at their oracle price.

**Liquidation rule, the same for both models.** At each five-minute step, every position with a health factor below 1 is liquidated, and
again until none is left.
- Aave: half the debt is repaid if the health factor is above 0.95 and debt and collateral are each at least $2,000, otherwise all of it.
  Collateral worth the repaid debt times the liquidation bonus (weighted by the position's collateral) is
  taken in proportion from all its collateral, and debt is reduced in proportion.
- Compound: all debt is repaid and all collateral is taken.
- If the collateral runs out the position is finished and only the debt it covered counts.

**Models.**
- *Static* applies the rule at the outside price.
- *Fixed point* applies it at the outside price lowered by the impact of forced sales since the start of the
  hour. Sales and impact are iterated from zero upward until nothing changes, which gives the smallest fixed point. Impact
  is reset at each full hour, because the next outside price already contains what lasted.
- A forced sale of factor i is collateral in i taken for debt that is not in i. Loops within one factor sell nothing.

**Depth.** Read once per book, at the book's block, from Uniswap v3 pools and hookless Uniswap v4 pools with fee and tick
spacing 100/1, 500/10, 3000/60 and 10000/200.
- Tokens sold: WETH and native ETH for ETH; WBTC, cbBTC and tBTC for BTC; XAUt and PAXG for gold; the token itself for LINK, AAVE, UNI and CRV.
- Bought: USDC, USDT, DAI and USDS, and for everything except ETH also WETH and native ETH at the book's ETH price.
- `Q_i(x)` is the dollars paid out by all pools of factor i when its price falls by x (log), up to 0.7. Pool fees are ignored. The
  impact at outside fall x of selling V dollars solves `Q_i(x + impact) - Q_i(x) = V`. Beyond 0.7 the fall stays at 0.7.
- Curve, Balancer, other venues and centralised order books are left out, so depth is understated and
  impact overstated. The replay tests this simple version; a richer one would need its own amendment and other days.

**Outcome.** Debt repaid per clock hour in `LiquidationCall` and `AbsorbDebt` events of these markets, all accounts, in dollars at the
book's oracle price moved by the same outside price ratio.

**Score.** Absolute log error `|ln((predicted + 1,000) / (observed + 1,000))|` per hour, over the hours in which the observed, the static or
the fixed-point volume is at least $100,000. Including hours chosen by either prediction means a false alarm counts too.
- H3 survives only if the median error of the fixed point is lower than that of static. Equal means dropped.
- The claim "supported" also needs a 95% interval of the difference in medians that excludes zero, from 10,000 bootstrap draws of
  six-hour blocks (seed 0). Without it the result is reported as "not dropped, weak evidence".
- Each day is reported separately as well. Three days from two crashes is a small sample whatever the result.

**Nothing is fitted.** No constant above is estimated from the replayed days, so all 72 hours count as out of sample. A bug
found after scoring is fixed only if the code breaks a rule above, and both results are reported.

**R.** Reported per book, not scored. For common falls s from 0 to 0.4 in steps of 0.01,
`K[i, j] = (V_i(s + 0.01 e_j) - V_i(s)) / (Q_j(s + 0.01) - Q_j(s))`, where `V_i(s)` is the forced sales of factor i when the untouched
book falls by s at once. R(s) is the largest absolute eigenvalue of K.
