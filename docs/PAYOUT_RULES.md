# No payout rule can avoid both problems

When Bittensor removes a subnet, a rule decides how much TAO each token gets from the subnet's pool. The chain has used two rules. Under the older one,
someone can profit by buying just before a removal. Under the newer one, holders do best by racing each other to sell. This page proves that it had to be
one or the other: a rule that looks only at the pool at the moment of removal can't avoid both. A rule that also remembers who bought late does better
than either. We looked for an earlier statement of this for Bittensor and found none.

`radar/payout_rules.py` computes the numbers, and `tests/test_payout_rules.py` checks the claims in exact fractions.

## Setting

The pool holds `T` TAO and `A` tokens. Holders have `H` tokens outside it. A rule is any formula `f(T, A, H)` for the TAO paid per token. It has no
memory: it sees where the pool ended up, not how it got there. Two things we would like:

- **No free money.** Nobody can come out ahead by buying tokens just before the removal and collecting the payout.
- **No race.** A holder who waits is paid at least what the next token sold would bring.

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

## The way out: remember

Pay tokens bought in the last while (a week, say) `T/(A+H)` each. Share everything else among the tokens held for longer.

- A late buyer gets no more than the purchase cost. Someone who already holds tokens gains nothing by buying more either.
- If nobody bought late, everybody is paid as under the older rule, so the race is the smallest possible.
- It never pays out more than the pool holds.

It costs the chain some storage: the least each holder has had over that time. It doesn't help against somebody who sees a removal coming more than a
week ahead, though they then carry the price risk for that week.

## Measured

On today's subnets, with each pool's own weights, the validators' shared funds and the chain's own tokens included (block 9,798,240, 25 December 2026):

| Rule | Buying just before pays off | Holders would race to sell | Neither | Furthest a race goes |
| --- | --- | --- | --- | --- |
| Older: share it among holders | 47 | 92 | 0 | 49% sold |
| Newer: count the pool's tokens too | 0 | 139 | 0 | never stops |
| With a memory | 0 | 92 | 47 | 49% sold |

The proof says every subnet must have at least one of the two problems under a rule without a memory. Here each has exactly one. In the 35 subnets that are under the newer
rule, holders together would be paid 14,784 TAO. Under the older rule, or the one with a memory, it would be 28,002 TAO.

## What it leaves out

Fees, which make buying late a little less attractive. Doubt about whether the removal happens at all. Other people trading at the same time: if several
buy late, they share the gain. The table shows what the rules would allow, not what anybody has earned.
