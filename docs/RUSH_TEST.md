# Did past crowds stop where the rush says?

Written on 25 December 2026, before the removals it is scored on had been read.

**The idea.** `EXIT_RUSH.md` says that when a removal is certain, holders of an older subnet sell until the next token brings as much as waiting does. Where
waiting pays more than the market from the start, buyers should do the same from the other side. Either way the last market price before the removal should be close
to the payout. Newer subnets (registered after the chain's start block) have no such point, and their price should stay above the payout.

**Where it came from.** We noticed it in the first 37 removals read for `PAYOUT_CHECK_3.md`, those with a file in `data/subnets/payouts` when this was
written. Of the 29 older ones among them, 24 had a payout within 10% of the last price. In all 7 newer ones that could be read, the payout was between
28% and 60% of the price. These 36 can't test an idea that came from them, so they are reported apart. Subnet 100 (removed at block 6,693,448)
was also read earlier and is left out.

**What chance would give.** On 25 December, of the 104 older subnets that trade today, 10 had a payout within 10% of their price. For the middle half
the payout was between 0.59 and 1.50 times the price.

## Test 1: the last price

The removals not read yet: 31, less subnet 100. All were registered before the start block. For each, divide what everyone but the owner was paid for one
alpha by the market price at the last block before the removal. Count those between 1/1.1 and 1.1.

- **Pass:** at least two thirds of those that can be read.
- With fewer than 10 readable, no answer.

## Test 2: the way there

For every older removal, old and new, read the subnet's state 30, 7 and 1 days before, work out the payout as if it had been removed then (the third rule in
`PAYOUT_CHECK_3.md`), and divide it by the price at that block. The gap is the size of the logarithm of that number. Nobody had looked at these
earlier states when this was written.

- **Pass:** the median gap at the last block is less than half the median gap 30 days before, and the gap got smaller in at least two thirds of the removals.
- The 7 and 1 day readings are reported and not scored.
- A removal is left out where the subnet, its pool or its staked total can't be read 30 days before.

If test 1 passes and test 2 fails, the last price was near the payout for some other reason, and we say so.

## Not a test

That newer subnets paid less than the price follows from arithmetic: their payout is always below the price. Only how far below is news.

Each test is computed once and reported either way. Nothing here says that anybody made money: a gap that closes on average can still open for one subnet.

## Added a few minutes later, before any earlier state was read

The chain started to keep a running total of staked tokens in 2026, so most of the older removals have none 30 days before and test 2 would lose them. For
those the staked total is estimated: the tokens outside the pool at that block (`SubnetAlphaOut`, always kept), times the staked part of them on the day of
the removal. The shared funds did not exist then and count as nothing. Test 2 is scored on all older removals this way, and also shown for the ones with a real
running total alone. Where both exist, we report how far the estimate is from the real total.
