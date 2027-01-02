# Does the shortlist's smaller fall hold up?

**Only partly.** The shortlist fell less than similar funds in this period, but most of that came from funds holding gold. The risk limits did the rest of the work. The score added almost nothing.

Each test picks five funds using past data only, then holds them for one year. There are 75 weekly start dates, from 20 June 2024 to 15 December 2025.

## Results

The gap is how many points less the shortlist fell than random five-fund baskets with the same category mix.

| Test | Shortlist's worst fall | Similar baskets | Gap | Smaller fall on |
|---|---:|---:|---:|---:|
| All funds | −4.18% | −4.96% | 0.78 | 97.3% of dates |
| Control: only funds with enough history | −4.20% | −4.86% | 0.66 | 94.7% of dates |
| Without funds at 15% gold or more | −4.23% | −4.81% | 0.59 | 90.7% of dates |
| Without funds at 12% gold or more | −4.16% | −4.49% | 0.33 | 70.7% of dates |
| **Without funds at 10% gold or more** | **−4.14%** | **−4.27%** | **0.13** | **53.3% of dates** |
| Without funds at 8% gold or more | −4.10% | −4.28% | 0.18 | 57.3% of dates |
| Regular plans | −4.25% | −5.15% | 0.90 | 98.7% of dates |

## What each test shows

1. **Fairer comparison.** The first test compared a basket of five funds with single funds, and spreading money over five funds softens a fall by itself. On these dates that gap is 1.25 points. Against baskets it is 0.78.
2. **Gold.** Removing the funds at 10% gold or more cuts the gap from 0.78 to 0.13 points, and it then holds on only about half the dates. Two of today's five funds behave as if they hold gold: WhiteOak Multi Asset at about 14% and HDFC Multi Asset at about 11%.
3. **Risk limits, not the score.** Random baskets that pass the same risk limits fell 4.23%, only 0.05 points more than the shortlist.
4. **Luck.** I rebuilt each year 100 times from shuffled 20-day blocks of its real daily returns. The shortlist fell less in 91.3% of those years. The usual gap was 0.51 points, and 90% of years were between −0.16 and 1.33. For return, it was ahead in only 38.9% of years, so it usually earned less.
5. **Costs.** NAVs already include costs, so subtracting them again would count them twice. Regular plans, which cost more, returned 6.96% a year against 7.74% for Direct plans. The gap in falls was similar.
6. **Dividends.** The Nifty 50 used here leaves out dividends. I reran today's screen with a Nifty 50 index fund, which keeps them. It grew 8.45% a year over 3 years, against 7.48% for the index. The same five funds were picked.

## What an advisor should take from this

- Treat the list as funds that met strict risk limits, not as proof of a better way to pick funds.
- The two multi-asset funds carry the gold effect. Ask whether the client wants gold before using them.

## Limits

- The dates overlap, so this is about two and a half years of evidence, not 75 separate tests. Gold rose sharply until January 2026, then fell about 30%. There was no stock market crash.
- The data has no holdings. Gold content is estimated from how each fund's weekly returns moved with a gold ETF and the Nifty 50 over 3 years, so it is not the fund's real holding.
- The 15% and 10% gold limits were set first. The 15% limit removed one fund on only 4 of the 75 dates, so I added 12% and 8% afterwards. All four are shown.
- The gold tests also leave out funds too new to measure. The control row shows the effect of that alone.
- The shuffled years keep each date's five funds fixed, so they show luck in the market's path, not in the choice of funds.

## What changed with the December 2026 data

On data to 27 May 2026 (46 dates), the gap was 0.83 points for all funds and 0.01 without funds at 10% gold or more. Now it is 0.78 and 0.13 (75 dates). Gold still explains most of the gap, but no longer all of it.

## Reproduce

```bash
python -m scripts.analytics.shortlist_stress_test
```

It takes about two minutes. Outputs: [`stress_test.json`](stress_test.json) and [`stress_test_windows.csv`](stress_test_windows.csv).
