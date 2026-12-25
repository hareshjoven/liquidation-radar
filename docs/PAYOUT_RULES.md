# No simple payout rule can avoid both problems, and one that does better

When Bittensor removes a subnet, a rule decides how much TAO each token gets from the subnet's pool. The chain has used two rules. Under the older one,
someone can profit by buying just before a removal. Under the newer one, holders do best by racing each other to sell. This page proves that it had to be
one or the other: a rule that looks only at the pool at the moment of removal can't avoid both. A rule that first undoes
the last week's buying does better than either. We looked for an earlier statement of this for Bittensor and found none.

`radar/payout_rules.py` computes the numbers, and `tests/test_payout_rules.py` checks the claims in exact fractions.

## Setting

The pool holds `T` TAO and `A` tokens. Holders have `H` tokens outside it. A rule is any formula `f(T, A, H)` for the TAO paid per token. It has no
memory: it sees where the pool ended up, not how it got there. Two things we would like:

- **No free money.** Nobody can come out ahead by buying tokens just before the removal and collecting the payout.
- **No race.** A holder who waits is paid at least what the next token sold would bring.

We assume that there are tokens outside the pool, that many people hold them, and that each holds too little to move the price much. Somebody who holds
everything has nobody to race. A few large holders could also wait for each other under a rule that threatens to pay nothing once anybody sells.

## The proof

Suppose there is no free money. The rule can't tell whether today's holders have been there for years or whether one person bought all `H` tokens a
minute ago. If it was one person, they paid the pool's whole price curve for those tokens, so the payout for all `H` may not exceed that cost:

`H · f ≤ cost of buying all H tokens = what selling all H together would bring`.

So `f` is at most the **average** price of selling everything together. In a pool each sale brings less than the one before, so that average is below the
price of the first sale. The next seller therefore always gets more than anybody who waits, and the race is on. ∎

Nothing here depends on Bittensor's pricing formula. It holds for any pool where each purchase raises the price.

## The two rules sit at the two ends

With equal weights, selling all `H` together brings `T·H/(A+H)`, so the most a rule without free money can pay is `T/(A+H)`. **That is exactly the
newer rule.** It is the most generous rule that gives late buyers nothing, and under it a race never stops ([proof](EXIT_RUSH.md)).

No rule can pay out more than the pool holds, so `f ≤ T/H`. **That is exactly the older rule.** It has the smallest race of any rule: none at all if
`H ≤ A`, and otherwise it stops once `(H−A)/2` tokens are sold. Its price is free money. With `T`, `A` and `H` counted
after the purchase, buying `x` tokens costs `T·x/(A+x)` and brings `T·x/H`. That is a profit whenever `H < A+x`: when there are now fewer tokens outside
than the pool held before.

## Our rule: undo the last week's buying first

Call a token recent if its holder bought it in the last week, and let `X` be how many there are. The rule:

> Recent tokens get an equal share, or what selling all of them back into the pool together would bring, whichever is less. The rest is shared equally among
> the tokens held for longer. If there are none, it is left over.

The chain already sells one kind of holding, the validators' shared funds, back into the pool before it pays a removal. This does the same with recent
tokens, and gives the proceeds to their buyers.

**Late buying is useless.** Whatever somebody buys and sells in that week, with any number of wallets and in any order, they could have done at least as well by only
selling and then waiting, if nobody else trades. *Proof.* Say they held `m` tokens before, still hold `L` of those, and hold `X` recent ones.
Selling all `X` back takes the pool exactly to where it would be if they had only sold `m − L`: a pool's state depends on how many tokens are in it, not on the
path.

- *If the buying is undone,* the recent tokens bring exactly what takes the pool there, and the rest is shared from there. So they get exactly what selling
  `m − L` and waiting would have given. Everybody else also gets what they would have got without them.
- *If an equal share is less than that,* the recent tokens lose something, and it goes to all the long-held ones. This person holds at most all of those, so
  they get back at most what they lost. Selling the shared funds comes in between, and brings more after a purchase than before, but never by more than
  the purchase cost. ∎

**It keeps the smallest race.** If nobody bought in the last week, it is the older rule.

**It is fair to honest late buyers.** Under the newer rule a small buyer waits for much less than the price. Here, if recent tokens are 5% of what the pool holds,
waiting brings them about 5% less than the price (equal weights, no shared funds), or an equal share if that is lower.

**It never pays out more than the pool holds,** because it only splits what is there.

### Two rules we tried first, and how they broke

- *Pay recent tokens `T/(A+H)`.* This was on this page for a few hours. It gives no free money either, but it treats everybody who bought in the last week as harshly
  as the newer rule does, so they would all race to sell. The page didn't say so.
- *Give each buyer their money back at most.* This breaks with two wallets. The first buys, the second buys at the higher price, and the first sells back. The second now has a
  receipt for more than the two spent together. That is why our rule looks at all recent tokens together and never at what anybody paid.

`tests/test_payout_rules.py` plays 4,000 random games against the rule in exact fractions: up to four wallets and six trades each, with and without shared
funds and chain tokens. We ran 120,000 more with uneven pool weights and 80-digit numbers. Buying never helped, and it changed nothing whenever it was undone.

### What it costs

Three small numbers for each holder: a week, the fewest tokens they held in it, and the fewest in the week before. They change only when the
holder's balance changes, so nothing runs in the background. Tokens above the lower of the two amounts are recent. That looks back between one and two weeks, never less than one.
`lows` in `radar/payout_rules.py` is the whole of it, and a test compares it with the full history of 300 random holders.

- Moving tokens to another wallet would count as buying.
- Rewards would count too if the chain counted tokens. It already keeps staked tokens as shares of a validator's total, and a share that grows isn't a purchase, so counting shares avoids most
  of that. What miners and validators newly earn in those weeks would still count as recent.
- It doesn't help against somebody who sees a removal coming more than a week or two ahead, though they then carry the price risk until then.

## Measured

On today's subnets, with each pool's own weights, the validators' shared funds and the chain's own tokens included (block 9,798,240, 25 December 2026):

| Rule | Buying just before pays off | Holders would race to sell | Neither | Furthest a race goes |
| --- | --- | --- | --- | --- |
| Older: share it among holders | 47 | 92 | 0 | 49% sold |
| Newer: count the pool's tokens too | 0 | 139 | 0 | never stops |
| Ours: undo late buying first | 0 | 92 | 47 | 49% sold |

The proof says every subnet must have at least one of the two problems under a rule that looks only at the pool. Here each has exactly one. In the 35 subnets that are under the newer
rule, holders together would be paid 14,784 TAO. Under the older rule, or ours, it would be 28,002 TAO. The row for our rule assumes that nobody bought in
the last week, because we don't know who did.

## What it leaves out

Fees, which make buying late a little less attractive. Doubt about whether the removal happens at all. Other people trading at the same time: somebody who
buys early in a week of buying can still gain from those who buy after them, as in any market. The table shows what the rules would allow, not what anybody has earned.
