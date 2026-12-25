# Test of the subnet projection

Written on 25 December 2026, before any of the numbers below were looked at.

**Question.** Does moving each slow price forward, as if market prices stayed where they are, name the next subnet to be removed better than
today's order does?

**Cases.** Every removal found by `radar/subnet_history.py`, whether or not a newcomer took the number in the same block.

**Method.** For 7, 14 and 30 days before each removal, read the chain at that old block and rank the subnets that will be out of protection at
the removal block, lowest first:

- *today*: by the slow price at the old block;
- *projected*: by `radar.subnets.ahead`, the slow price carried forward to the removal block with market prices held still.

A case is left out at a given distance only if the removed subnet did not exist yet at the old block. The number left out is reported.

**Scores.** Rank of the subnet that was really removed: share ranked first, share in the first five, and the median rank. The projection passes at a
distance if it ranks the removed subnet first at least as often as today's order does and its mean rank is lower, with a 95% interval for the difference in
mean rank (10,000 resamples of cases, seed 0) that stays below zero.

**If it fails,** the page shows today's order as the headline and says the projection did not help.

Removals share market conditions, so the cases are not independent and the interval is too narrow. This is a test on the past, not a forecast record.
