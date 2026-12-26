# Demo video script

Length: under three minutes, which is the limit. Screen recording of `dashboard/subnets.html`, 1280 by 720, with a voice over it. Numbers in brackets change with the
chain, so read them off the page on the day.

`node tools/demo.mjs` records a silent version with captions to `data/preview/demo.mp4`, prints when each caption starts, and fails if the file runs to 178 seconds or more. It drives the
real page and takes every number in the captions from it, so run it again on the day.

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 | Top of the page, live line showing the block number | "Bittensor has 160 places for subnets, and [144] are taken. Once they run out, every new subnet pushes an old one out. This page shows who." |
| 0:08 | Point at the big name and the yellow dot | "Today it's [Nepher Robotics]. My browser just read that from the chain itself, through subnet 19." |
| 0:17 | Press Play and let the slider run to 60 days | "Now I run the chain's own formula forward, as if prices stayed put. It's a what-if: on the past, it did no better than today's order." |
| 0:28 | Scroll to the margin tool, showing [Ralph] | "How safe is one subnet? Selling worth [260] TAO, held down for seven days, would put [Ralph] first in line." |
| 0:39 | Scroll to the wallet box, press "Show an invented example" | "Paste a wallet address, nothing to connect, and it shows what you hold near the exit. This one is invented." |
| 0:47 | Pick iota, scroll to the two other subnets | "[22 of 40] model portfolios on subnet 88 hold it. Miners on subnet 30 expect a worst fall of about [19] percent this month." |
| 1:00 | "Shorts alone can cost a subnet...": drag the limit from 1% to today's | "Since 15 December anyone can short a subnet. We proved how far shorts alone can push at today's cap: at most [17] percent off the price, and [15] places in line." |
| 1:12 | "A rush for the exit": the cliff chart, then drag the slider | "Say a removal were certain. Should holders sell first or wait for the payout? In [34] subnets, a rush would have no brake. Older ones have one." |
| 1:37 | "Past crowds stopped where the rush says" | "Past prices agree. In 28 of 30 removals we tested, the last price was within a tenth of the payout." |
| 1:47 | "Could a better payout rule stop the rush?": press Older rule, Newer rule, Our rule | "Could a better rule stop that? The older one pays people for buying just before a removal, in [44] subnets. The newer one makes holders race to sell in every subnet. We proved that no rule which looks only at the pool can avoid both. Ours undoes the last two weeks of buying first. In [44] subnets, that leaves neither problem." |
| 2:16 | The check against the past | "Is the removal rule right? It named the correct subnet in 68 of 68 removals since October 2025." |
| 2:25 | Sealed forecasts. Press "Try it early" on a locked one, then "Open it" on a ready one | "These are sealed price forecasts from subnet 123. This one can't be opened yet. This one can, and my browser does the maths itself." |
| 2:41 | Switch to `dashboard/index.html`, press Our best | "The same question on Ethereum: what is the gentlest crash that breaks a hundred million dollars of loans? Can you beat our answer?" |
| 2:48 | Back to the top of the Bittensor page | "Liquidation Radar for Bittensor. One free page, no server." |

## Before recording

- Open the page a minute early and check the top line says "Live".
- Use a fresh browser window with no bookmarks bar and no other tabs showing.
- If the endpoint is down, the page says it is showing a saved reading. Say so in the voice over instead of "just read".
- "Try it early" should answer that the key doesn't exist yet. Rebuild the page on the day so some forecasts are still locked.
