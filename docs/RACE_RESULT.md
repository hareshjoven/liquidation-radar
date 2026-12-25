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
