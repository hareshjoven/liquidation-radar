# Notes on the forward logs

The plan in `PREREGISTRATION.md` doesn't change. This file only lists what happened to the hourly records. Missed hours stay missing, as the plan says.

| Log | Missing record | Why |
| --- | --- | --- |
| `data/forward` | 25 December 2026, 07:00 UTC | The free Ethereum servers refused us (HTTP 429). We were running a search of our own at the same time |
| `data/forward` | 25 December 2026, 09:00 UTC | Refused again (HTTP 429). We found nothing of ours running on Ethereum at that time |

The record for 04:00 UTC on 25 December in `data/forward` was taken one second early, at 03:59:59. It isn't missing: scoring goes by record, not by clock hour.

**25 December 2026, 09:30 UTC: two more servers.** Both logs read the state of the chain from two free servers, so one bad minute could cost a record. We added two others to the
settings file. The frozen code and its recorded digest are untouched, and a server only answers questions about a block that is already fixed.

We checked first that the answers are the same. A census of block 26,706,050 taken through all four servers matched the record saved an hour earlier in every value, for
all seven books. Ten past hours of prices, read from each new server alone, also matched.
