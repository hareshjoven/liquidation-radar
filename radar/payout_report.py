"""Write docs/PAYOUT_CHECK_RESULT.md from the finished payout check. Usage: python -m radar.payout_report"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from radar.payout_check import SEEN, off, second, third, verdict

ROOT = Path("data/subnets")
OUT = Path("docs/PAYOUT_CHECK_RESULT.md")


def result(passes: bool) -> str:
    return "**Passed.**" if passes else "**Failed.**"


def percent(x: float) -> str:
    return "could not be computed" if not np.isfinite(x) else "less than 0.0001%" if x < 1e-6 else f"{x:.4%}"


def table(name: str, part: dict) -> list[str]:
    rows = [f"| {name} | Removals | Middle | Middle half | Waiting paid more |", "| --- | --- | --- | --- | --- |"]
    for d, said in (("0", "one block before"), ("1", "1 day before"), ("7", "7 days before"), ("30", "30 days before")):
        x = part[f"days_{d}"]
        rows.append(f"| {said} | {x['count']} | {x['median']:.0%} | {x['middle'][0]:.0%} to {x['middle'][1]:.0%} | {x['waiting_paid']} times |")
    return rows


def report(saved: dict) -> str:
    a, b, rows = saved["summary"]["first"], saved["summary"]["second"], saved["rows"]
    ahead, total = b["ahead"], saved["summary"]["asked"]
    fresh = [r for r in rows if (r["netuid"], r["paid_until"]) not in SEEN and r["netuid"] != 86]
    wrong = [r for r in fresh if third(r) > 1e-3]
    idle = sum(r not in fresh and not r["real"]["alpha"] for r in rows)
    more = lambda r: (r["pool"]["alpha"] - r["early"]["alpha"]) / 1e9 - r["real"]["basket"]
    out = ["# Checking the payout against past removals: result", "",
           "This file is written by `python -m radar.payout_report` from the saved check. The rules are in `PAYOUT_CHECK.md`, `PAYOUT_CHECK_2.md` and `PAYOUT_CHECK_3.md`,",
           "each written before the comparisons it is scored on. Everything was computed once.", "",
           f"{len(rows)} of {total} removals could be read.", "", "| Rule | Read | Right | Needed | Result |", "| --- | --- | --- | --- | --- |",
           f"| First: TAO over the alpha the chain calls \"out\" | one block before the payments | {a['right']} of {a['removals']} | 95% | {result(a['right'] >= 0.95 * a['removals'])} |",
           f"| Second: TAO over the alpha that is staked | one block before the payments | {b['right']} of {b['removals']} | 95% | {result(b['passes'])} |",
           f"| Third, on the page: the same, after the shared funds are sold | one block before the removal | {ahead['right']} of {b['removals']} | 95% | {result(ahead['passes'])} |", "",
           f"The second and third rules are scored without the five subnets that had been looked at before they were written. Those had {b['already_seen'][1]} removals, and the second rule was right in {b['already_seen'][0]} of them."
           + (f" In {idle} of them nobody held the subnet's tokens, so nobody was paid and no rule applies." if idle else ""), "",
           f"Third rule: the middle error is {percent(ahead['median'])} and the worst is {percent(ahead['worst'])}. In {ahead['with_basket'][1]} of these removals the shared funds held alpha, and the rule was right in {ahead['with_basket'][0]} of them.", ""]
    if wrong:
        out += ["Where the third rule was wrong:", "", "| Subnet | Removed at block | Off by | Alpha in shared funds | Other alpha that reached the pool |", "| --- | --- | --- | --- | --- |"]
        out += [f"| {r['netuid']} | {r['removed']:,} | {percent(third(r))} | {r['real']['basket']:,.0f} | {max(0, more(r)):,.0f} |" for r in wrong] + [""]
        if any(more(r) > 1 for r in wrong):
            out += ["The last column is alpha that went into the subnet's pool between our reading and the first payment, beyond what the shared funds held. Somebody else sold in that short time, "
                    "which a rule that reads one block ahead can't know. Where it is zero, we don't know the cause.", ""]
    out += ["## Did waiting for the payout pay?", "", "What one alpha was really paid, as a share of its market price earlier. Above 100% means that waiting paid more than selling a very small amount at that time, before fees.", "",
            *table("Price", b), "", "This describes the past. Many of these removals ran under older rules, and it is not a forecast.", ""]
    if b["running_total"]["count"]:
        out += ["## The chain's own running total", "", f"`TotalAlphaStaked` existed for {b['running_total']['count']} of these removals. Its largest difference from the sum over paid accounts was {percent(b['running_total']['worst'])}. "
                f"It still holds the shared funds' alpha, which is sold before anybody is paid. With that added to the sum, the largest difference is {percent(max(off(r['real']['kept'], r['real']['staked'] + r['real']['basket']) for r in rows if r['real']['kept']))}.", ""]
    return "\n".join(out + ["## What this does not show", "",
        "- The second rule takes the staked alpha as the sum over the accounts that were paid. So it tests how the TAO was shared out more than it tests the count of alpha.",
        "- Where the chain did not keep `TotalAlphaStaked` yet, the third rule uses that same sum.",
        "- The first check calls any payment above the rule \"deposit back\", so it can hide a miss when the owner is among the three largest payments.",
        "- Loans taken out against a subnet, and trading fees, are left out.",
        "- `PAYOUT_CHECK_2.md` says \"registered after the start block\" for two different things. The pool's own alpha counts for subnets registered after `TaoInRefundDeploymentBlock`. The owner's deposit goes by `NetworkRegistrationStartBlock`.",
        "- The code was reviewed by a second AI model (Gemini Carbon) and not by a person.", ""])


if __name__ == "__main__":
    OUT.write_text(report(json.loads((ROOT / "payouts.json").read_text())), encoding="utf8", newline="\n")
    print(OUT)
