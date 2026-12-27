# Liquidation Radar

**See what breaks before it breaks, on Ethereum's lending markets and on Bittensor.**

![The Bittensor page: every subnet as a dot by its slow price, with the first in line named](docs/pictures/subnets.webp)

There are two pages. Each is a single file with no server behind it.

| Page | The question it answers | Where the numbers come from |
| --- | --- | --- |
| `dashboard/subnets.html` | Which Bittensor subnet falls next, how soon, and how thin is its margin? | Your browser reads Bittensor's storage directly, live |
| `dashboard/index.html` | What is the gentlest crash that breaks Aave and Compound, and who goes first? | A recorded census of every borrower, hour by hour |

## Bittensor: which subnet falls next?

Bittensor has a fixed number of subnet places. Once they are full, each new subnet pushes out the one with the lowest slow-moving price that is no
longer protected as a newcomer. Holders of that subnet's token are paid out from its pool, often for less than the token was trading at.

Other tools list the subnets most at risk today. This page adds what we could not find elsewhere:

- **A time slider.** It runs the chain's own slow-price formula forward up to 60 days, subnet by subnet, and shows who would be first on
  each date if market prices held. It is a what-if, not a forecast: on past removals it did no better than today's order.
- **The margin in TAO.** For any subnet: how much selling, held down for how many days, would put it first in line.
- **Push it yourself.** Drag a slider to buy or sell any subnet's token and watch its place in line move, with the cost in TAO and dollars. It uses
  the pool's own pricing rule, and says how little buying would lift a subnet past the next one.
- **The payout against the price.** What each token would be paid if its subnet were removed now, next to what it trades for.
- **A rush for the exit.** If a removal were certain, would holders do better by leaving or by waiting? In nearly every subnet registered since June 2026,
  leaving first always pays more, down to the last token. Older ones have a brake. For some, the rush alone would put
  them first in line: the fear feeds itself. We found nobody who had worked this out; [the proof](docs/EXIT_RUSH.md) is one page.
  Past removals [ended where it says](docs/RUSH_TEST_RESULT.md): the last price met the payout in 28 of 30 cases we had not looked at before.
- **Why no simple payout rule can fix that.** The chain has used two rules. One rewards people who buy just before a removal, the other makes holders race
  to sell. We [proved](docs/PAYOUT_RULES.md) that no rule which looks only at the pool can avoid both, and give one that undoes
  the last two weeks' buying first and does better than both. It is written up as a [draft proposal](proposal/BIT-draft.md). Switch between the three on the page and watch every subnet cross the line.

  ![Each trading subnet as a dot under the three payout rules. Under the older rule every dot rewards late buying or a race to sell, under the newer rule all of them race, and under ours 45 did neither on 25 December 2026](docs/pictures/rules.webp)

- **Who has borrowed against each subnet.** Since December 2026 Bittensor has shorts and longs of its own. The page shows them as a share of each pool and settles them before
  it works out a payout, as the chain does. Leaving them out gives a payout that was more than 1% off in 32 of the 139 trading subnets on 26 December 2026.
- **How far shorts can push a subnet.** The chain caps what all shorts on a subnet may take from its pool: 1% on 15 December 2026, 20% six days later. We [proved](docs/SHORT_LIMIT.md) that
  at a cap `s` shorts alone can never bring a price below `1/(1+s)` of where it was, however many there are. Today that costs a subnet at most 15 places in line. Drag the cap on the page to see
  what the next step would do before anybody takes it.
- **The earliest possible date, and what it would cost.** The cheapest way to fill the free places and trigger the first removal, solved by working
  backwards over price and time.
- **A card for a subnet's own site.** Any subnet's place in line as a small live card. Copy one line of code from the page. The visitor's browser reads the chain, so it needs no key and
  no server of ours.
- **News as a feed.** One feed for the whole line and one for each subnet: a new first in line, a place taken, a removal, a newcomer losing its
  protection. Any feed reader can follow it. A scheduled GitHub job compares the chain with the last published reading, so this needs no server either.
- **A check against the past.** The removal rule was run one block before every subnet handover we could find.

**Look up a wallet.** Paste an address and the page shows which of its holdings are near the exit, what selling them would bring now, and what a
removal would pay instead. An address is public, so there is nothing to connect or sign. Your browser sends it to the chain's public endpoint and
nowhere else. We checked the chain's stake list against its raw storage on one account with four stakes, and it matched to within one part in a billion (25 December 2026).

Every subnet has its own link: add its number to the address, as in `subnets.html#64`.

All 160 places are read in one request of about 1,700 storage keys. The page starts from a saved reading, so it still works if the endpoint is down.

