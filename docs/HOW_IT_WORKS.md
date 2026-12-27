# How it works

There are two pages. Each is one HTML file with no server behind it.

| Page | Where the numbers come from |
| --- | --- |
| `dashboard/subnets.html` | Your browser reads Bittensor's storage. Python and JavaScript do the same sums, and tests compare them |
| `dashboard/index.html` | A recorded census of every borrower on Aave v3 core and six Compound v3 markets |

```mermaid
flowchart LR
  chain[Bittensor chain] -->|subnet 19 or official endpoint| browser[subnets.html in your browser]
  chain --> python[python -m radar.subnets_page] -->|saved reading and past checks| browser
  s30[Subnet 30] --> browser
  s123[Subnet 123, sealed] --> python
  other[Subnets 51, 64 and 88] --> python
  drand[drand keys] --> browser
  chain --> job[GitHub job, hourly] --> feeds[News feeds]
  eth[Ethereum chain] --> census[python -m radar.hourly] --> market[index.html]
```

## The Bittensor page

**Reading the chain.** All 160 places are read in one request of about 1,700 storage keys. The page starts from a saved reading, so it still works if the endpoint is down.

**The removal rule.** We walked back through every subnet number that changed hands since block 6,573,966. Of 83 registrations, 68 pushed a subnet out. Asked one
block before each, the rule named the right subnet all 68 times.

**The registration price.** We checked the last 40 registrations. For 36 the chain stored when they paid, and our formula gave the exact price for all 36, across three
settings of the price schedule. The other 4 can't be checked. Our first try matched only 15 of 40, because it looked at the block where a subnet gets its number and most
pay about 20 blocks before that. The formula didn't change; the block did.

**The first removal.** The page works out the cheapest way to fill the free places and trigger the first removal, solved backwards over price and time.

**Loans.** Since December 2026 Bittensor has shorts and longs of its own. The page settles them before it works out a payout, as the chain does. Leaving them out gives a
payout more than 1% off in 32 of the 139 trading subnets on 26 December 2026.

**The limit on shorts.** The chain caps what all shorts on a subnet may take from its pool: 1% on 15 December 2026, 20% six days later. At a cap `s`, shorts alone can never
bring a price below `1/(1+s)` of where it was. [Proof](SHORT_LIMIT.md). On 26 December that could cost a subnet at most 15 places in line.

**The payout rules.** [Our rule](PAYOUT_RULES.md) undoes the last two weeks' buying first, then shares the rest. The page lets you switch between all three.

![Each trading subnet as a dot under the three payout rules. Under the older rule every dot rewards late buying or a race to sell, under the newer rule all of them race, and under ours some do neither](pictures/rules.webp)

**Wallet lookup.** An address is public, so there is nothing to connect or sign. Your browser sends it to the chain's public endpoint and nowhere else. We checked the chain's
stake list against its raw storage on one account with four stakes, and it matched to within one part in a billion (25 December 2026).

**Cards and feeds.** A card is a small live picture of a subnet's place in line, read from the chain by the visitor's browser. The feeds report a new first in line, a place taken, a
removal, or a newcomer losing its protection. A scheduled GitHub job compares the chain with the last published reading, so neither needs a server.

## The six subnets

- **19 blockmachine.** On 24 December 2026 it returned the same 1,771 stored values as the official endpoint for the same block, in 1.8 seconds against 2.8.
- **30 Endure Network.** The page puts each forecast next to the average price that would put the subnet first in line. The feed is signed by one validator. We don't check the signature.
- **88 Investing.** Only managers who still have a place are counted, each by their newest readable portfolio. A browser can't read this feed, so it is as old as the saved reading.
- **123 MANTIS.** Each forecast is sealed with a drand timelock until a set time. The pairing maths is written out in `radar/opener.js`, with no library. We save every
  fresh forecast once an hour, before the outcome, and will test once whether they help. [Rules, written first](MINERS_TEST.md). Until then the page calls them unscored.
- **51 lium.io and 64 Chutes.** Lium's figure is what renters were billed. Chutes' is usage at list prices, with free use counted as if it were paid. Both are
  the subnets' own numbers and we can't check them.

## The Ethereum page

- **Every borrower, every hour.** The debt found is checked against each market's own total, and every hourly record stores the gap.
- **The gentlest crash.** The least unusual one-day move across all collateral that pushes a chosen amount of debt past its limit. [The proof](WHO_MUST_FAIL.md) works out which
  borrowers would have to fail and shows that no smaller move can break them all.
- **Real crash days, replayed.** Three days from the past year, with every position frozen the evening before and every real liquidation marked.
- **Odds written down first.** Each hour's odds are stored before the outcome is known, in a chain of hashes that shows any later edit. The log and the code that writes it are
  in [`evidence/`](../evidence). The chain proves the order; only publishing it proves the date.
- Odds cover price moves only, not smart contract bugs or oracle failures.

## Run the rest

For the Ethereum page, copy `.env.example` to `.env` and add your endpoints. Then:

```
python -m radar.hourly
python -m radar.nearest
python -m radar.dashboard
```

| Command | What it does |
| --- | --- |
| `python -m radar.hourly --loop` | Keeps logging Ethereum odds every hour |
| `python -m radar.miners --loop` | Keeps saving subnet 123's sealed forecasts. No keys needed |
| `python -m radar.facts` | Prints the main numbers from the saved reading |
| `python -m radar.deck` | Rewrites the pitch deck from the same data |
| `node tools/pictures.mjs` | Retakes the pictures. Add `deck` for the deck's pictures and its PDF |
| `node tools/demo.mjs` | Records the captioned demo video. Needs Edge or Chrome, and ffmpeg. [Script](DEMO_SCRIPT.md) |
| `node tools/demo.mjs pitch` | Records the pitch video, with its numbers taken from `radar.facts` |

## The code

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
