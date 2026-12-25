# Past crowds did stop where the rush says

Scored once, on 25 December 2026, with the rules in [RUSH_TEST.md](RUSH_TEST.md) and [CROWD_CONTROL.md](CROWD_CONTROL.md). Both were written before the
numbers they judge had been read. All three tests passed.

**In one line:** when an older Bittensor subnet was removed, its last market price was within 10% of the payout in 28 of 30 removals we had not looked at.
Subnets that stayed were that close about one time in eight.

## Test 1: the last price — passed

| Removals | Payout within 10% of the last price | Middle one, payout ÷ price | Middle half |
| --- | --- | --- | --- |
| **30 older ones, not read when the rule was written** (at least 20 needed) | **28** | 1.01 | 0.99 to 1.02 |
| 29 older ones the idea came from | 23 | 1.00 | 0.97 to 1.02 |
| 7 newer ones, whose rule has no brake | 0 | 0.47 | 0.42 to 0.53 |

The two misses are subnet 90 (block 7,063,126, paid 17% more than the price) and subnet 97 (7,735,450, paid 14% less). RUSH_TEST.md says 24 of the first 29 were
within 10%. It is 23 by the test's own limits, 1/1.1 to 1.1.

## Test 2: the way there — passed

How far the payout and the price were apart, for the middle removal:

| | 30 days before | 7 days | 1 day | Last block | Gap got smaller |
| --- | --- | --- | --- | --- | --- |
| **All 60 older removals** (scored) | **29%** | 12% | 4% | **2%** | **56 of 60** |
| 30 not read before | 20% | 9% | 3% | 2% | 29 of 30 |
| 11 with a real running total of staked tokens | 55% | 25% | 20% | 2% | 10 of 11 |

## The control — passed

One block before each of 14 removals, we took every other older subnet that was not about to be removed itself, 104 to 114 of them each time.

| At the same blocks | Within 10% of the payout | Middle gap |
| --- | --- | --- |
| 14 removed | 71% | 2% |
| **those that stayed** (less than half as many needed) | **13%** | 46% |

In 6 of the 14 the removed subnet was the closest of them all.

## What it means

- **Older subnets.** Somebody works out the payout and trades until the price matches it. A holder who waits for the payout gets about what the market paid at the end, and the loss has already happened on the way
  down. In the middle case, among those priced above their payout a month ahead, the price fell 38% in that month.
- **Newer subnets.** The proof in [EXIT_RUSH.md](EXIT_RUSH.md) says nothing stops the selling there. In all 7 removals we could read, those who stayed got less than 60% of the last price, half of them less than 47%.
- **For the rule itself.** The race described in [PAYOUT_RULES.md](PAYOUT_RULES.md) is something past prices already show, and not only a sum on paper.

## What it doesn't show

- **Who did it, or that anybody made money.** We see prices, not reasons.
- **The rise and fall over the month is not extra evidence.** The gap 30 days before goes hand in hand with the price change that followed (correlation 0.95), which looks impressive. Most of it follows from the
  rest: 49 of the 60 have no staked total from back then, so we took the staked share on removal day. Given that and a gap that ends near zero, arithmetic ties the two together. We found this while checking the
  number and don't count it.
- **Chance.** The 14 control blocks share many of the same subnets, so we quote no odds.
- The other limits are in [RUSH_TEST_NOTES.md](RUSH_TEST_NOTES.md), written before the scores.
