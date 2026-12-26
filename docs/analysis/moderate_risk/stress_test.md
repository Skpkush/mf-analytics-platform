# Does the shortlist's smaller fall hold up?

**Only partly.** The shortlist fell less than similar funds in this period, but that relied on funds holding gold while gold was rising. The risk limits did the rest of the work. The score added almost nothing.

Each test picks five funds using past data only, then holds them for one year. There are 46 weekly start dates, from 20 June 2024 to 19 May 2025.

## Results

The gap is how many points less the shortlist fell than random five-fund baskets with the same category mix.

| Test | Shortlist's worst fall | Similar baskets | Gap | Smaller fall on |
|---|---:|---:|---:|---:|
| All funds | −3.62% | −4.45% | 0.83 | 91.3% of dates |
| Control: only funds with enough history | −3.66% | −4.37% | 0.71 | 91.3% of dates |
| Without funds at 15% gold or more | −3.74% | −4.28% | 0.54 | 82.6% of dates |
| Without funds at 12% gold or more | −3.68% | −4.09% | 0.41 | 58.7% of dates |
| **Without funds at 10% gold or more** | **−3.82%** | **−3.82%** | **0.01** | **37.0% of dates** |
| Without funds at 8% gold or more | −3.89% | −3.77% | −0.13 | 26.1% of dates |
| Regular plans | −3.75% | −4.67% | 0.92 | 97.8% of dates |

## What each test shows

1. **Fairer comparison.** The first test compared a basket of five funds with single funds, and spreading money over five funds softens a fall by itself. On these dates that gap is 1.20 points. Against baskets it is 0.83.
2. **Gold.** The more gold-like funds are removed, the smaller the gap, until it is gone. Two of today's five funds behave as if they hold gold: SBI Multi Asset at about 14% and WhiteOak Multi Asset at about 12%.
3. **Risk limits, not the score.** Random baskets that pass the same risk limits fell 3.72%, only 0.10 points more than the shortlist.
4. **Luck.** I rebuilt each year 100 times from shuffled 20-day blocks of its real daily returns. The shortlist fell less in 90.3% of those years. The usual gap was 0.52 points, and 90% of years were between −0.20 and 1.53. For return, it was ahead in only 54.8% of years, close to a coin toss.
5. **Costs.** NAVs already include costs, so subtracting them again would count them twice. Regular plans, which cost more, returned 8.78% a year against 9.55% for Direct plans. The gap in falls was similar.
6. **Dividends.** The Nifty 50 used here leaves out dividends. I reran today's screen with a Nifty 50 index fund, which keeps them. It grew 10.25% a year over 3 years, against 9.20% for the index. The same five funds were picked.

## What an advisor should take from this

- Treat the list as funds that met strict risk limits, not as proof of a better way to pick funds.
- The two multi-asset funds carry the gold effect. Ask whether the client wants gold before using them.

## Limits

- The dates overlap, so this is about two years of evidence, not 46 separate tests. Gold rose sharply during it, and there was no crash.
- The data has no holdings. Gold content is estimated from how each fund's weekly returns moved with a gold ETF and the Nifty 50 over 3 years, so it is not the fund's real holding.
- The 15% and 10% gold limits were set first. The 15% limit removed one fund on only 4 of the 46 dates, so I added 12% and 8% afterwards. All four are shown.
- The gold tests also leave out funds too new to measure. The control row shows the effect of that alone.
- The shuffled years keep each date's five funds fixed, so they show luck in the market's path, not in the choice of funds.

## Reproduce

```bash
python -m scripts.analytics.shortlist_stress_test
```

It takes about two minutes. Outputs: [`stress_test.json`](stress_test.json) and [`stress_test_windows.csv`](stress_test_windows.csv).
