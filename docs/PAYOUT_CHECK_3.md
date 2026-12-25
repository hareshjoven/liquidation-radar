# Checking the payout, third rule: said one block ahead

Written on 25 December 2026, before the second check was run on the removals it is scored on.

**Why a third.** The second rule (`PAYOUT_CHECK_2.md`) explains a payout after the fact: it uses the subnet's TAO as it stood when the first holder was paid.
A reader wants to know earlier. Between the removal and the first payment the chain does one more thing. The validators' shared funds hold alpha
in one account, and the chain sells all of it into the subnet's own pool first. That lowers the TAO that is left for everyone else, and it takes the funds'
alpha out of the count. On subnet 57 the funds held 54,474 alpha, 9% of what was staked, and the sale took 94 TAO of 1,108.

**The rule.** Everything is read one block before the removal.

1. Add the pool's two waiting reserves (`BalancerTaoReservoir`, `BalancerAlphaReservoir`) to its TAO and alpha.
2. Sell the funds' alpha `b` into the pool: TAO left = TAO x (alpha / (alpha + b)) ^ ((1 - q) / q), with `q` the pool's TAO weight. Fees are left out.
3. One alpha is paid the TAO left, divided by `TotalAlphaStaked` - `b` + the protocol's alpha, plus the pool's alpha after the sale for subnets registered
   after the start block.

Where the chain did not keep `TotalAlphaStaked` yet, the sum over the paid accounts from the second check is used instead. Where the funds held nothing and
the reserves were empty, this rule is the second one with a different source for the staked alpha.

**The test.** The same removals as the second check, with the same five left out because they were already seen. A removal is right when the rule is within
0.1% of what everyone but the owner was paid for one alpha. The rule is right if that holds for at least 95% of those that can be read. The removals where the
funds held alpha are also counted on their own, because only those test step 2. Subnet 57, which the rule was worked out from, came to within 0.001%.
Computed once and reported either way.

**On the page.** A browser can read each number for all subnets at once. For the funds' alpha it uses the chain's `SubnetBasketLiveAlpha`, which on
25 December was within 0.1% of the funds' real holding on every live subnet.
