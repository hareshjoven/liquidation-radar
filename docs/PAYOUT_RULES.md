# No simple payout rule can avoid both problems, and one that does better

When Bittensor removes a subnet, a rule decides how much TAO each token gets from the subnet's pool. The chain has used two rules. Under the older one,
someone can profit by buying just before a removal. Under the newer one, holders do best by racing each other to sell. This page proves that no rule
which looks only at the pool at the moment of removal can avoid both. A rule that first undoes
the last two weeks' buying does better than either, and no safe rule of its kind can treat recent buyers better. We looked for an earlier statement of this for Bittensor and found none.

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

## Our rule: undo late buying first

Call a token recent if its holder bought it in the last two weeks, and let `X` be how many there are. The rule:

> Sell the validators' shared funds into the pool, as the chain does now. Then recent tokens get an equal share, or what selling all of them back into the pool
> together would bring, whichever is less. The rest is shared equally among the tokens held for longer. If there are none, it is left over.

So recent tokens are treated much as the chain already treats the shared funds, and their buyers get the proceeds.

**Late buying is useless.** Whatever somebody buys and sells in those two weeks, with any number of wallets and in any order, they could have done at least as well by only
selling and then waiting, if nobody else trades in that time. That holds if they own some of the shared funds, if others have bought lately too, and if others have loans open whose terms don't change.

*Proof.* Write `V(a)` for the TAO in the pool when it holds `a` tokens. Without fees it depends on nothing else, it falls as `a` grows, and it falls more slowly the larger `a` is, because each token sold brings less than
the one before. This is true for every pool weight.

