# Liquidation Radar

**Which Bittensor subnet will be removed next, how safe is yours, and what would its holders be paid?**

**[Open the live page](https://hareshjoven.github.io/liquidation-radar/subnets.html)**, no account or wallet needed.

![The Bittensor page: every subnet as a dot by its slow price, with the first in line named](docs/pictures/subnets.webp)

Bittensor has 160 places for subnets, and 144 were taken on 26 December 2026. Once they are full, each new subnet pushes out the one with the lowest
slow-moving price that is no longer protected as a newcomer. Its token stops trading and its holders are paid from its pool. For 97 of the 139 subnets
trading that day, the payout would have been less than the market price.

This page shows it coming. Your browser reads the chain directly. There is no account and no wallet to connect.

An entry for the 2026 Bittensor Global Hackathon, Track 3. [Pitch deck](docs/deck/deck.pdf) · [Who it is for and how it grows](docs/GO_TO_MARKET.md) ·
[How it works](docs/HOW_IT_WORKS.md)

## What you can do with it

- **You run a subnet.** See how much selling, held for how many days, would put you first in line. Put a live card on your own site with one line of code, or follow your
  subnet's news feed.
- **You hold subnet tokens.** Paste a wallet address to see which holdings are near the exit, what selling would bring now and what a removal would pay.
- **You trade.** See the open loans on each subnet, how far shorts could push it, and whether a rush for the exit would stop by itself.
- **You work on Bittensor.** Compare the two payout rules the chain has used with a third one we propose.

Every subnet has its own link, such as [subnets.html#64](https://hareshjoven.github.io/liquidation-radar/subnets.html#64).

## What is new here

Other tools list the subnets most at risk today. We found none that does these things:

- **Shows the order on a later date.** A slider runs the chain's own formula up to 60 days ahead, with market prices held still. It is a what-if, not a forecast.
- **Gives the margin in TAO.** Drag a control to buy or sell a subnet's token and watch its place in line move.
- **Asks what a rush would do.** In nearly every subnet registered since June 2026, selling first pays more than waiting for the payout, however many have already sold. Older subnets have
  a brake. [Proof](docs/EXIT_RUSH.md).
- **Shows that no simple payout rule fixes this.** We [proved](docs/PAYOUT_RULES.md) that a rule which looks only at the pool either rewards people who buy just before a
  removal or makes holders race to sell. Ours does better than both, and is written up as a [draft proposal](proposal/BIT-draft.md).
- **Puts a limit on what shorts can do.** At the chain's cap of 20%, shorts alone can't push a price down by more than 16.7%. [Proof](docs/SHORT_LIMIT.md).

## The six subnets it uses

| Subnet | What it does here |
| --- | --- |
| 19 blockmachine | Serves the chain data behind every number. The official endpoints are the fallback |
| 30 Endure Network | Its miners' forecasts of price and worst fall for 15 large subnets |
| 88 Investing | How many of its miners' model portfolios hold each subnet, about ten days late |
| 123 MANTIS | Sealed price forecasts, which your browser opens when their key is published |
| 51 lium.io and 64 Chutes | What their customers use, next to the value of the new tokens each is given |

## Does it work?

We wrote the tests down before seeing the results, and we publish the failures too.

| Bittensor | Result |
| --- | --- |
| The removal rule names the right subnet one block before | **Held.** 68 of 68 past removals |
| The payout rule on the page is right one block before | **Held.** 58 of 61. It needed 58 to pass. [Result](docs/PAYOUT_CHECK_RESULT.md) |
| Our first payout rule | **Failed.** Right in 1 of 68. We had misread which tokens count. [Result](docs/PAYOUT_CHECK_RESULT.md) |
| An older subnet's last price is within 10% of its payout, as our rush says | **Held.** 28 of 30 removals we had not looked at. It needed 20. [Result](docs/RUSH_TEST_RESULT.md) |
| The registration price formula is exact | **Held.** 36 of the 36 that can be checked. 4 can't |
| Running slow prices forward beats today's order, 7 to 30 days ahead | **No.** 23 of 68 against 22, a week before. The page leads with today's order. [Result](docs/SUBNET_BACKTEST_RESULT.md) |
| Subnet 123's forecasts improve on ours | **Running.** Scored once, after 17 January 2027. [Rules](docs/MINERS_TEST.md) |

| Ethereum | Result |
| --- | --- |
| A "reproduction number" for liquidations beats simple counting | **Failed and dropped.** Median error 7.13 against 1.58. [Details](docs/H3_RESULT.md) |
| A race between the price and the borrower beats four rivals | **No.** Its leads were too small to be sure of, and a simple correction of our own odds scored better. [Result](docs/RACE_RESULT.md) |
| A small "gentlest crash" means more liquidations the next day | **Yes, but simpler numbers say as much.** Tested once on 275 past days. The 55 with the smallest crash came before 85% of the debt liquidated. [Result](docs/DISTANCE_RESULT.md) |
| Hourly odds beat two simple baselines | **Running.** Scored once, after 17 January 2027. [Rules](docs/PREREGISTRATION.md) |

## The second page: Ethereum

![The Ethereum page: every large borrower as a dot around the centre, with the gentlest crash that breaks $100M](docs/pictures/market.webp)

What is the gentlest one-day crash that breaks $100 million of loans on Aave and Compound? The page rebuilds every borrower from chain data and works it out. You can try to
beat the answer by hand. You won't: for six amounts from $10M to $500M, it proves that not even a crash 0.01% smaller would do. [How the proof works](docs/WHO_MUST_FAIL.md).

## Run it

You need Python 3.12 or newer. The Bittensor page needs no keys:

```
pip install -r requirements.txt
python -m radar.subnets_page
```

Then open `dashboard/subnets.html`. It starts from a saved reading, then reads the chain live.

The tests:

```
python -m unittest discover -s tests
```

The page tests need Node, and skip themselves if no page has been built. The Ethereum page, the hourly logs, the deck and the demo video are covered in
[How it works](docs/HOW_IT_WORKS.md#run-the-rest).

## Who it is for

Subnet teams first, then funds that hold many subnet tokens. The page, the cards and the feeds stay free. We plan to test paid alerts for teams and funds. It has no users yet.
[The full plan](docs/GO_TO_MARKET.md) has customers, rivals, prices, a roadmap and what could go wrong.

## Limits

- The slider holds market prices still. Real prices move, and owners react.
- A removal happens only when all places are taken and somebody registers. On 26 December 2026, 16 places were free.
- Selling figures leave out fees and new buyers.
- Nobody outside the project has reviewed the code or the maths.
- Nothing here is advice to buy, sell or borrow.

## Credits

[MANTIS](https://github.com/Barbariandev/MANTIS) for the envelope format and its public forecasts, [drand](https://drand.love) for the timed keys,
[ideal-lab5/timelock](https://github.com/ideal-lab5/timelock) for the sealing format, blockmachine for the chain endpoint,
[Endure Network](https://github.com/endure-network/endure-subnet) and [Investing](https://github.com/mobiusfund/investing) for their public feeds, and
Binance's public price data for checking results.

All the code here was written for this project from 24 December 2026 on, with AI coding tools. The libraries it uses are in `requirements.txt`.

MIT licence. Market data is read by you from public chains and is not included.
