# Checking the payout, second rule

Written on 25 December 2026, during the first check (`PAYOUT_CHECK.md`) and because of what its first results showed.

**What went wrong.** The page divides a subnet's TAO by the alpha the chain calls "out" (`SubnetAlphaOut`). The first check read four removals before this
was written: subnets 100, 7, 57 and 84. Subnet 100 matched. The holders of the other three were paid 1.02, 2.05 and 1.31 times what the page's rule says.
The chain's source gives the reason: it adds up the alpha that people have staked at that moment. Alpha that was burned stays in "out" but is paid nothing.
On 25 December the staked alpha of the 143 live subnets was typically 68% of "out", so the page showed payouts that were too low.

**The second rule.** One alpha is paid the subnet's TAO, divided by the alpha staked by its holders, plus the protocol's alpha, plus the pool's own alpha
for subnets registered after the start block. The page takes the staked alpha from the chain's own running total, `TotalAlphaStaked`.

**The test.** All removals of the first check, except subnets 100, 7, 57 and 84 at the blocks already read, and subnet 86, whose payments had been looked at.
Those five are reported apart and don't count.

- The staked alpha of a removed subnet is the sum of what every paid account held one block before the removal, read from the chain.
- *Total.* What the rule says everyone except the owner gets together, against what they were paid. The owner is left out because owners of older subnets also
  get their deposit back in the same payment.
- *Holders.* The three largest payments to accounts other than the owner.
- A removal is right when the total and all three are within 0.1%. The rule is right if that holds for at least 95% of the removals that can be read.
  If the chain used another rule at the time, that is a miss.
- Where the chain already kept `TotalAlphaStaked`, we also say how far it was from our sum.

The first check still runs as written and is reported with its result, whatever it is. Its owner step had a flaw: it calls any payment above the rule
"deposit back", so it can hide a miss when the owner is among the three largest. The second test avoids that. Question 2 of the first check (did waiting pay?)
is answered with the rate each subnet really paid, as well as with the first rule. All computed once and reported either way.
