# H3 result: the reproduction number is dropped

Scored once on 25 December 2026 (19:07 UTC on 24 December) under amendment A1 of [the pre-registration](PREREGISTRATION.md).
Files: `data/replay/h3.json`, inputs in `data/replay/<day>/`.

| | Hours counted | Median error, static | Median error, fixed point | Verdict |
|---|---|---|---|---|
| All days | 28 of 72 | 1.58 | 7.13 | **dropped** |
| 5 Feb 2026 | 16 | 1.72 | 6.51 | dropped |
| 6 Feb 2026 | 2 | 2.96 | 4.69 | dropped |
| 4 Dec 2026 | 10 | 1.25 | 7.55 | dropped |

Difference in medians +5.56, 95% interval 3.49 to 6.65. A lower error is better, so the interval excludes zero on the wrong side.

| Debt liquidated, $M | Observed | Static | Fixed point |
|---|---|---|---|
| 5 Feb | 125 | 416 | 5,734 |
| 6 Feb | 85 | 158 | 5,016 |
| 4 Dec | 238 | 641 | 3,573 |

**What went wrong.** With Uniswap depth alone, R passes 1 after a 2% common fall (6% on 4 December), so the model wipes out billions in the
first busy hour and has almost nothing left afterwards. Real markets did not do that: at 05:00 on 5 February $4M was liquidated where the model
said $5.7B. Which missing piece matters most (other venues, arbitrage from exchanges, collateral that is not sold at once, borrowers adding
collateral) was not measured.

**The static model is not good either.** It was within a factor of 3 in only 12 of the 28 hours (the fixed point in 2) and
overstated every day's total, by 1.9 to 3.3 times.

**Checks.** A second implementation, written position by position from the text of A1, gives the same hourly volumes to rounding. It has the same
author and shares the input files, so this is not an independent review. Pool curves agree with Uniswap's own quoters on 36 pool checks (v3 0.004%;
v4 exact in February and within 0.05% in December, which is the protocol fee that A1 ignores). Debt found equals the on-chain total in all
seven markets for all three books.

**Exploratory, not pre-registered.** R scales exactly with 1 / depth, and ETH carries all of it at its peak. Rescaling depth after the fact, the fixed
point only gets close to the static model at about 100 times the measured depth (median error 1.82) and passes it by a hair at 300 times (1.55). That is
the point where impact has almost vanished, so it is no evidence for the model.

**Consequence.** No reproduction number and no cascade claim in the product, as the pre-registration requires.
