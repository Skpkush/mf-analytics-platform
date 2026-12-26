# Which 5 funds should an advisor suggest to a moderate-risk client?

**Data to 27 May 2026.** Historical screen for a portfolio project, not investment advice.

## Answer

| # | Fund (Direct Growth) | Category | Role | 3Y CAGR | Volatility | Worst fall | Beta | Kept in weight tests |
|---|---|---|---|---|---|---|---|---|
| 1 | Parag Parikh Conservative Hybrid | Conservative Hybrid | Stabiliser | 10.3% | 2.8% | −2.2% | 0.13 | 75% |
| 2 | DSP Regular Savings | Conservative Hybrid | Stabiliser | 9.7% | 3.2% | −3.2% | 0.20 | 43% |
| 3 | WhiteOak Capital Multi Asset Allocation | Multi Asset | Diversifier | 16.8% | 5.6% | −6.1% | 0.32 | 74% |
| 4 | Franklin India Balanced Advantage | Balanced Advantage | Equity flex | 12.9% | 7.0% | −8.1% | 0.49 | 39% |
| 5 | SBI Multi Asset Allocation | Multi Asset | Diversifier | 18.5% | 7.7% | −8.6% | 0.42 | 95% |

The equal-weight basket returned 13.0% a year over about three years, with a worst fall of −5.2%. The Nifty 50's worst fall in the same window was −15.8%. Average beta is 0.31, near the cautious end of the moderate band.

**What this result means:** the shortlist fell less than similar funds, but did not earn clearly more. A later [stress test](stress_test.md) found that the smaller falls relied on funds holding gold. Treat funds 1, 3 and 5 as the steadier core, and funds 2 and 4 as swappable for a close alternative.

## How the list was built

| Step | Rule | Funds left |
|---|---|---|
| Universe | Open-ended Direct-Growth schemes in 7 categories: Balanced Advantage, Equity Savings, Multi Asset, Conservative Hybrid, Corporate Bond, Banking & PSU, Short Duration | 179 |
| History | At least 95% of daily NAVs over about 3 years, and still live | 139 |
| Risk gate | Volatility and worst fall at most 60% of the Nifty 50, beta at most 0.60, volatility at least 1.5%, no one-day move over 10% | 49 |
| Basket rules | 5 different AMCs, at most 2 funds per category, pair correlation at most 0.85, average beta from 0.30 to 0.50 | 1,036 valid baskets |
| Score | Best total score: consistency against category peers 30%, Sortino 30%, worst fall 20%, downside capture 20% | 5 |

Raw return is deliberately not a direct score input, so the list does not simply chase last year's winners.

**One rule was added after seeing a result.** The first pass had no basket beta band and landed at beta 0.22, which is a conservative client rather than a moderate one. That first version also looked too good: it beat peers on return in all 11 test windows. With the band in place, the return edge disappeared. The band is a judgement call, and it is disclosed here for that reason.

## Would it have worked?

Each month from June 2024 to April 2025, the method used only earlier data to pick five funds, which were then held for one year.

| Approach | Avg 1Y return | Avg worst fall |
|---|---:|---:|
| This shortlist | 9.47% | −3.60% |
| Same-category peers | 9.45% | −4.70% |
| Top 5 by last year's return | 7.96% | −6.16% |
| Random valid baskets | 8.44% | −3.73% |

- **Against peers:** a shallower fall in 11 of 11 windows, but higher return in only 5 of 11. The average gap is 0.02 percentage points, so return is a tie.
- **Against return-chasing:** a shallower fall in 11 of 11 windows and a higher return in 9 of 11.
- **Against random valid baskets:** 72nd percentile on return, 60th on drawdown. The rules deliver most of the drawdown benefit. The score adds a modest return edge and little drawdown protection.

The 11 windows overlap, so this is about two years of evidence. It is not 11 independent tests.

**This table flatters the shortlist a little.** It compares a basket of five funds with single peers, and spreading money over five funds softens a fall by itself. The [stress test](stress_test.md) compares it with random five-fund baskets instead.

## How stable is the list?

- **Score weights:** across 500 random weightings, 3.3 of the 5 funds stayed on average.
- **Looser gate (+20%):** 3 of 5 funds stayed.
- **Tighter gate (−20%):** no valid basket exists, because the fund beta cap then conflicts with the basket beta floor.
- **Regular plans:** rerunning on Regular plans, which a distributor would sell, picked the same five funds.

## What an advisor must still check

- **Gold exposure:** two of the five are multi-asset funds, and gold rose sharply in this window. That tailwind may not repeat. Without gold-holding funds, the method fell as much as similar baskets ([stress test](stress_test.md)).
- **No severe crash in the window:** the Nifty's worst fall was −15.8%. These funds have not been tested here against a 2020-style shock.
- **Short records:** WhiteOak Multi Asset and Franklin Balanced Advantage have short histories, close to the 3-year minimum.
- **Missing data:** NAV data has no expense ratio detail, AUM, holdings, credit quality, manager tenure, exit load or tax treatment.
- **Riskometer:** "moderate" here is measured from NAV behaviour. Check each fund's current SEBI riskometer and scheme documents.
- **Suitability:** the client's goals, horizon and tax position come before any screen.

## What changed in December 2026

The numbers were rebuilt with one metrics module and dated RBI repo rates. The five funds and their order stayed the same. Old and new values are in [`before_after.md`](../../upgrade/before_after.md).

## Known limits

- Categories come from the May 2026 AMFI file, so a fund that changed category is labelled by its current one.
- The Nifty 50 is a price index, not total return. This affects return comparisons more than beta.
- Peer medians include funds alive at each test date, but schemes missing from the 2026 AMFI file cannot be included.

## Reproduce

```bash
python scripts/transformation/adjust_nav.py
python scripts/analytics/moderate_risk_shortlist.py
python -m scripts.analytics.shortlist_stress_test
```

Outputs: [`shortlist.csv`](shortlist.csv), [`walk_forward.csv`](walk_forward.csv), [`summary.json`](summary.json).
