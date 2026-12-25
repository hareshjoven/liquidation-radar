# The shortest path as a warning: result

Rules: [DISTANCE_TEST.md](DISTANCE_TEST.md), written and committed before any past distance was computed. The test ran once, on 25 December 2026.

**It means something. It does not say more than simpler numbers.** On days when the gentlest crash that breaks $50M was small, more was
liquidated over the next day. That holds whether typical days come from the past year or the past week. But neither version clearly beats all four
simpler numbers. Neither clearly beats even one of them. So the dashboard uses the distance to show where the weak point is, not as a better alarm.

## Main result: $50M target, 275 books

Every number is signed so that higher means more danger. Zero means no link with what was liquidated in the next 7,200 blocks. 15 books
were followed by $10M or more; the last column is for telling those from the rest, where 0.5 is a coin toss. That column has no interval, and 15 days is few.

| Number | Rank correlation (95% interval) | Area under the ROC curve |
| --- | ---: | ---: |
| Gentlest crash, sized by the past week (`week`) | +0.249 (+0.105 to +0.382) | 0.866 |
| Liquidated the day before (`before`) | +0.246 (+0.111 to +0.371) | 0.806 |
| Gentlest crash, sized by the past year (`year`) | +0.200 (+0.058 to +0.339) | 0.892 |
| How wild ether was that week (`calm`) | +0.188 (+0.057 to +0.304) | 0.728 |
| Equal fall in every price (`together`) | +0.179 (+0.036 to +0.320) | 0.914 |
| Debt close to its limit (`near`) | +0.104 (-0.040 to +0.243) | 0.436 |

## Lead over each simpler number

"Says more" needed all four intervals to be above zero.

| Lead over | `week` (95% interval) | `year` (95% interval) |
| --- | ---: | ---: |
| `before` | +0.003 (-0.110 to +0.115) | -0.047 (-0.163 to +0.071) |
| `calm` | +0.061 (-0.014 to +0.151) | +0.012 (-0.102 to +0.141) |
| `together` | +0.070 (-0.017 to +0.161) | +0.021 (-0.025 to +0.069) |
| `near` | +0.146 (-0.022 to +0.322) | +0.096 (-0.083 to +0.292) |

## Other versions, reported without a verdict

Rank correlation:

| Version | Books | `week` | `before` | `year` | `calm` | `together` | `near` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| $10M target | 275 | +0.253 | +0.246 | +0.181 | +0.188 | +0.169 | +0.104 |
| $250M target | 275 | +0.218 | +0.246 | +0.183 | +0.188 | +0.121 | +0.104 |
| $50M, without the three largest days | 272 | +0.226 | +0.223 | +0.176 | +0.165 | +0.153 | +0.105 |

Area under the ROC curve for days of $10M or more:

| Version | Days of $10M or more | `week` | `before` | `year` | `calm` | `together` | `near` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| $10M target | 15 | 0.890 | 0.806 | 0.887 | 0.728 | 0.910 | 0.436 |
| $250M target | 15 | 0.824 | 0.806 | 0.876 | 0.728 | 0.864 | 0.436 |
| $50M, without the three largest days | 12 | 0.837 | 0.764 | 0.876 | 0.679 | 0.898 | 0.416 |

## Added after seeing the result, so not part of the test

Sort the 275 books by the `year` distance and cut them into five groups of 55. This is the chart on the dashboard.

| Distance, in typical days | Liquidated over the next day | Share of the total | Days of $10M or more |
| --- | ---: | ---: | ---: |
| 0.2 to 3.3 | $1,086M | 85.0% | 11 |
| 3.3 to 4.0 | $135M | 10.5% | 3 |
| 4.0 to 4.8 | $18M | 1.4% | 0 |
| 4.8 to 5.7 | $31M | 2.4% | 1 |
| 5.7 to 8.5 | $8M | 0.6% | 0 |

A simple equal fall in every price sorts the days just as well: its closest group holds 86.5% of the total.

## What limits this

- The books are one day in about 29 hours over 11 months, mostly quiet. A few large days carry most of the dollars.
- The outcome counts Aave v3 core only, at the prices of the book.
- The first books have only about 46 days of pool prices behind them, so their `year` is shorter than a year.
- Eleven months of one market. It may not hold in another.

Check it: `evidence/distance/books.csv` has every book's numbers, and `python -m radar.distance_test rescore` rebuilds the scores from it.
