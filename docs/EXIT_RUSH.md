# A rush for the exit

If everybody knew a subnet was about to be removed, would its holders do better by selling now or by waiting for the payout? We found nobody who had
worked this out for Bittensor, so here is the answer and the proof. `rush` in `radar/subnets.py` computes it. `tests/test_subnets.py` checks the claims
below for equal weights with exact fractions, and `rush` itself with ordinary arithmetic.

## Setting

A subnet's pool holds `T` TAO and `A` tokens. Holders have `H` tokens outside the validators' shared funds. The funds hold `B` tokens and the chain holds
`P` that also take part in the payout. After holders have sold `s` tokens into the pool:

- **the next seller gets**, per token on a very small sale, `sell(s) = T·A / (A+s)²`, when the pool weighs both sides equally. Selling `d` tokens at once
  brings `T·A / ((A+s)·(A+s+d))` for each;
- **those who stay get**, for one token, `stay(s) = T·A / (A+s+B) / (H−s+P + C)`. The funds' tokens are sold into the pool first.

`C` depends on when the subnet was registered. The chain counts the pool's own tokens as holders only for subnets registered after block 8,334,450. For
those `C = A+s+B`. For older ones `C = 0`. The rule is `dissolution_counts_pool_alpha` in the chain's code.

## Newer subnets: no brake

Here `H−s+P+C` is `H+P+A+B`, whatever `s` is. As `s` is at most `H`, that is at least `A+s`, and strictly more unless every holder has sold and `P` and
`B` are zero. `A+s+B` is at least `A+s` as well. So

`stay(s) = T·A / ((A+s+B)·(H+P+A+B)) < T·A / (A+s)² = sell(s)` for every `s < H`.

`stay(s)` also falls as `s` grows, so anybody who sells later only makes waiting worse. Selling next is therefore better than waiting, however many others
sell before or after.

This isn't only true of small sales. A holder who sells `d` tokens at once can't push `s+d` above `H`, so each brings at least `T·A / ((A+s)·(A+H))`, and
`stay(s)` is never more than that. The two are equal in one case: the last holder sells everything left, and `B` and `P` are zero. This is for a subnet with no open loans.

## Older subnets: a brake

Here `sell(s) / stay(s) = (A+s+B)·(H−s+P) / (A+s)²`. Both `(A+s+B)/(A+s)` and `(H−s+P)/(A+s)` fall as `s` grows, so the ratio crosses 1 at most once. A
rush stops there. With no shared funds and no chain tokens that point is `s = (H−A)/2`, and if holders have fewer tokens than the pool, it never starts.
With many of either, a rush can start even then, and one that has started may not stop: that takes `(A+H+B)·P ≥ (A+H)²`. The nearest subnet today reaches a third of that.

## Any weights

Most pools are close to equal weights but not exactly there. Call the token's weight divided by TAO's `r`, so equal weights mean `r = 1`. The pool then
holds `T·(A/(A+s))^r` TAO after a sale, a seller gets `r` times that divided by `A+s`, and

`sell(s) / stay(s) = r · ((A+s+B)/(A+s))^r · (H−s+P+C)/(A+s)`.

For a newer subnet `H−s+P+C` is still `H+P+A+B`. So in both kinds every factor stays level or falls as `s` grows, and there is at most one stopping point
whatever the weights are. Putting in `s = H` says exactly when there is none. In a newer subnet a rush never stops if

`r · (1 + B/(A+H))^r · (1 + (P+B)/(A+H)) ≥ 1`,

which always holds when the token weighs at least as much as TAO. With a lighter token and `B = P = 0` it stops at `s = r·(A+H) − A`, close
to the end when the weights are nearly equal. In an older one, `s = 0` says when a rush
starts at all: when `r · (1 + B/A)^r · (H+P)/A > 1`.

## What a rush does to holders as a group

With equal weights and no shared funds or chain tokens (`B = P = 0`), nothing. In a newer subnet sellers get `T·s/(A+s)` and the rest get `T·A/(A+s)·(H−s)/(H+A)`, which
always add up to `T·H/(H+A)`. In an older one they add up to `T` as long as
somebody stays; if everybody sells, what is left in the pool goes to nobody. A rush only moves TAO from those who wait to those who leave first.

With shared funds it does change the total. The funds' tokens are sold last, so whoever leaves first also leaves them a worse price. On the reading below,
holders in the most extreme subnet would together get more than twice as much if all of them left first.

## When the fear feeds itself

The chain removes the subnet with the lowest slow-moving price, and a rush pushes that price down. So for some subnets the rush is enough to put them
first in line for the removal it fears. `feared` in `radar/subnets.py` finds them: it sells as many tokens as the rush would, holds the price there for a week, and asks
whether the subnet is then first in line although it would not have been otherwise. Being first in line isn't yet a removal: the network must be full and a
newcomer must pay to register.

## Measured

On 25 December 2026 (block 9,799,732), with each pool's own weights instead of equal ones and open loans settled first: 139 trading subnets. In 34 of the 35 newer ones selling next beats waiting at every
point. The exception is Honmono, where a rush would stop once 95% are sold. Its shorts owe about 40 TAO to a pool of 326, and that debt doesn't shrink as holders sell, so the last few would do better to wait. Without loans it would be all 35, as proved above.
Of the 104 older ones, a rush never starts in 42, and in the other 62 it stops by the time 50% of holders' tokens are sold.
For 8 subnets, all newer ones, the rush alone would put them first in line within a week.

## What it leaves out

Fees, new buyers, and any doubt about whether the removal happens at all. It is not a reason to sell: a subnet is removed only when it is first in line
and a newcomer needs its place.

Could another payout rule avoid this? [Not one that looks only at the pool](PAYOUT_RULES.md), but there is one that does better.
