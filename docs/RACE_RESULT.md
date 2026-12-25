# Race model: result

Rules: [RACE_TEST.md](RACE_TEST.md), written before the first fit.

## Locked before the test books were opened

This section was committed before the test ran.

| File | SHA-256 |
| --- | --- |
| `data/race/model.json` | `dfcdcfe6b8bea61f3f39c94187bf1bb74a6773f8905f0e75ef17b4b0779fed4e` |
| `data/race/platt.json` | `2a758e916dee0aec098602dd304c7be2642765f5d3405dac88711b1a53f06520` |
| `data/race/boost.txt` | `fa482709a27f783ba52363f5d4011158ba513a7fdf42aa57846fe46f5c114647` |
| `radar/race.py` | `1eccc4b6d0872ad3a9e66f0690a9a2219af56d8a05f4d7a47a87a38cb6595d34` |
| `radar/race_fit.py` | `92a86da935d6837f926eb78af14d107c3077624e7e95db692ec44cf4b9bcec20` |

Fitted on 182 books, 2,992,309 borrower rows and 5,307 liquidations. Mean log loss on those same books, so not evidence:

| race | platt | radar | clim | gbm | boost |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.006423 | 0.006430 | 0.006616 | 0.007814 | 0.009284 | 0.002285 |

Even here the race beats the recalibrated odds by almost nothing, and its 95% intervals against three of the four required
rivals (`platt`, `radar`, `gbm`) include zero. A pass on new books is unlikely.

## Every version tried, all on fit books only

1. **v1:** owner moves and liquidations fitted along the price path.
2. **Crash fix:** assets listed after a book's date are dropped from it. No change to the formula.
3. **Speed:** the path tracker was rewritten, finished books are cached, fewer workers run, and fitting is a separate step from the rivals.
4. **v2:** adds how far the health factor swings on the path.
5. **v3, the one tested:** adds the levels where an owner's action leaves the health factor.

## Result: it failed

The test ran once, on 25 December 2026, with the locked files above. Their hashes were the same afterwards.

93 books from 1 September 2026, 1,568,939 borrower rows, 4,468 liquidations. Lower log loss and Brier score are better. A lead above zero favours the race.

| Method | Log loss | Brier score | Liquidations expected | Race's lead in log loss (95% interval) |
| --- | ---: | ---: | ---: | ---: |
| Race model | 0.008219 | 0.0019859 | 2,674 |  |
| Our odds, corrected on past data (`platt`) | 0.008056 | 0.0019146 | 3,862 | -0.000162 (-0.001351 to +0.000547) |
| Our odds as they are (`radar`) | 0.008491 | 0.0020505 | 2,334 | +0.000273 (-0.000033 to +0.000723) |
| Machine learning (`boost`) | 0.009906 | 0.0022415 | 1,516 | +0.001687 (-0.000422 to +0.005606) |
| Past year (`clim`) | 0.011409 | 0.0025370 | 1,081 | +0.003190 (-0.000406 to +0.010034) |
| Random walk (`gbm`) | 0.015600 | 0.0025305 | 746 | +0.007382 (-0.000340 to +0.022704) |

**Verdict under the rules: fail, and no strong pass.** On average the race scored better than four of its five rivals, but every one of those
intervals includes zero. The simple correction of our own odds scored better than the race. So the race is not used for any headline
odds, and it is not logged hourly.

Three books hold 3,619 of the 4,468 liquidations. Without them:

| Method | Log loss | Brier score | Liquidations expected | Race's lead in log loss (95% interval) |
| --- | ---: | ---: | ---: | ---: |
| Race model | 0.001869 | 0.0003838 | 1,542 |  |
| Our odds, corrected on past data (`platt`) | 0.002284 | 0.0004094 | 2,229 | +0.000415 (+0.000209 to +0.000691) |
| Our odds as they are (`radar`) | 0.001929 | 0.0003985 | 1,204 | +0.000059 (-0.000079 to +0.000218) |
| Machine learning (`boost`) | 0.001659 | 0.0003897 | 894 | -0.000210 (-0.000655 to +0.000215) |
| Past year (`clim`) | 0.001865 | 0.0004053 | 911 | -0.000004 (-0.000368 to +0.000344) |
| Random walk (`gbm`) | 0.001650 | 0.0003899 | 602 | -0.000219 (-0.000666 to +0.000185) |

Here the race has the best Brier score but only the fourth best log loss. The one interval that excludes zero is its lead over the corrected odds.

| Race odds | Borrower rows | Expected | Seen |
| --- | ---: | ---: | ---: |
| 0% to 0.01% | 1,293,265 | 22 | 107 |
| 0.01% to 0.1% | 188,399 | 51 | 122 |
| 0.1% to 1% | 59,140 | 193 | 283 |
| 1% to 3% | 13,060 | 229 | 484 |
| 3% to 10% | 9,072 | 499 | 922 |
| 10% to 30% | 3,964 | 669 | 1,019 |
| 30% to 100% | 2,039 | 1,012 | 1,531 |

**What we learned**

- The race still expects too few liquidations: 2,674 against 4,468 seen. Every band above saw more than it expected.
- The order of the methods depends on a few crash days. With this little independent data, the test can't separate methods this close.
- Knowing how owners behaved in the past did not give a clear gain over correcting the price-only odds.
