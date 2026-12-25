# No simple payout rule can avoid both problems, and one that does better

When Bittensor removes a subnet, a rule decides how much TAO each token gets from the subnet's pool. The chain has used two rules. Under the older one,
someone can profit by buying just before a removal. Under the newer one, holders do best by racing each other to sell. This page proves that no rule
which looks only at the pool at the moment of removal can avoid both. A rule that first undoes
the last week's buying does better than either. We looked for an earlier statement of this for Bittensor and found none.

`radar/payout_rules.py` computes the numbers, and `tests/test_payout_rules.py` checks the claims in exact fractions.

## Setting

The pool holds `T` TAO and `A` tokens. Holders have `H` tokens outside it. A rule is any formula `f(T, A, H)` for the TAO paid per token. It has no
memory: it sees where the pool ended up, not how it got there. Two things we would like:

- **No free money.** Nobody can come out ahead by buying tokens just before the removal and collecting the payout.
- **No race.** A holder who waits is paid at least what the next token sold would bring.

We assume that there are tokens outside the pool, that many people hold them, and that each holds too little to move the price much. Somebody who holds
everything has nobody to race. Tokens can be split as finely as anyone likes. A few large holders could also wait for each other under a rule that threatens to pay nothing once anybody sells.

## The proof

Suppose there is no free money. The rule can't tell whether today's holders have been there for years or whether one person bought all `H` tokens a
minute ago. If it was one person, they paid the pool's whole price curve for those tokens, so the payout for all `H` may not exceed that cost:

`H · f ≤ cost of buying all H tokens = what selling all H together would bring`.

So `f` is at most the **average** price of selling everything together. In a pool each sale brings less than the one before, so that average is below the
price of the first sale. The next seller therefore always gets more than anybody who waits, and the race is on. ∎

Nothing here depends on Bittensor's pricing formula. It holds for any pool where each purchase raises the price.

## The two rules sit at the two ends

This section takes the simplest pool: equal weights, no shared funds and no tokens of the chain's own. The measured table below includes all three.

Selling all `H` together brings `T·H/(A+H)`, so the most a rule without free money can pay is `T/(A+H)`. **That is exactly the
newer rule.** It is the most generous rule that gives late buyers nothing, and under it a race never stops ([proof](EXIT_RUSH.md)).

No rule can pay out more than the pool holds, so `f ≤ T/H`. **That is exactly the older rule.** It has the smallest race of any rule: none at all if
`H ≤ A`, and otherwise it stops once `(H−A)/2` tokens are sold. Its price is free money. With `T`, `A` and `H` counted
after the purchase, buying `x` tokens costs `T·x/(A+x)` and brings `T·x/H`. That is a profit whenever `H < A+x`: when there are now fewer tokens outside
than the pool held before.

## Our rule: undo the last week's buying first

Call a token recent if its holder bought it in the last week, and let `X` be how many there are. The rule:

> Sell the validators' shared funds into the pool, as the chain does now. Then recent tokens get an equal share, or what selling all of them back into the pool
> together would bring, whichever is less. The rest is shared equally among the tokens held for longer. If there are none, it is left over.

So recent tokens are treated much as the chain already treats the shared funds, and their buyers get the proceeds.

**Late buying is useless.** Whatever somebody buys and sells in that week, with any number of wallets and in any order, they could have done at least as well by only
selling and then waiting, if nobody else trades. That holds even if they also own some of the shared funds.

*Proof.* The trades and the payout only move a fixed amount of TAO between people. So it is enough to show that nobody else ends up with less than if this person had
only sold. Say they hold `X` recent tokens. Had they only sold, the pool would now hold `X` more tokens, and it doesn't matter how it got there: how much TAO a pool holds depends only on how many tokens
are in it. Let `R` be the TAO that would then be left after the shared funds are sold, and `S` what is left now. Selling the recent tokens back brings `S − R`.

- *Whoever owns the shared funds* gets at least as much as without the buying, because the same tokens are sold at a higher price.
- *Tokens held for longer* share what the recent ones don't get. Recent ones never get more than `S − R`, so at least `R` is left, which is all that the others would have shared
  without the buying. The chain's own tokens count among them. ∎

**It adds no race of its own when nobody bought late.** It is then the older rule, which has the smallest race of any.

**It is fair to honest late buyers, though not generous.** Under the newer rule a small buyer waits for much less than the price. Here, if recent tokens are 5% of what the pool holds,
waiting brings them about 5% less than the price (equal weights, no shared funds), or an equal share if that is lower. So they would still rather sell than wait, but little is at stake. If
the shared funds are large, their sale comes first and recent buyers get back clearly less than they paid.

**It never pays out more than the pool holds,** because it only splits what is there.

### Three rules we tried first, and how they broke

- *Pay recent tokens `T/(A+H)`.* This was on this page for a few hours. It gives no free money either, but it treats everybody who bought in the last week as harshly
  as the newer rule does, so they would all race to sell. The page didn't say so.
- *Give each buyer their money back at most.* This breaks with two wallets. The first buys, the second buys at the higher price, and the first sells back. The second now has a
  receipt for more than the two spent together. That is why our rule looks at all recent tokens together and never at what anybody paid.
