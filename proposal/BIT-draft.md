# BIT-XXXX: A Removal Payout That Does Not Reward Late Buying

- **BIT Number:** XXXX
- **Title:** A Removal Payout That Does Not Reward Late Buying
- **Author(s):** [to be filled in]
- **Discussions-to:** [to be filled in]
- **Status:** Draft
- **Type:** Subtensor
- **Created:** [date of posting]
- **Updated:** [date of posting]
- **Requires:** BIT-0004

## Abstract

When a subnet is removed, its TAO is shared among those who hold its alpha. The chain has two rules for this, chosen by when the subnet registered. The
legacy rule can pay somebody who buys just before the removal more than they spent. The newer rule never does, but it pays those who wait less than the next
seller gets, so everybody does better by selling first. No rule that looks only at the pool at the moment of removal can avoid both.

This BIT proposes one rule for every subnet that uses one more fact: how much of each stake was added in the last one to two weeks. That alpha is paid an
equal share, or what selling all of it back into the pool would bring, whichever is less. The rest of the pot is shared equally among the alpha held longer. Buying late then never
pays by itself, and holders who stayed are paid as under the legacy rule.

## Motivation

Removals are expected again: 143 of 160 places were taken on 25 December 2026, and at the recent pace the rest fill in about five weeks.

We computed both rules for all 139 trading subnets at block 9,799,732, with each pool's own weights, the validators' shared funds, the protocol's alpha and
all open loans included:

| Rule | Buying just before pays off | The next seller gets more than those who wait | Neither |
| --- | --- | --- | --- |
| Legacy: pool alpha not counted | 45 | 94 | 0 |
| Newer: pool alpha counted | 0 | 139 | 0 |
| This BIT | 0 | 94 | 45 |

- **Late buying takes TAO from holders.** In 45 subnets the legacy rule would pay more for one alpha than it costs.
- **A race takes TAO from whoever is slow.** Under the newer rule selling first beats waiting at every point in all but one of the 35 subnets it applies to. The exception is
  Honmono, where that would stop being true once 95% of holders' alpha is sold. For 8 of them, that selling alone would push the slow
  price low enough to make them first in line for removal within a week.
- **Holders in newer subnets are paid much less.** Together, those 35 would pay their holders 15,170 TAO. Under the legacy rule or this BIT they would pay 28,759 TAO.

These figures say what the rules allow. We don't claim that anybody has done it.

## Specification

### What is stored

One optional record for each stake row `(hotkey, coldkey, netuid)`, about 20 bytes:

```rust
struct Lows { week: u32, this: u64, last: u64 }
```

`week` is `block / 50_400`. `this` is the least the row has held during `week`, counting what it held when the week began. `last` is the same for the week before. Both are in
**share units** of the hotkey's share pool, not alpha, so that emissions, which raise the value of a share, don't look like a purchase.

- A row's record is updated whenever its shares change, using the balance before and after. Nothing runs on a schedule.
- A row with no record has not changed since the upgrade. All of it counts as held longer. No migration is needed.
- What miners, validators and subnet owners are newly paid in alpha adds shares to their own rows, so it counts as recent for up to two weeks.
- When stake moves between hotkeys or subnets of one coldkey, or to another coldkey, the receiving row treats it as new.
- Once a row has been still for two weeks its record carries no information and may be dropped the next time the row is touched.

At a removal in week `w`, first bring the record to `w` as above. A row's **recent** shares are its shares less the lower of `this` and `last`, or zero. The window is
therefore between one and two weeks, never shorter than one.

### The payout

The steps in the removal keep their order: the validators' shared funds are sold into the pool, the alpha is counted, loans are settled, stakes are paid.

1. After the shared funds are sold, record the pool's TAO `T` and alpha `A`.
2. In the pass that counts the alpha, also add up the recent alpha `X`. The count `N` is all stakes plus the protocol's alpha, for every subnet. Pool alpha is not counted.
3. Shorts pay into the pot as they do now. Call the pot `P`.
4. Let `back` be what selling `X` alpha into a pool of `T` and `A` would bring, from the swap pallet's own simulation and without fees. With equal weights it is `T·X / (A+X)`.
5. Let `P'` be `P` plus the TAO that the solvent longs took out, and `N'` be `N` plus their locked alpha, as `settle_longs` works them out now.
6. **If `back ≥ P'·X / N'`,** pay everybody `P'/N'` for each alpha, as the legacy rule does.
7. **Otherwise** pay the recent alpha `back / X` for each alpha, and settle the longs and pay the other stakes and the protocol with the pot `P − back` and the count `N − X`.

Alpha locked in a long counts as recent if the long was opened in week `w` or `w−1`, and as held longer if not. A recent long's share is worked out at the recent rate. What it
owes is deducted from that share, as now, and goes to the older alpha. When a long closes, the alpha it returns to stake is new to that row.

