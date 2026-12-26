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

This BIT proposes one rule for every subnet that uses one more fact: how much of each stake was added in the last two weeks. That alpha is paid an
equal share, or what selling all of it back into the pool would bring, whichever is less. The rest of the pot is shared equally among the alpha held longer. Buying late then never
pays by itself, if nobody else trades and what shorts owe stays the same. If nobody bought lately everybody is paid as under the legacy rule.

## Motivation

Removals are expected again: 143 of 160 places were taken on 25 December 2026, and at the recent pace the rest fill in about five weeks.

We computed both rules for all 139 trading subnets at block 9,799,732, with each pool's own weights, the validators' shared funds, the protocol's alpha and
all open loans included:

| Rule | Buying just before pays off | The next seller gets more than those who wait | Neither |
| --- | --- | --- | --- |
| Legacy: pool alpha not counted | 45 | 94 | 0 |
| Newer: pool alpha counted | 0 | 139 | 0 |
| This BIT, if nobody bought lately | 0 | 94 | 45 |

We don't know who bought lately, so the last row assumes nobody did. Small recent buyers would still rather sell than wait, in any subnet, before fees.

- **Late buying takes TAO from holders.** In 45 subnets the legacy rule would pay more for one alpha than it costs.
- **The race is not only theory.** We wrote a test down first and then read 30 past removals of older subnets. In 28 the last market price was within 10% of the payout, where the race should end. Of the older
  subnets that stayed, 13% were that close at the same blocks. In the 7 removals under the newer rule that we could read, those who waited got 47% of the last price in the middle case ([result](../docs/RUSH_TEST_RESULT.md)).
- **A race takes TAO from whoever is slow.** Under the newer rule selling first beats waiting at every point in all but one of the 35 subnets it applies to. The exception is
  Honmono, where that would stop being true once 95% of holders' alpha is sold. For 8 of them, that selling alone would push the slow
  price low enough to make them first in line for removal within a week.
- **Holders in newer subnets are paid much less.** Together, those 35 would pay their holders 15,170 TAO. Under the legacy rule, or this BIT with no recent buyers, they would pay 28,759 TAO.

These figures say what the rules allow. We don't claim that anybody has done it.

## Specification

### What is stored

One optional record for each stake row `(hotkey, coldkey, netuid)`:

```rust
struct Recent { since: u32, long: SafeFloat, next: SafeFloat }
```

`since` is the block it began. `long` is how much of the row counts as held for long now, and `next` how much will once `SPAN` blocks have passed since then. `SPAN` is 100,800 blocks, or 14 days. Both amounts are in the
**shares** of the hotkey's pool that the row itself is kept in, not in alpha, so that emissions, which raise the value of a share, don't look like a purchase. That is 52 bytes. A row without a record holds nothing recent, so the
upgrade needs no migration, and all stake that exists then counts as held for long.

When a row goes from `before` to `after` shares at block `now`:

1. **Bring the record up to date.** If fewer than `SPAN` blocks have passed since `since`, leave it. If at least one span has passed but fewer than two, set `since += SPAN`, `long = next`, `next = before`, and drop the record if `long` is now all of `before`. If two or more have passed, drop it.
2. **If there is none,** and `after > before`, start one with `since = now`, `long = before`, `next = after`. If the row only shrank, store nothing.
3. **If there is one,** lower `long` and `next` to `after` where they are higher. A purchase doesn't raise either of them. If `long` is now all of `after`, drop the record.

At a removal, do step 1 with the row's current shares. Its **recent** shares are what it holds less `long`, or zero without a record.

Nothing bought less than 14 days ago ever counts as held for long. A single purchase does after exactly 14 days. A second one made before that takes between 14 and 28. Nothing runs on a schedule.

When stake moves from one row to another **in the same subnet**, its age goes with it. The chain already does this for conviction locks (`transfer_lock_with_policy`).

1. Do step 1 for both rows. For a row without a record, take `long` and `next` as all it holds.
2. The giver's record then changes as in a sale. The shares that leave are its newest. Of these, `moved_long` is by how much `long` goes above what stays, and `moved_next` the same for `next`.
3. The receiver keeps its own `since`, or takes the giver's if it has no record. Its `long` grows by `moved_long`. Its `next` grows by `moved_next` if the giver's `since` is no later than its own, and by `moved_long` otherwise. If `long` is then all it holds, drop the record.

