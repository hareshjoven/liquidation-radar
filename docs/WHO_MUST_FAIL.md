# Who must fail: proving that no gentler crash exists

The Ethereum page names the gentlest one-day crash that breaks a given amount of debt. A search can find such a crash. It cannot show that nothing
smaller works. This page describes how we show that. The code is [`radar/must.py`](../radar/must.py), about 200 lines.

## The question

Measure price moves in units of a typical day, with the usual links between assets taken into account, so that a move `y` has size `|y|`. A
borrower's cushion is a straight-line function of prices, so each borrower `i` has a vector `aᵢ` with one simple rule: they are past their limit
once `aᵢ·y ≥ 1`. Borrower `i` owes `dᵢ`. We want the smallest `|y|` for which the borrowers past their limits owe at least the target `T`.

With thousands of borrowers there are far too many groups to try. In general this kind of problem is known to be hard: it is a relative of finding
the largest set of inequalities that can all hold at once.

## The proof

Suppose a move `y` with `|y| < g` reaches the target. We look for a contradiction.

1. **Cross off.** Borrower `i` cannot fail if no move we still allow has `aᵢ·y ≥ 1`. At first every move shorter than `g` is allowed.
2. **Who must fail.** Let `D` be the debt of everyone not crossed off. If `D < T`, we are done. If `D − dᵢ < T`, the target cannot be met without
   borrower `i`, so borrower `i` fails.
3. **Shrink.** Everyone who must fail has `aᵢ·y ≥ 1`. So any average `q` of their vectors has `q·y ≥ 1`. The moves still allowed form a cap of a ball:
   shorter than `g`, and at least `1/|q|` in the direction of `q`. If `1/|q| > g`, nothing is left and we are done.
   Otherwise go back to step 1 with the smaller cap. The largest `aᵢ·y` over a cap has an exact formula.
4. **Ask.** If nothing changes any more, take one borrower and treat both cases: they fail (step 3 gets a new member) or they do not (step 2
   loses their debt).

When every case is closed, no move shorter than `g` reaches the target. The best average `q` is the shortest one, but step 3 is true for any average.
Rounding in the search for `q` can therefore cost time and never truth.

On the way, each cap's direction is tried as a crash. That sometimes beats the crash we started from.

## What it does on real loans

17,804 positions on Aave v3 core and six Compound v3 markets, Ethereum block 26,702,571, seven assets. `g` is set 0.005% below the best crash found.

| Debt to break | Gentlest crash, in typical days | Borrowers past their limits | Cases needed | Before: best possible was within |
|---|---|---|---|---|
| $10M | 1.8700 | 7 | 1 | 0.00% |
| $25M | 1.8879 | 8 | 1 | 0.00% |
| $50M | 1.8879 | 8 | 1 | 0.00% |
| $100M | 1.8897 | 9 | 1 | 0.00% |
| $250M | 6.8095 | 829 | 241 | 1.5% |
| $500M | 8.4749 | 2,466 | 105 | 1.8% |

The proofs take well under a second each. We also tried cutting all directions into ever smaller cones, which works for five assets. With seven it was
nowhere near done after 400,000 cones, for any of these targets.

## How we checked it

- For small made-up markets, every possible group of borrowers was tried with a standard solver. The answers agree.
- 60,000 random moves just inside each proven size never reach the target.
- 14 mistakes were planted in the code, one at a time. The tests catch all 14.

## What it does not say

- It holds for the recorded positions and the past year's price swings. It says nothing about how likely a crash is tomorrow.
- It can fail to finish when the target needs many small loans and no single one matters. It then reports a wider gap, or none at all.
- Asking who must hold is an old idea in puzzle solvers and scheduling. We have not seen it used for this question, but we have not searched every paper.
