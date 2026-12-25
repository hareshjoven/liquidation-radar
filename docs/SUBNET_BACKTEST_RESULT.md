# Result: the subnet projection did not help

Run once on 25 December 2026, by the rules in [SUBNET_BACKTEST.md](SUBNET_BACKTEST.md), written before the numbers were seen.

**Answer: it failed at all three distances.** Moving each slow price forward, with market prices held still, names the subnet that is really removed about as often as simply
reading today's order.

68 past removals, none left out. "Place" is where the removed subnet stood in the line; 1 is next to go.

| Asked this long before | Named first: today's order | Named first: projection | In the first five: today | In the first five: projection | Average place: today | Average place: projection | Projection minus today, 95% interval |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 7 days | 22 | 23 | 53 | 52 | 5.4 | 5.8 | -0.01 to +0.75 |
| 14 days | 8 | 9 | 40 | 36 | 10.1 | 10.0 | -0.81 to +0.47 |
| 30 days | 6 | 6 | 17 | 17 | 19.9 | 19.8 | -0.85 to +0.57 |

To pass, the projection had to name the subnet first at least as often **and** have a lower average place, with the whole interval below zero. No interval was.

**What it means**

- The rule itself is right: asked one block before, it named all 68. What can't be known days ahead is where market prices go.
- Today's order is still useful close in. A week before, 53 of the 68 were already among the five lowest. A month before, only 17 were.
- The page therefore leads with today's order. The slider stays as a "what if prices hold" tool, and says that it is not a forecast.

**Limits.** The removals happened close together in the same market, so they are not independent and the intervals are too narrow. This looks back; it is not a forecast record.