If the rows belong to different hotkeys, the amounts are first turned from one pool's shares into the other's, rounded down. A move to another subnet is a sale and a purchase.

- What miners, validators and subnet owners are newly paid in alpha adds shares to their own rows, so it counts as recent.
- A hotkey's share pool can close and start again (`AlphaSharePoolEpoch`). A row from an earlier epoch reads as empty, and so must its record.

### The payout

The steps in the removal keep their order: the validators' shared funds are sold into the pool, the alpha is counted, loans are settled, stakes are paid.

1. After the shared funds are sold, record the pool's TAO `T` and alpha `A`.
2. In the pass that counts the alpha, count recent stake separately. `H` is all other stakes plus the protocol's alpha, for every subnet. Pool alpha is not counted. `X` is the recent stake plus the alpha locked in recent longs.
   A long is recent if it was opened less than `SPAN` blocks ago.
3. Shorts pay into the pot as they do now. Call the pot `P`.
4. Let `back` be what selling `X` alpha into a pool of `T` and `A` would bring, from the swap pallet's own simulation, without fees and rounded down. With equal weights it is `T·X / (A+X)`.
5. Let `e` be the rate at which `settle_longs` would share `P` today among all stakes and all longs, recent or not.
6. Recent alpha gets `Y = min(e·X, back)` in all, split evenly. Skip this step if `X` is zero. `e·X` needs 128 bits before the lesser is taken. A recent long's part is reduced by the TAO it took, at most to zero. Call what is deducted this way `C`.
7. Everything else is settled as today with the pot `P − Y + C` and the count `H`: first the other longs, then the stakes and the protocol.

If nobody bought lately, `X` is zero and this is the legacy rule. If `back` is not the smaller one, everybody gets `e`, which is the legacy rule again. The payments add up to `P`, apart from rounding, because step 7 shares whatever step 6 leaves. The exception is a
subnet in which nothing at all is held for longer: then nobody is left for step 7, and what remains is handled as undistributed TAO is now.

All divisions round down, and what is left over is handled as now. When a long closes, the alpha it returns to stake is new to that row. `dissolution_counts_pool_alpha` is no longer needed for the count.

## Rationale

**Why the pool alone isn't enough.** Suppose a rule pays `f(T, A, H)` for each of the `H` alpha outside the pool, and late buying never pays. The rule can't tell long-standing holders from
one person who bought all `H` a minute ago. So `H·f` can't be more than that person spent, which is what selling all `H` together would bring. Then `f` is at most the average price of that
sale, and the first sale always brings more than the average. So holders do better by selling first. This holds for any pool in which each purchase raises the price.

**The existing rules sit at the two ends.** With equal weights and no shared funds or protocol alpha, the newer rule pays `T/(A+H)`, the most possible without rewarding late buying. The legacy rule pays `T/H`, all
there is, and has the smallest race.

**Why late buying doesn't pay here.** Whatever somebody buys and sells in the window, they could have done at least as well by only selling and then waiting, if nobody else trades. Buying only moves TAO between them
and the others, so it is enough that no other party gets less. The shared funds sell the same alpha at a higher price. Recent alpha never gets more than selling it back would bring, so the older alpha has at least as much to share as it would have had. The [full proof](../docs/PAYOUT_RULES.md) covers other recent buyers and other people's loans too.

**Why recent alpha can't be paid more.** Suppose a rule pays all recent alpha alike and all older alpha alike, shares out the whole pot, and some older alpha exists. Leave out fees and loans. If it paid more than `back`, somebody who owns the shared funds could buy just before the removal and profit. If it paid more than `e`,
an old holder could sell, buy straight back and profit. So `min(e·X, back)` is the most any such rule can safely pay.

**How long to look back.** A window works if nobody can tell, that far ahead, which subnet will go. In [68 past removals](../docs/SUBNET_BACKTEST_RESULT.md) the line for removal had the
right subnet in first place this often:

| Asked this long before | It was first in line | It was in the first five |
| --- | --- | --- |
| 7 days | 22 of 68 | 53 of 68 |
| 14 days | 8 of 68 | 40 of 68 |
| 30 days | 6 of 68 | 17 of 68 |

That is why `SPAN` is 14 days and not 7. A longer one would leave less to guess from, and would treat more honest buyers as recent.

**What was tried and dropped.**

