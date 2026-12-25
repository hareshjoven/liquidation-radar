# Checking the payout against past removals: rules

Written on 25 December 2026, before any comparison was computed. Seen first: the pool and the raw events of two removals (subnet 100 at block 6,693,448
and subnet 7 at block 9,568,318), to learn how the chain records payments. No predicted payment had been compared with a real one.

**Which removals.** All 68 in `data/subnets/handovers.json` that replaced a subnet. One that can't be read is listed, not dropped quietly.

**Check 1: is our payout formula right?** It is the one the page uses: the pool's TAO, divided by the alpha held outside the pool, plus the protocol's
alpha, plus the pool's own alpha for subnets registered after the start block. It is applied to the state one block before the payments.

- *Total.* What the formula says all holders get together, against the deposits the chain made in that step.
- *Holders.* For the three largest payments of each removal, the holder's own alpha one block before, times our rate, against their deposit.
- A removal is right when the total and every holder that can be read are within 0.1%. The formula is right if that holds for at least 95% of
  removals that can be read. If the chain used another rule at the time, we say so and count it as a miss.

**Question 2: did waiting for the payout pay?** For each removal, the payout for one alpha divided by the market price 1, 7 and 30 days before the removal,
and one block before it. The main number is the median at 7 days. We also give the middle half of the range, and how many times waiting paid more. Prices
are for a very small sale, before fees. This describes the past. It isn't a forecast, and past removals ran under older rules.

Everything is computed once and reported either way.
