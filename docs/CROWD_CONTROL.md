# Were the subnets that stayed also priced at their payout?

Written on 25 December 2026, after [RUSH_TEST.md](RUSH_TEST.md) had been scored and before any of the subnets compared here had been read.

**Why.** In 28 of 30 removals nobody had looked at, the last price was within 10% of the payout. That is only news if subnets that were *not* being removed
sat further away at the same moment. The first test compared with the market of 25 December. This one compares with the same block.

**What is read.** The chain has kept a running total of staked tokens since early 2026. For each older removal after that (14 of them), the state one block before the
removal, for every other subnet that

- was registered before the chain's start block, so the same payout rule applies,
- had been registered for at least 30 days and had a pool and a running total,
- was not itself removed in the next 30 days, since its holders may have been afraid too.

For each, the payout by the third rule in [PAYOUT_CHECK_3.md](PAYOUT_CHECK_3.md) is divided by the price in its own pool. On the 14 removed subnets that
method agrees with what was paid to within 1.2%.

**The question.** At each block, what share of the subnets that stayed had a payout within 10% of the price (between 1/1.1 and 1.1)?

- **Pass:** averaged over the 14 blocks, that share is less than half the share among the 14 removed ones, which is 10 of 14.
- Otherwise closeness to the payout is ordinary, and the first test says little about removals.

Also reported, not scored: the middle gap (size of the logarithm) of those that stayed, and where each removed subnet's gap ranks among them.

Computed once and reported either way. The same subnets appear at several blocks, so the comparisons are not independent, and no chance is quoted for them.
