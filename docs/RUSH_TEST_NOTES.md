# What the test on past crowds can and can't show

Written on 25 December 2026, before any of the removals or earlier states scored in [RUSH_TEST.md](RUSH_TEST.md) had been compared with a price. That
file is locked and the scoring doesn't change. These notes came out of a review by Gemini, which we asked to find reasons the test could pass without the theory
being right.

**A dying subnet's payout could drift to its price by itself.** In an older subnet with no shared funds, the payout divided by the price is just the pool's
tokens divided by the holders' tokens. When buyers leave a failing project, their tokens go back into the pool, and that ratio moves with nobody
knowing the payout rule. We checked this on the subnets trading today (block 9,798,240). If it were enough, those with the lowest prices should already
be close to 1. They aren't:

| Older subnets trading today | Payout within 10% of the price | Middle subnet's payout ÷ price |
| --- | --- | --- |
| 20 with the lowest slow-moving price | 0 | 1.71 |
| 52 with the lowest | 8 | 1.16 |
| all 104 | 10 | 0.86 |

So a low price alone doesn't bring the two together today. That is one day's reading, and earlier months may have been different.

**Half of test 2's removals were chosen after seeing their end.** The 29 older removals the idea came from ended with a small gap, so on average their gap 30
days earlier would be larger even if prices moved at random. Test 2 counts them, as locked. We will also show it for the unread removals alone, and if
the two disagree, the unread ones are the ones to believe.

**The estimated staked totals can be wrong in one direction.** If many staked tokens were sold in the last 30 days, the estimate for the earlier day is
too low. That can make a gap appear 30 days before that wasn't there. The removals with a real running total are shown alone for this reason.

**Even a clean pass doesn't say who did it.** It would show that prices ended where the theory puts them. It can't show that holders worked out
the payout, and it can't rule out a cause we haven't thought of.

**One sentence there is too broad.** "Their payout is always below the price" is exact when the pool's token weighs at least as much as its TAO. In a pool
that leans far enough the other way it can fail. All 35 newer subnets trading today are within two parts in a million of equal weights, on the safe side.