**The check against the past.** We walked back through every subnet number that changed hands since block 6,573,966. Of 83 registrations, 68 pushed a
subnet out. Asked one block before each removal, the rule named the right subnet all 68 times.

**The price rule.** We checked the last 40 registrations. For 36 the chain stored when they paid, and our formula gave the exact price for all 36, across
three settings of the price schedule. The other 4 can't be checked. Our first try matched only 15 of 40, because it looked at the block where a subnet
gets its number and most pay about 20 blocks before that. The formula didn't change; the block did.

### Bittensor subnets it uses

- **Subnet 19 (blockmachine)** serves the chain data. The page asks its public endpoint first and falls back to the official ones. On 24 December 2026
  it returned the same 1,771 stored values as the official endpoint for the same block, in 1.8 seconds against 2.8.
- **Subnet 123 (MANTIS)** pays miners to forecast prices. Each forecast is sealed with a drand timelock, so the public can only read it after a set time.
  The page carries a few sealed ones, and your browser opens them when their key is published. The pairing maths behind that is written out in
  `radar/opener.js`, with no library. We save every fresh forecast once an hour, before the outcome, and will test once whether they add anything to our
  own forecast. [Rules, written first](docs/MINERS_TEST.md). Until then the page calls them unscored.
- **Subnet 30 (Endure Network)** publishes its miners' forecasts of price and worst fall for 15 large subnets. For those, the page puts the forecast next
  to the average price that would put the subnet first in line. Your browser reads the feed directly. It comes signed by one validator; we don't
  check the signature.
- **Subnet 88 (Investing)** publishes its miners' model portfolios about ten days late. The page counts how many of them hold each subnet, and how many
  hold the ones nearest the exit. Only managers who still have a place are counted, each by their newest readable portfolio. The feed can't be read
  from a browser, so this part is as old as the page's saved reading.
- **Subnets 51 (lium.io) and 64 (Chutes)** sell computing power and publish what customers use. The page sets that beside the market value of the new
  tokens each subnet is given. Lium's figure is what renters were billed. Chutes' is usage at list prices, with free use counted as if it were paid.
  Both are the subnets' own numbers and we can't check them. We average whole days only and save them with the page, to keep it light on phones.

## Ethereum: break the market

![The Ethereum page: every large borrower as a dot around the centre, with the gentlest crash that breaks $100M](docs/pictures/market.webp)

- **Every borrower, every hour.** The radar rebuilds all positions on Aave v3 core and six Compound v3 markets from chain state. The debt it finds
  is checked against each market's own total, and every hourly record stores the gap.
- **The gentlest crash.** Pick an amount of debt and the page finds the least unusual one-day move across all collateral that pushes that much past
  its limit. You can then try to beat it by hand. You won't: for all six amounts, $10M to $500M, the radar also proves that not even a crash
  0.01% smaller would do. It works out which borrowers would have to fail and shows that no smaller move can break them all.
  [How the proof works](docs/WHO_MUST_FAIL.md).
- **Real crash days, replayed.** Three days from the past year, with every position frozen the evening before and every real liquidation marked.
- **Odds with a paper trail.** Each hour's odds are written down before the outcome is known, in a chain of hashes that shows any
  later edit. The log and the code that writes it are in [`evidence/`](evidence). The chain proves the order; only publishing it proves the date.

## What worked and what didn't

We wrote the tests down before seeing the results, and we publish them either way.

| Claim | Result |
| --- | --- |
| A "reproduction number" for liquidations beats simple counting | **Failed and dropped.** Median error 7.13 against 1.58. [Details](docs/H3_RESULT.md) |
| A race between the price and the borrower predicts liquidations better than four rivals | **No.** Its leads were too small to be sure of, and a simple correction of our own odds scored better. [Result](docs/RACE_RESULT.md) |
| When the gentlest crash is small, more is liquidated over the next day | **Yes, but simpler numbers say as much.** Tested once on 275 past days. The 55 with the smallest crash came before 85% of the debt liquidated. [Result](docs/DISTANCE_RESULT.md) |
| Hourly odds beat two simple baselines | **Running.** Scored once, after 17 January 2027. [Rules](docs/PREREGISTRATION.md) |
| Subnet 123's sealed forecasts improve on ours | **Running.** Scored once, after 17 January 2027. [Rules](docs/MINERS_TEST.md) |
| The removal rule names the right subnet one block before | **Held.** 68 of 68 past removals |
| What a removal pays: the first rule we wrote | **Failed.** Right within 0.1% in 1 of 68 past removals. We had misread which tokens count. [Result](docs/PAYOUT_CHECK_RESULT.md) |
| What a removal pays: the rule on the page, one block before | **Held.** 58 of 61, and it needed 58 to pass. Written before those 61 were compared. [Result](docs/PAYOUT_CHECK_RESULT.md) |
| When an older subnet is removed, its last price is within 10% of the payout, as our rush says | **Held.** 28 of 30 removals we had not looked at; 20 were needed. Of the subnets that stayed, 13% were that close. [Result](docs/RUSH_TEST_RESULT.md) |
| The registration price formula is exact | **Held.** 36 of 36 that can be checked; 4 can't |
| Carrying slow prices forward names it 7 to 30 days before, better than today's order | **No.** 23 of 68 against 22 a week before, and no clear lead at any distance. The page leads with today's order. [Result](docs/SUBNET_BACKTEST_RESULT.md) |

