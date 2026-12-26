# How far can shorts push a subnet?

Since 15 December 2026 anybody can short a subnet on Bittensor itself. A short sells borrowed tokens, which lowers the price, and the subnet with the
lowest slow price is the next to be removed. So how much of that can shorts do on their own? We found nobody who had worked this out, so here is the
answer and its proof. It is for holders, subnet teams and whoever sets the limit. `shorted`, `fallen` and `short_limit_for_last` in `radar/subnets.py`
compute it, and the page does the same sums in the browser.

## The answer

The chain has one limit per subnet: all open shorts together may take at most a share `s` of the TAO in its pool. **If nobody else trades, shorts can never
bring the price below `1/(1+s)` of where it was, however many there are and however they are sized.** At today's 20% that is a fall of 16.7%.

## Why

Call the pool's TAO `T` and its tokens `A`. Today's kind of short does this for `q` tokens:

1. it lifts `q` tokens and the matching TAO, `L = q·T/A`, out of the pool;
2. it sells the `q` tokens back into the pool for `P` TAO.

Afterwards the pool holds `A` tokens again and `T − L − P` TAO. The price is TAO over tokens times a fixed weight, so it falls exactly as the TAO does,
whatever the pool's weights are.

The chain allows the short only if the sum of `B + L` over all open shorts is at most `s` times the smaller of the pool's TAO when the block began and its
TAO now, `T'`. `B` is the larger of `P` and the tokens' worth at the slow price, so `B ≥ P`. With nobody else trading, `T'` is the first `T` less the sum
of `L + P`. Therefore

`T − T' = Σ(L + P) ≤ Σ(L + B) ≤ s·T'`, which gives `T' ≥ T/(1+s)`. ∎

Many small shorts opened while the slow price is no higher than the price get as close to this as you like, so the bound can't be improved.

Two more cases follow in the same way:

- **Shorts already open.** If they have taken a share `c` of what is left in the pool, the price can still fall to `(1+c)/(1+s)` of today's.
- **Minted shorts.** The chain has a second kind, switched off today, that sells new tokens and lifts no TAO. The pool's TAO still can't fall below
  `T/(1+s)`, but tokens pile up in it, so the price can fall to `(1/(1+s))^(1/w)`, where `w` is the weight of TAO's side. At equal weights that is the square:
  30.6% at a 20% limit.

`tests/test_lending.py` plays 3,000 random series of up to 60 shorts in exact fractions, with limits from 1% to 300%. None passes the bound and hundreds end within 2% of it.

## What it does to the line

The limit started at 1% with shorts lasting 7 days. We read each change from the chain's own history:

| When (UTC) | Limit | Longest a short may stay open |
| --- | --- | --- |
| 15 December, 18:49 | 1% | 7 days |
| 16 December, 13:51 | 5% | 7 days |
| 18 December, 15:53 | 10% | 7 days |
| 18 December, 20:45 | 10% | 365 days |
| 21 December, 23:14 | 20% | 365 days |

The chain's design notes say the limit will be raised step by step. This is what each step could do, at block 9,804,611 on 26 December 2026. Each of the
128 trading subnets in line is pushed on its own, with every other price held where it is for 30 days:

| Limit | Largest fall | Places lost, middle case | Places lost, most | Subnets that lose 10 or more | Could end lowest of those that trade |
| --- | --- | --- | --- | --- | --- |
| 1% | 1.0% | 0 | 3 | 0 | 1 |
| 5% | 4.8% | 2 | 7 | 0 | 1 |
| 10% | 9.1% | 4 | 11 | 5 | 1 |
| **20%, today** | **16.7%** | **7** | **15** | **39** | **1** |
| 50% | 33.3% | 16 | 33 | 101 | 1 |
| 100% | 50.0% | 23 | 49 | 111 | 4 |
| 200% | 66.7% | 36 | 68 | 116 | 22 |
| 300% | 75.0% | 45 | 75 | 117 | 43 |

The one that "could end lowest" at every step already is. So at 20% shorts alone can't make any other subnet the lowest, as long as today's lowest is there.
The first removals go to subnets that never started trading, whose price is zero.

## Splitting a short

When a subnet is removed, each short pays for its `q` tokens as if it alone bought them back. One short, at a steady price, owes exactly what it took. The same size split
over many small ones owes less, because each is priced as if the others weren't there. The chain's notes say so and accept the cost. With this limit it can be
worked out. At the bound, and before interest, many small shorts take `½·(1 − 1/(1+s))` of the pool between them and owe `½·ln(1+s)/(1+s)`. The gap is

| Limit | 1% | 5% | 10% | 20% | 50% | 100% | 200% |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Share of the pool | 0.00% | 0.06% | 0.21% | 0.74% | 3.15% | 7.67% | 15.02% |

It is small now and would be 37 times as large at 100% as at 10%. That is worth weighing before the limit is raised.

**It has a simple fix: settle all of a subnet's shorts as one, then share the bill by size.** Let `x` be all their tokens as a share of the pool's. In the
limit of many small shorts at a steady price the pool's TAO ends at `e^(−2x)` of its start, they took `(1 − e^(−2x))/2`, and as one they owe `x·e^(−2x)/(1−x)`.
They owe at least what they took when `ln((1+x)/(1−x)) ≥ 2x`, which holds for every `x` from 0 to 1, as its series is `2x + 2x³/3 + …`. The price of this
fix: a short's bill then depends on the others. With the limit full at 20%, small shorts would owe 10.0% more than they do under today's rule.

## What this leaves out

- **Other people.** The bound is for shorts alone. If holders sell as well, the price can end lower, and shorts may be what scares them.
- **New TAO.** The chain adds TAO and tokens to pools all the time. The table holds every price still, so it is not a forecast.
- **The slow price.** At a removal the chain uses slow averages, not the price of the moment, so real bills differ from the steady-price ones above.
- **Equal weights** are assumed for the splitting sums, though not for the price bound.
- **Changes.** The limit, the kind of short and the rest can be changed by the chain's root key at any time. The page reads them live.

## Where the rules come from

`pallets/lending` in [the chain's code](https://github.com/opentensor/subtensor/tree/main/pallets/lending), its notes `docs/lending/SPEC-v2.3.md`, and the storage items
`ShortParamsStore`, `ShortFunding`, `IsShortingEnabled` and the open positions, read from public nodes.
