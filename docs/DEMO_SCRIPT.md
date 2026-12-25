# Demo video script

Length: about three minutes. Screen recording of `dashboard/subnets.html`, 1280 by 720, with a voice over it. Numbers in brackets change with the
chain, so read them off the page on the day.

`node tools/demo.mjs` records a silent version with captions, just under three minutes, to `data/preview/demo.mp4`. It drives the
real page and takes every number in the captions from it, so run it again on the day.

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 | Top of the page, live line showing the block number | "Bittensor has 160 places for subnets, and [143] are taken. Once they fill up, every new subnet pushes an old one out. This page shows who." |
| 0:12 | Point at the big name and the yellow dot | "Today it's [Nepher Robotics]. These numbers aren't from a server. My browser just read them from the chain, through subnet 19." |
| 0:25 | Press Play and let the slider run to 60 days | "Now I run the chain's own formula forward, as if prices stayed put. Watch the name change as newcomers lose their protection. It's a what-if: tested on the past, it did no better than today's order." |
| 0:45 | Scroll to the margin tool, showing [Ralph] | "How safe is one subnet? This is how much selling would put it first in line. For [Ralph], about [5] TAO for the next few days, then [275] once another subnet becomes the one to beat." |
| 1:03 | Scroll to the wallet box, press "Show an invented example" | "And what about the ones you hold? Paste a wallet address, nothing to connect, and it shows which are near the exit and what you'd be paid. This one is invented." |
| 1:18 | Pick iota, scroll to the two other subnets | "Two more subnets have an opinion. [24 of 44] model portfolios on subnet 88 hold it. Miners on subnet 30 expect a worst fall of about [19] percent this month." |
| 1:35 | Scroll to "Who pays for the work" | "Do customers pay for the work? On subnet 51 they were billed [86]% of what its new tokens are worth." |
| 1:49 | "A rush for the exit": the cliff chart, then drag the slider | "Say a removal were certain. Should holders sell first or wait for the payout? In [35] subnets, selling first always wins, however many have already left. Older ones have a brake. We found nobody who had worked this out." |
| 2:05 | The check against the past | "Does the rule work? We went back over every removal since October 2025. It named the right subnet 68 times out of 68." |
| 2:17 | Sealed forecasts. Press "Try it early" on a locked one, then "Open it" on a ready one | "These are sealed price forecasts from subnet 123. This one can't be opened yet, by me or by you. This one can, and my browser does the maths itself." |
| 2:35 | Switch to `dashboard/index.html`, press Our best | "The same question on Ethereum: what is the gentlest crash that breaks a hundred million dollars of loans? You can try to beat it, but the page proves nothing smaller works." |
| 2:49 | Back to the top of the Bittensor page | "We don't know yet whether those forecasts are any good. We score them once in January, by rules we wrote first, and publish the result either way." |

## Before recording

- Open the page a minute early and check the top line says "Live".
- Use a fresh browser window with no bookmarks bar and no other tabs showing.
- If the endpoint is down, the page says it is showing a saved reading. Say so in the voice over instead of "just read".
- "Try it early" should answer that the key doesn't exist yet. Rebuild the page on the day so some forecasts are still locked.