## Run it

You need Python 3.12 or newer. The Bittensor page needs no keys:

```
pip install -r requirements.txt
python -m radar.subnets_page
```

Then open `dashboard/subnets.html`.

For the Ethereum page, copy `.env.example` to `.env` and add your endpoints. Then:

```
python -m radar.hourly
python -m radar.nearest
python -m radar.dashboard
```

`python -m radar.hourly --loop` keeps logging every hour. So does `python -m radar.miners --loop` for the sealed forecasts, which needs no keys.

Tests (the page tests need Node, and skip themselves if no page has been built):

```
python -m unittest discover -s tests
```

`python -m radar.facts` prints today's main numbers from the saved reading. `python -m radar.deck` rewrites the pitch deck from the same data. [The deck](docs/deck/deck.pdf), [the demo script](docs/DEMO_SCRIPT.md). `node tools/pictures.mjs deck` then retakes its pictures from the same reading and prints the PDF. Without `deck` it retakes the pictures above. `node tools/demo.mjs` records a captioned demo video
from the page itself (needs Edge or Chrome, and ffmpeg).

## How it is put together

| File | Job |
| --- | --- |
| `radar/substrate.py` | Reads Bittensor storage and decodes it by the types the chain publishes |
| `radar/subnets.py` | The removal queue, slow price, selling needed, payout and registration cost |
| `radar/lending.py` | Bittensor's own shorts and longs, and what they settle for at a removal |
| `radar/payout_rules.py` | The two payout rules the chain has used, and ours |
| `proposal/` | Our rule as a draft proposal to Bittensor, with its arithmetic in Rust. Not submitted |
| `radar/evidence.py`, `evidence/` | The forecast logs, the exact code writing them, and a check that neither was changed |
| `radar/timelock.py`, `radar/opener.js` | Opens drand-sealed files, in Python and in the browser |
| `radar/miners.py`, `radar/miners_score.py` | The hourly log of subnet 123's forecasts and its one-time test |
| `radar/subnet_feeds.py` | Subnet 30's forecasts, subnet 88's portfolios, and customer use on subnets 51 and 64 |
| `radar/subnet_changes.py`, `.github/workflows/site.yml` | The news feeds, and the job that publishes the pages with them |
| `radar/subnet_history.py`, `radar/subnet_backtest.py` | Checks against past removals |
| `radar/aave_v3.py`, `radar/comet.py`, `radar/book.py` | The borrower census |
| `radar/pools.py`, `radar/forecast.py`, `radar/prob.py` | Prices from on-chain pools, 4,000 simulated paths, odds per position |
| `radar/nearest.py` | The gentlest crash |
| `radar/must.py` | The proof that nothing gentler exists |
| `radar/race.py`, `radar/race_fit.py` | The race between the price and the owner |
| `radar/hourly.py`, `radar/score.py` | The hourly log and its scoring |

## Limits

- The Bittensor slider holds market prices still. Real prices move, and owners react.
- Odds cover price moves only, not smart contract bugs or oracle failures.
- Nobody outside the project has reviewed the code or the maths.
- Nothing here is advice to buy, sell or borrow.

## Credits

[MANTIS](https://github.com/Barbariandev/MANTIS) for the envelope format and its public forecasts, [drand](https://drand.love) for the timed keys,
[ideal-lab5/timelock](https://github.com/ideal-lab5/timelock) for the sealing format, blockmachine for the chain endpoint,
[Endure Network](https://github.com/endure-network/endure-subnet) and [Investing](https://github.com/mobiusfund/investing) for their public feeds, and
Binance's public price data for checking results.

All the code here was written for this project from 24 December 2026 on. The libraries it uses are in `requirements.txt`.

MIT licence. Market data is read by you from public chains and is not included.