All divisions round down, and what is left over is handled as now. `dissolution_counts_pool_alpha` is no longer needed for the count.

## Rationale

**Why the pool alone isn't enough.** Suppose a rule pays `f(T, A, H)` for each of the `H` alpha outside the pool, and late buying never pays. The rule can't tell long-standing holders from
one person who bought all `H` a minute ago. So `H·f` can't be more than that person spent, which is what selling all `H` together would bring. Then `f` is at most the average price of that
sale, and the first sale always brings more than the average. So holders do better by selling first. This holds for any pool in which each purchase raises the price.

**The existing rules sit at the two ends.** With equal weights and no shared funds or protocol alpha, the newer rule pays `T/(A+H)`, the most possible without rewarding late buying. The legacy rule pays `T/H`, all
there is, and has the smallest race.

**Why late buying doesn't pay here.** Whatever somebody buys and sells in the window, they could have done at least as well by only selling and then waiting, if nobody else trades. Buying only moves TAO between them
and the others, so it is enough that no other party gets less. The shared funds sell the same alpha at a higher price. Recent alpha never gets more than its own buying added to the
pool, so the older alpha has at least as much to share as it would have had.

**How long to look back.** A window works if nobody can tell, that far ahead, which subnet will go. In [68 past removals](../docs/SUBNET_BACKTEST_RESULT.md) the line for removal had the
right subnet in first place this often:

| Asked this long before | It was first in line | It was in the first five |
| --- | --- | --- |
| 7 days | 22 of 68 | 53 of 68 |
| 14 days | 8 of 68 | 40 of 68 |
| 30 days | 6 of 68 | 17 of 68 |

Weeks look back between 7 and 14 days. Counting in fortnights would look back between 14 and 28, for the same 20 bytes. It would leave far less to guess from, and buyers who are caught by
it lose little more than an unusually good price. We use weeks in the numbers here and leave the choice open.

**What was tried and dropped.**

- *Refund each buyer what they paid.* Two wallets can trade in turn so that one holds a receipt for more than both spent.
- *Pay recent alpha as the newer rule does.* This gives no reward for late buying either, but it makes every recent buyer race to sell.
- *Undo the buying before the shared funds are sold.* A part-owner of the shared funds could then gain by pushing up the price at which they are sold.
- *Pay by an average price of the last weeks.* The pot may hold less than that, so somebody still has to be last.

**An optional further step.** Leaving the protocol's own alpha out of the count would leave 85 subnets with a race instead of 94. It is 15% of what would be shared out today.

## Backwards Compatibility

- Holders of legacy subnets who haven't bought in the last two weeks are paid at least what they are now.
- Holders of newer subnets who haven't bought lately are paid more than now. The TAO comes from what is now recycled as the pool's own share, so less is recycled.
- Recent buyers in subnets where the legacy rule pays above the price are paid less than now. An announcement ahead of the upgrade would give them time to decide.
- Moving stake makes it look new. Wallets and exchanges that move stake between hotkeys should say so to their users.
- A stake change costs one more storage read and write. The counting pass reads one more record for each row, so its weight needs a new benchmark.

## Reference Implementation

- [`payout.rs`](payout.rs): the record and the split in whole rao, with tests that play random removals and compare the record with a full history.
- `radar/payout_rules.py`: the same rule with uneven pool weights and loans, used for the table above.
- `tests/test_payout_rules.py`: the claims in exact fractions, with up to four wallets and six trades.

This is reference arithmetic. It has not been built into the subtensor runtime or run on a test network.

## Security Considerations

- **Many wallets.** Splitting purchases doesn't help, because the recent alpha is capped as a whole.
- **Waiting out the window.** Somebody who buys more than two weeks ahead is treated as a holder. They carry the price for that long, and
  mostly without knowing which subnet will go: two weeks before 68 past removals, the next in line was the right one 8 times.
- **Buyers who trade among others.** The argument is about one party when nobody else trades. Somebody who buys early in a week of buying can still gain from those who buy after them, as in any market.
- **Loans opened late.** The argument covers other people's loans but not a buyer who also opens one. Separately, a short is settled by a slow average price. Where the price stands above that average, a
  short opened just before a removal can pay, whichever payout rule is used. On the reading above that was so in 19 subnets, for 37 TAO in all and 16 in the largest. The lending design
  accepts such a profit. If that changes, charging a short opened in the last week at least what it received would close it.
- **Making a rival's stake look new.** A record only changes when its owner's shares change. If others can add stake to somebody's row, that must not lower `this` or `last`, and by the definition above it
  can't: adding never lowers the least held.
- **Cost of a removal.** One more read for each row in a pass that already walks them all.

## Copyright

This document is licensed under [The Unlicense](https://unlicense.org/).