*What they could have done instead.* Say the person began with `M` tokens. Of these, `K` count as held for long at the end, and they also hold `x` recent ones. Tokens held for long are never more than they began with, so
`s = M − K` is not negative. Compare with only selling `s` tokens and waiting. No tokens appear or vanish, so if the pool holds `A` tokens now, it would then hold `A + x`. In both cases they keep the same `K`.
(They may have begun with tokens that were still recent and kept those too. Count them below with other people's recent tokens. Tokens they sold and bought back, or made recent again, are part of `x`.)

*Why it is enough to look at the others.* The pool, the payout and anything left over always add up to the same TAO. So if nobody else ends up with less than in the comparison, this person can't have more.

*The numbers.* The shared funds own `B` tokens. Others hold `N` recent ones, those locked in recent longs included. Shorts pay in a fixed `D`. The pool holds `S = V(A+B)` once the funds are sold, and would hold `S₀ = V(A+B+x)` in the comparison.
Selling all recent tokens back would leave `R = V(A+B+x+N)`, the same in both. The rule pays each recent token `r`, the lesser of the equal rate `e` and `(S−R)/(N+x)`. In the comparison that is `r₀`, the lesser of `e₀` and `(S₀−R)/N`.
At a rate `u`, a token takes `u` out of the pot and a long takes `u` for each token locked in it, less the TAO it took, or nothing.

1. *The shared funds* sell the same `B` tokens into a pool with fewer tokens in it, so they get at least as much.
2. *Other recent buyers.* The `x` extra tokens are the first to be sold back, so each brings at least as much as the other `N` do on average: `S − S₀ ≥ x·(S₀−R)/N ≥ x·r₀`. Two things follow. `S − R ≥ (N+x)·r₀`, so the second part of `r` is at least `r₀`.
   And the pot has grown by at least the `x·r₀` that the extra tokens take at the rate `r₀`. The old pot could pay everybody that rate, so the new one can too, and `e ≥ r₀`. Together, `r ≥ r₀`.
3. *Everything held for longer* shares what the recent tokens leave, so its rate is never below `e`. If `r₀` was `e₀`, its old rate was `e₀` as well, and `e₀ = r₀ ≤ e`. If `r₀` was `(S₀−R)/N`, the recent tokens left `S₀ + D − (S₀−R) = R + D` in the comparison, plus what
   recent longs hand back out of their part. Now they leave at least `S + D − (S−R)`, which is `R + D` too, and longs hand back no less at a higher rate. The same owners share at least as much.
4. *If nobody else has recent tokens,* `R = S₀`. The `x` tokens take at most `S − S₀`, so at least `S₀ + D` is left for the others, and that was the whole pot in the comparison.
5. *If nothing is held for longer,* what the recent tokens leave belongs to nobody, and by the same steps it isn't smaller either. ∎

`tests/test_payout_rules.py` checks this on 4,000 random cases in exact fractions, and on 1,500 more with uneven pools and 80 digits, with loans, shared funds and other late buyers.

**No safe rule is kinder to recent buyers.** Take any rule that sees only how things stand at the removal, pays every recent token alike and every older one alike, the chain's own included, and shares out the whole pot. Leave out fees and loans, and say
some older tokens exist. If the rule ever pays recent tokens more than ours does, somebody could profit.

*Proof.* Ours pays the lesser of two amounts. Say a rule pays more than selling all `X` back would bring. Then somebody who owns the shared funds and no older tokens can buy those `X` just before the removal. The higher price they get for the funds makes up
exactly for the gap between what they spent and what selling back brings after the funds are sold, so whatever the rule pays on top is profit. Say instead that it pays recent tokens more than an equal share. Then somebody who has held `X` tokens for years can sell them
and buy them straight back. The pool is as it was, their tokens are now recent, and they are paid more than the equal share they had. ∎

So the harm that is left for honest late buyers can't be removed by a better formula, only by knowing more about each token.

**It adds no race of its own when nobody bought late.** It is then the older rule, which has the smallest race of any.

**It is fair to honest late buyers, though not generous.** Under the newer rule a small buyer waits for much less than the price. Here, if recent tokens are 5% of what the pool holds,
waiting brings them about 5% less than the price (equal weights, no shared funds), or an equal share if that is lower. So a small one would still rather sell than wait, before fees, but little is at stake. If
the shared funds are large, their sale comes first and recent buyers get back clearly less than they paid.

**It never pays out more than the pool holds,** because it only splits what is there.

### Four rules we tried first, and how they broke

- *Pay recent tokens `T/(A+H)`.* This was on this page for a few hours. It gives no free money either, but it treats everybody who bought in the last week as harshly
  as the newer rule does, so they would all race to sell. The page didn't say so.
- *Give each buyer their money back at most.* This breaks with two wallets. The first buys, the second buys at the higher price, and the first sells back. The second now has a
  receipt for more than the two spent together. That is why our rule looks at all recent tokens together and never at what anybody paid.
- *Undo the buying before selling the shared funds.* This was here for a few hours too. An outside check by another AI model (Gemini) found that somebody who owns part of the shared
  funds could buy late, push up the price at which those funds are sold, and gain more there than they lost on the tokens. With 100 TAO and 100 tokens in the pool, 100 tokens
  of shared funds, all theirs, and 10 tokens held by others, buying 50 tokens gained them 38.9 TAO. Selling the shared funds first closes this.
- *Count tokens moved to another wallet as bought.* This was here for a few hours too. It gave nobody a reason to buy late, but it let a holder make their own old tokens recent at no cost, and so squeeze other recent buyers. With 100 TAO and 100 tokens in the
  pool, 100 recent tokens held by others and 92 older ones, somebody with 90 of those is paid 48.9 TAO by waiting. Moving 80 of them first made it 58.3. Selling 80 and then waiting brings 74.2, so this was no gain over simply selling, but it cost the others for
  nothing. Now tokens keep their age when they move.

`tests/test_payout_rules.py` plays 4,000 random games against the rule in exact fractions: up to four wallets and six trades each, with and without shared
funds, some of them the trader's own, and chain tokens. We ran 120,000 more with uneven pool weights and 80-digit numbers. Buying never helped, and nobody else ever got less for it.

Later checks of this page by the same outside model led to the fourth change above, to a proof that treats loans in the same steps as everything else, and to stating what each claim assumes.

### What it costs

One small record for each holder who bought lately: the block it began, how many of their tokens count as held for long, and how many will two weeks after that block. It changes only when the
holder's balance does, so nothing runs in the background, and somebody who only sells never needs one. A single purchase stops being recent after exactly two weeks. If the same holder buys again
in between, the second purchase takes between two and four. Nothing ever takes less than two. `touch`, `settle` and `move` in `radar/payout_rules.py` are the whole of it. One test compares the first two with the full history of 3,000 random holders. Another lets 12,000 holders, three at a time, also send each other tokens. A third goes through every state that two or three holders of up to four tokens can reach, with a span of two to four blocks, by buying, selling, sending and waiting in any order and for any length of time. In none of them do more tokens count as held for long than there were all through the last span.

An earlier version counted in calendar weeks. The same outside check pointed out that somebody who bought in the last block of a week waited only seven days and one block. This one has no such edge.

- Tokens keep their age when they move to another wallet, the newest going first, as in a sale. With one record for each holder that is not always exact, and it only ever errs towards recent: tokens sent to somebody who has a record of their own may
  count as held for long a little later than they would have. A gift never makes the tokens somebody already had count later. It can do that to tokens they buy afterwards, which then take up to four weeks. The chain already carries another kind of record, its
  conviction locks, along with stake that moves.
- Rewards would count too if the chain counted tokens. It already keeps staked tokens as shares of a validator's total, and a share that grows isn't a purchase, so counting shares avoids most
  of that. What miners, validators and owners newly earn would still count as recent.
- It doesn't help against somebody who sees a removal coming more than two weeks ahead, though they then carry the price risk until then. They also have to
  guess: in 68 past removals, the next in line was the right one 8 times two weeks before, and 22 times one week before ([measured here](SUBNET_BACKTEST_RESULT.md)).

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
none, whatever part of the older tokens and of the shared funds they own, as long as the purchase doesn't move the slow price that shorts pay by. A purchase just before the removal doesn't. Under the newer rule it is none for somebody who owns up to three quarters of the older tokens and all of the
shared funds. Somebody who owned all of both could profit in 18 subnets. The cause is the shorts in them: what a short pays at a removal doesn't grow when somebody buys, and a buyer gets a larger share of it. With no
loans the newer rule gives nobody a profit either, but that depends on pool weights being almost exactly equal, as they are today: with a weight of three
quarters on TAO, a large holder could profit there too.

In the 35 subnets that are under the newer
rule, holders together would be paid 15,170 TAO. Under the older rule, or ours, it would be 28,759 TAO. The row for our rule assumes that nobody bought
lately, because we don't know who did. Small recent buyers would still rather sell than wait, in every subnet, before fees.

**One more step the chain could take.** All three rules give the chain's own tokens in a subnet a share like everybody else's. Those tokens have nobody to race and nobody to reward. If our
rule left them out, 85 subnets would still have a race instead of 94, and 54 would have neither problem. Buying late would still never pay, by the same proof. Across all
139 subnets that share is 263,883 of the 1,793,744 TAO that would be shared out, or 15%.

**Loans.** Since December 2026 people can borrow against a subnet on Bittensor itself. At a removal, shorts pay for the alpha they owe and longs return their TAO and then share the payout. `radar/lending.py`
reads the loans. Earlier versions of this page left them out, so their figures differ a little. Our proof covers buying tokens when others have loans open, with one exception. A short pays by a slow average of the
price, and somebody who buys early and holds the price up for two weeks also lifts that average. Other people's shorts then pay more, and older holders share it, perhaps the buyer among them. At today's setting two weeks move the average about a quarter of the way
to a new price. Today's 48 subnets with shorts would collect 5,116 TAO from them, and 13,197 if every short paid all it has, so 8,081 TAO is the most this could add, all subnets together. It is a gain only if nobody sells into the higher price for two weeks. It does not cover somebody who also opens a loan just before the removal. A short pays by a slow average price, not today's, and never more than it holds. Where the price stands
above that average, a short opened minutes before a removal could pay. On this reading that is so in 19 subnets, for about 37 TAO in total and at most 16 in one, and in none of the ten next in line. It is the chain's
lending rule that allows this, whichever payout rule is used, and its published design accepts such a profit.

## What it leaves out

Fees, which make buying late a little less attractive. With a fee, a rule that looks only at the pool could avoid both problems where few tokens are outside it, because the first seller gets less than the price too. Doubt about whether the removal happens at all. Other people trading at the same time: somebody who
buys early while others are buying can still gain from those who buy after them, as in any market. The table shows what the rules would allow, not what anybody has earned.
