# Checking the payout against past removals: result

This file is written by `python -m radar.payout_report` from the saved check. The rules are in `PAYOUT_CHECK.md`, `PAYOUT_CHECK_2.md` and `PAYOUT_CHECK_3.md`,
each written before the comparisons it is scored on. Everything was computed once.

68 of 68 removals could be read.

| Rule | Read | Right | Needed | Result |
| --- | --- | --- | --- | --- |
| First: TAO over the alpha the chain calls "out" | one block before the payments | 1 of 68 | 95% | **Failed.** |
| Second: TAO over the alpha that is staked | one block before the payments | 60 of 61 | 95% | **Passed.** |
| Third, on the page: the same, after the shared funds are sold | one block before the removal | 58 of 61 | 95% | **Passed.** |

The second and third rules are scored without the five subnets that had been looked at before they were written. Those had 7 removals, and the second rule was right in 6 of them. In 1 of them nobody held the subnet's tokens, so nobody was paid and no rule applies.

Third rule: the middle error is less than 0.0001% and the worst is 0.3921%. In 20 of these removals the shared funds held alpha, and the rule was right in 18 of them.

Where the third rule was wrong:

| Subnet | Removed at block | Off by | Alpha in shared funds | Other alpha that reached the pool |
| --- | --- | --- | --- | --- |
| 78 | 9,471,098 | 0.3921% | 48,845 | 3,454 |
| 99 | 9,447,194 | 0.1812% | 79,147 | 596 |
| 90 | 8,618,670 | 0.3410% | 0 | 0 |

The last column is alpha that went into the subnet's pool between our reading and the first payment, beyond what the shared funds held. Somebody else sold in that short time, which a rule that reads one block ahead can't know. Where it is zero, we don't know the cause.

## Did waiting for the payout pay?

What one alpha was really paid, as a share of its market price earlier. Above 100% means that waiting paid more than selling a very small amount at that time, before fees.

| Price | Removals | Middle | Middle half | Waiting paid more |
| --- | --- | --- | --- | --- |
| one block before | 67 | 100% | 94% to 102% | 34 times |
| 1 day before | 67 | 97% | 84% to 102% | 27 times |
| 7 days before | 67 | 82% | 62% to 100% | 17 times |
| 30 days before | 67 | 67% | 46% to 94% | 13 times |

This describes the past. Many of these removals ran under older rules, and it is not a forecast.

## The chain's own running total

`TotalAlphaStaked` existed for 21 of these removals. Its largest difference from the sum over paid accounts was 78.6333%. It still holds the shared funds' alpha, which is sold before anybody is paid. With that added to the sum, the largest difference is less than 0.0001%.

## What this does not show

- The second rule takes the staked alpha as the sum over the accounts that were paid. So it tests how the TAO was shared out more than it tests the count of alpha.
- Where the chain did not keep `TotalAlphaStaked` yet, the third rule uses that same sum.
- The first check calls any payment above the rule "deposit back", so it can hide a miss when the owner is among the three largest payments.
- Loans taken out against a subnet, and trading fees, are left out.
- `PAYOUT_CHECK_2.md` says "registered after the start block" for two different things. The pool's own alpha counts for subnets registered after `TaoInRefundDeploymentBlock`. The owner's deposit goes by `NetworkRegistrationStartBlock`.
- The code was reviewed by a second AI model (Gemini Carbon) and not by a person.
