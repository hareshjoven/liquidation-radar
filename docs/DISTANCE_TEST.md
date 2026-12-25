# Does the shortest path mean anything? Rules written before the test

Written 25 December 2026 (SGT), before any past distance was computed.

## Question

The dashboard names the smallest crash that would put a chosen amount of debt at risk, in typical days. That is a fact about today's loans. It is only a
useful warning if a short distance is followed by more liquidations. This asks whether it is, and whether it says more than simpler numbers.

## Seen before writing

Daily liquidated totals for the past year, hourly totals of 5-6 February and 4 December 2026, the crash playback, today's distances, and the
fitting results of the race model on the books before September. The race model's test on the later books had started, but no result had been read. No distance was
computed for any past book.

## Data

- The 275 Aave v3 books of `docs/RACE_TEST.md`, one about every 29 hours from January to December 2026. Positions with debt of at least
  $1,000 that are not already past their limit.
- Outcome: dollars of debt repaid by liquidators on Aave v3 core in the 7,200 blocks after the book, at the book's prices. Every borrower
  counts, including ones who borrowed after the book. The outcome windows do not overlap.
- Prices: on-chain pool prices up to the book's time only.

## Numbers compared, all known at the time of the book

Nothing is fitted, so all books are test books. The target is $50M for every method that needs one.

- `year`: the distance as the dashboard shows it, with typical days from up to 365 days of history.
- `week`: the same, with typical days from the last 7 days.
- Rival `calm`: the standard deviation of ETH's five-minute moves over the last 7 days. Higher should mean more.
- Rival `near`: debt of positions with a health factor below 1.05. Higher should mean more.
- Rival `before`: dollars liquidated in the 7,200 blocks before the book. Higher should mean more.
- Rival `together`: the fall that puts $50M at risk if every price falls by the same share. Smaller should mean more. This is what most dashboards simulate.

If a target cannot be reached, its distance counts as the largest.

## Score and verdict

Spearman rank correlation between each number, signed so that higher means more danger, and the outcome. Intervals: 10,000 bootstrap
draws of blocks of five neighbouring books (seed 0).

- **It means something:** the correlation of `year` or `week` is above zero with a 95% interval that excludes zero. Each gets its own verdict.
- **It says more:** its correlation is above that of all four rivals, and each 95% interval of the difference excludes zero.
- Also reported, without a verdict: the area under the ROC curve for days with at least $10M liquidated, the same scores with targets of $10M and $250M, and the
  result without the three books with the largest outcomes.

Run once, published either way in `docs/DISTANCE_RESULT.md`.