- *Refund each buyer what they paid.* Two wallets can trade in turn so that one holds a receipt for more than both spent.
- *Pay recent alpha as the newer rule does.* This gives no reward for late buying either, but it makes every recent buyer race to sell.
- *Undo the buying before the shared funds are sold.* A part-owner of the shared funds could then gain by pushing up the price at which they are sold.
- *Treat moved stake as new.* A holder could then make their own old stake recent at no cost, and so lower what other recent buyers get.
- *Remember the least held in this calendar week and the last.* Somebody who buys in the last block of a week is then recent for only seven days and one block.
- *Pay by an average price of the last weeks.* The pot may hold less than that, so somebody still has to be last.

**An optional further step.** Leaving the protocol's own alpha out of the count would leave 85 subnets with a race instead of 94. It is 15% of what would be shared out today.

## Backwards Compatibility

- In legacy subnets, stake held for two windows, 28 days, is paid at least what it is now. So is stake held for 14, unless an earlier purchase in the same row was still young when it was bought.
- In newer subnets it is paid more than now. The TAO comes from what is now recycled as the pool's own share, so less is recycled.
- Recent alpha can be paid less than now, above all where the legacy rule pays more than the price. That includes newly earned alpha. An announcement ahead of the upgrade would give them time to decide.
- Moving stake within a subnet keeps its age. Moving it to another subnet doesn't.
- A purchase costs one more storage read and write. A move costs one more read for each row, and a write for each that has a record afterwards. A sale costs one more read, and a write only if the row has a record. The counting pass reads one more record for each row, so its weight needs a new benchmark.

## Reference Implementation

- [`payout.rs`](payout.rs): the record and the split in whole rao, for equal weights and no loans. In 400,000 random removals a late buyer never gained a single rao, and in 50,000 random moves the two rows together held exactly as much recent alpha as before.
- `radar/payout_rules.py`: `split` is steps 4 to 7 with loans of both kinds and any pool weights, and `touch`, `settle` and `move` are the record.
- `tests/test_payout_rules.py`: the claims in exact fractions, against other recent buyers, loans and several wallets. For small amounts and short spans it also walks every state the record can reach by any order of purchases, sales, moves and waiting. None lets recent alpha count as held for long.

This is reference arithmetic. It has not been built into the subtensor runtime or run on a test network.

## Security Considerations

- **Many wallets.** Splitting purchases doesn't help, because the recent alpha is capped as a whole.
- **Waiting out the window.** Somebody who buys at least two weeks ahead is treated as a holder. They carry the price for that long, and
  mostly without knowing which subnet will go: two weeks before 68 past removals, the next in line was the right one 8 times.
- **Buyers who trade among others.** The argument is about one party when nobody else trades. Somebody who buys early while others are buying can still gain from those who buy after them, as in any market.
- **Lifting what shorts pay.** `ShortSettlePrice` is a slow average, and a buyer who holds the price up for the whole window moves it about a quarter of the way there. Other people's shorts then pay more into the pot, and
  older holders share it, perhaps the buyer among them. On the reading above shorts would pay 5,116 TAO in all and hold 13,197, so 8,081 TAO is the most this could move, over 48 subnets. It pays only if nobody sells into the higher price for two weeks. The same is true
  under both existing rules.
- **Loans opened late.** The argument covers other people's loans but not a buyer who also opens one. Separately, a short is settled by a slow average price. Where the price stands above that average, a
  short opened just before a removal can pay, whichever payout rule is used. On the reading above that was so in 19 subnets, for 37 TAO in all and 16 in the largest. The lending design
  accepts such a profit. If that changes, charging a short opened in the last week at least what it received would close it.
- **One short split into many.** Each short is billed as if it alone bought its tokens back, so many small ones owe less than one of the same size. With shorts at their limit of 20% that is at most 0.74% of the pool, at a steady price.
  Billing all of a subnet's shorts as one and sharing that bill by size would close it. This proposal doesn't change the bills, and the sums are in [the note on the limit](../docs/SHORT_LIMIT.md).
- **Making a rival's stake look new.** A record only changes when its owner's shares change. If others can add stake to somebody's row, that must not lower `long`, and by the steps above it
  can't: adding never lowers either amount. It can only start a record in which the old stake is all held for long. A gift of a speck can do one thing: alpha that the owner buys
  soon after may then take up to 28 days to count, not 14.
- **Cost of a removal.** One more read for each row in a pass that already walks them all.

## Copyright

This document is licensed under [The Unlicense](https://unlicense.org/).
