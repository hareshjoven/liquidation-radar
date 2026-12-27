# Who it is for, and how it grows

Nobody uses the radar yet and nothing is for sale. This is the plan, with the parts we don't know marked as such.

## The problem, in money

On 26 December 2026, 144 of Bittensor's 160 places were taken. Once the last 16 go, every new subnet removes an old one.

- People held tokens worth about $7.3 million, at market prices, in the 20 subnets nearest the exit.
- For 9 subnets, a week of selling worth less than $100,000 would be enough to put them first in line, if nobody bought.
- For 97 of the 139 trading subnets, the payout at a removal would be below the market price.

`python -m radar.facts` prints these from the saved reading.

## Who needs it

| Customer | Their question | What they use | Who pays |
| --- | --- | --- | --- |
| Subnet teams, first | How close are we, and what would it cost somebody to push us there? | The margin tool, the live card, their own feed | The team |
| Funds and validators that hold many subnet tokens | Which of our holdings are near the exit, and what would we be paid? | Wallet lookup, payout figures | The fund |
| Token holders | Is my subnet safe? | Wallet lookup | Nobody. It stays free |

Subnet teams come first because they are few, easy to find and have the most to lose. There can be at most 160 of them.

## What else exists

Read on 25 and 27 December 2026, from each tool's own page unless noted.

| Tool | What it says about removals | Price |
| --- | --- | --- |
| [TAO.app](https://taodaily.io/tao-app-rolls-out-tool-to-monitor-subnet-dereg-risk/) (as described by The TAO Daily) | The five subnets most at risk, by slow price | Unknown |
| [SubnetAIQ](https://subnetaiq.io/dereg-risk) | Slow price, protection countdown and a payout figure. The page asks for a paid membership | $19.99, $99 or $299 a month |
| [SubnetPulse](https://github.com/bangfadli121-arch/subnetpulse) | A risk score from the removal order and other signals, with alerts | Free, open source |
| [SubnetScope](https://github.com/agungvg/subnetscope) | A risk zone by market price, which it labels as a stand-in for the slow price | Free, open source |

We found none that says how much selling would put a subnet first in line, shows the order on a later date, or publishes how its rule did on past
removals. We may have missed one.

Risk lists are already free, so we won't try to sell one. What a team can't get elsewhere is its own margin, watched for it.

## Reaching the first users

1. **Write to the 20 teams nearest the exit.** All 20 publish a website, code page or contact on the chain itself (read 27 December 2026, block 9,812,753). Each gets a
   link that opens on its own subnet, such as `subnets.html#64`, with its margin already worked out.
2. **Ask the six subnets the page already uses** (19, 30, 51, 64, 88 and 123) to put the card on their site. The page shows their work to its visitors, so
   they have a reason to.
3. **Let the card spread it.** A card is one line of code and links back to the page. Teams' own visitors become ours.
4. **Post the payout proposal** to Bittensor's own [proposals](https://github.com/opentensor/bits). It puts the work in front of the people who run the network.
5. **Offer the story to Bittensor's news sites** when the last place is taken. The TAO Daily covered TAO.app's removal list in 2025.

## What stays free, and what would cost money

| Plan | What you get | Price we would test |
| --- | --- | --- |
| Free | Both pages, the cards, the feeds, the code and the data behind them | $0, for good |
| Team watch | A message by Telegram, Discord or email when your margin falls below a level you choose, a large short opens, or your protection is about to end | $49 a month for one subnet |
| Fund watch | The same for every subnet you hold, with payout values, history and an API | $199 a month |

These prices are guesses to test. For comparison, [Taostats](https://taostats.io/blog/meet-taostats-actions-every-btcli-transaction-in-one-place) plans start at $9 a month
and SubnetAIQ's go up to $299.

As an example and not a forecast: ten teams and three funds would bring in $1,087 a month. This is a small market, so the plan is a useful tool that pays for
itself, not a large company.

The free part costs us nothing to run: the pages are files, visitors' browsers read the chain, and a free GitHub job writes the feeds each hour. Paid alerts
need a small service that is always on. We have not priced it.

## Roadmap

| When | What | How we'll know |
| --- | --- | --- |
| January 2027 | Publish the page and feeds. Write to the 20 teams. Score the running forecasts and publish the result either way | 5 teams reply |
| February and March | Test alerts for free with teams that ask. Look for an outside review of the maths | 10 cards live, 5 teams on alerts |
| April to June | Charge for alerts if at least 3 of the teams on the test say they would pay. Add more subnets as data sources | 3 paying teams |
| If they won't pay | Alerts stay a free, open source script that a team runs itself | |

## What could go wrong

- **Bittensor changes the rules.** It raised the number of places from 128 to 160 in late 2026. The page reads the limits from the chain, but a new formula would need new code.
- **Someone copies it.** The code is open, so they can. The published tests, and teams that already have the card, are what we'd have over a copy.
- **The figures can help an attacker too.** They show what a push would cost. Everything comes from public data, and we think teams are safer knowing.
- **Nobody pays.** The free tool still works, because it costs nothing to keep up.