- *Undo the buying before selling the shared funds.* This was here for a few hours too. An outside check by another AI model (Gemini) found that somebody who owns part of the shared
  funds could buy late, push up the price at which those funds are sold, and gain more there than they lost on the tokens. With 100 TAO and 100 tokens in the pool, 100 tokens
  of shared funds, all theirs, and 10 tokens held by others, buying 50 tokens gained them 38.9 TAO. Selling the shared funds first closes this.

`tests/test_payout_rules.py` plays 4,000 random games against the rule in exact fractions: up to four wallets and six trades each, with and without shared
funds, some of them the trader's own, and chain tokens. We ran 120,000 more with uneven pool weights and 80-digit numbers. Buying never helped, and nobody else ever got less for it.

### What it costs

Three small numbers for each holder: a week, the fewest tokens they held in it, and the fewest in the week before, each counting what they held when that week began. They change only when the
holder's balance changes, so nothing runs in the background. Tokens above the lower of the two amounts are recent. That looks back between one and two weeks, never less than one.
`lows` in `radar/payout_rules.py` is the whole of it, and a test compares it with the full history of 300 random holders.

- Moving tokens to another wallet would count as buying.
- Rewards would count too if the chain counted tokens. It already keeps staked tokens as shares of a validator's total, and a share that grows isn't a purchase, so counting shares avoids most
  of that. What miners and validators newly earn in those weeks would still count as recent.
- It doesn't help against somebody who sees a removal coming more than a week or two ahead, though they then carry the price risk until then. They also have to
  guess: in 68 past removals, the next in line was the right one 22 times a week before, and 8 times two weeks before ([measured here](SUBNET_BACKTEST_RESULT.md)). Counting in
  fortnights instead of weeks would look back at least 14 days and take no more memory.

The rule is written up as a [draft proposal](../proposal/BIT-draft.md) for Bittensor's own process, with its arithmetic in Rust. It has not been submitted.

## Measured

On today's subnets, with each pool's own weights, the validators' shared funds and the chain's own tokens included, and with every open loan settled as the chain settles it (block 9,799,732,
25 December 2026):

| Rule | Buying just before pays off | Holders would race to sell | Neither | Furthest a race goes |
| --- | --- | --- | --- | --- |
| Older: share it among holders | 45 | 94 | 0 | 50% sold |
| Newer: count the pool's tokens too | 0 | 139 | 0 | never stops |
| Ours: undo late buying first | 0 | 94 | 45 | 50% sold |

![Each trading subnet as a dot under the three payout rules](pictures/rules.webp)

The proof says that such a rule must fail somewhere, not that it fails on every subnet. On today's 139, each of the chain's rules has exactly one of the two problems on every subnet.

The first column is about somebody who arrives with nothing. Somebody who already owns all of the shared funds in a subnet could profit in 60 subnets under the older rule. Under ours it is
none, whatever part of the older tokens and of the shared funds they own. Under the newer rule it is none for somebody who owns up to three quarters of the older tokens and all of the
shared funds. Somebody who owned all of both could profit in 18 subnets. The cause is the shorts in them: what a short pays at a removal doesn't grow when somebody buys, and a buyer gets a larger share of it. With no
loans the newer rule gives nobody a profit either, but that depends on pool weights being almost exactly equal, as they are today: with a weight of three
quarters on TAO, a large holder could profit there too.

In the 35 subnets that are under the newer
rule, holders together would be paid 15,170 TAO. Under the older rule, or ours, it would be 28,759 TAO. The row for our rule assumes that nobody bought in
the last week, because we don't know who did.

**One more step the chain could take.** All three rules give the chain's own tokens in a subnet a share like everybody else's. Those tokens have nobody to race and nobody to reward. If our
rule left them out, 85 subnets would still have a race instead of 94, and 54 would have neither problem. Buying late would still never pay, by the same proof. Across all
139 subnets that share is 263,883 of the 1,793,744 TAO that would be shared out, or 15%.

**Loans.** Since December 2026 people can borrow against a subnet on Bittensor itself. At a removal, shorts pay for the alpha they owe and longs return their TAO and then share the payout. `radar/lending.py`
reads the loans. Earlier versions of this page left them out, so their figures differ a little. Our proof still covers buying tokens when others have loans open, because everybody else's payout,
including a long's, can only rise with what is left in the pool. It does not cover somebody who also opens a loan just before the removal. A short pays by a slow average price, not today's, and never more than it holds. Where the price stands
above that average, a short opened minutes before a removal could pay. On this reading that is so in 19 subnets, for about 37 TAO in total and at most 16 in one, and in none of the ten next in line. It is the chain's
lending rule that allows this, whichever payout rule is used, and its published design accepts such a profit.

## What it leaves out

Fees, which make buying late a little less attractive. Doubt about whether the removal happens at all. Other people trading at the same time: somebody who
buys early in a week of buying can still gain from those who buy after them, as in any market. The table shows what the rules would allow, not what anybody has earned.
