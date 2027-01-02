# Which 5 funds should an advisor suggest to a moderate-risk client?

**Data to 24 December 2026.** Historical screen for a portfolio project, not investment advice.

## Answer

| # | Fund (Direct Growth) | Category | Role | 3Y CAGR | Volatility | Worst fall | Beta | Kept in weight tests |
|---|---|---|---|---|---|---|---|---|
| 1 | Parag Parikh Conservative Hybrid | Conservative Hybrid | Stabiliser | 8.6% | 2.8% | −2.7% | 0.12 | 80% |
| 2 | ICICI Prudential Regular Savings | Conservative Hybrid | Stabiliser | 8.6% | 3.3% | −3.0% | 0.20 | 76% |
| 3 | WhiteOak Capital Multi Asset Allocation | Multi Asset | Diversifier | 15.1% | 5.8% | −6.1% | 0.31 | 81% |
| 4 | Kotak Equity Savings | Equity Savings | Stabiliser | 9.1% | 5.8% | −6.0% | 0.37 | 79% |
| 5 | HDFC Multi Asset Allocation | Multi Asset | Diversifier | 10.9% | 7.9% | −8.9% | 0.53 | 79% |

The equal-weight basket returned 10.5% a year over about three years, with a worst fall of −4.8%. The Nifty 50's worst fall in the same window was −15.8%. Average beta is 0.31, near the cautious end of the moderate band.

**What this result means:** the shortlist fell less than similar funds, but earned a little less too. A later [stress test](stress_test.md) found that most of the smaller fall came from funds holding gold. The list also changes over time: only funds 1 and 3 were on it in May 2026.

**The weakest pick is fund 5.** Its own score is low (26 out of 100). It has the highest beta of the five, which helps the basket reach its minimum average beta of 0.30.

## How the list was built

| Step | Rule | Funds left |
|---|---|---|
| Universe | Open-ended Direct-Growth schemes in 7 categories: Balanced Advantage, Equity Savings, Multi Asset, Conservative Hybrid, Corporate Bond, Banking & PSU, Short Duration | 186 |
| History | At least 95% of daily NAVs over about 3 years, and still live | 149 |
| Risk gate | Volatility and worst fall at most 60% of the Nifty 50, beta at most 0.60, volatility at least 1.5%, no one-day move over 10% | 51 |
| Basket rules | 5 different AMCs, at most 2 funds per category, pair correlation at most 0.85, average beta from 0.30 to 0.50 | 2,943 valid baskets |
| Score | Best total score: consistency against category peers 30%, Sortino 30%, worst fall 20%, downside capture 20% | 5 |

Raw return is deliberately not a direct score input, so the list does not simply chase last year's winners.

**One rule was added after seeing a result.** The first pass had no basket beta band and landed at beta 0.22, which is a conservative client rather than a moderate one. On the May 2026 data, that first version also looked too good: it beat peers on return in all 11 test windows. With the band in place, the return edge disappeared. The band is a judgement call, and it is disclosed here for that reason.

## Would it have worked?

Each month from June 2024 to November 2025, the method used only earlier data to pick five funds, which were then held for one year.

| Approach | Avg 1Y return | Avg worst fall |
|---|---:|---:|
| This shortlist | 7.92% | −4.15% |
| Same-category peers | 8.35% | −5.35% |
| Top 5 by last year's return | 6.93% | −6.06% |
| Random valid baskets | 6.93% | −4.24% |

- **Against peers:** a shallower fall in 18 of 18 windows, but a higher return in only 5 of 18. On average it earned 0.43 percentage points less.
- **Against return-chasing:** a shallower fall in 15 of 18 windows and a higher return in 11 of 18.
- **Against random valid baskets:** 73rd percentile on return, but only 56th on drawdown. The rules deliver most of the drawdown benefit. The score adds about 1 point of return and almost no drawdown protection.

The 18 windows overlap, so this is about two and a half years of evidence. It is not 18 independent tests.

**This table flatters the shortlist a little.** It compares a basket of five funds with single peers, and spreading money over five funds softens a fall by itself. The [stress test](stress_test.md) compares it with random five-fund baskets instead.

## How stable is the list?

- **Score weights:** across 500 random weightings, 3.9 of the 5 funds stayed on average.
- **Looser gate (+20%):** 2 of 5 funds stayed.
- **Tighter gate (−20%):** 1 of 5 stayed, and only one valid basket exists, because the fund beta cap then conflicts with the basket beta floor.
- **Regular plans:** rerunning on Regular plans, which a distributor would sell, picked only 2 of the same five funds. Run the screen on the plan type the client will buy.
- **Seven months later:** 2 of the 5 funds from the May 2026 list are still on it. The score was steady when the weights changed, but not when the data moved on.

## What an advisor must still check

- **Gold exposure:** two of the five are multi-asset funds, and most of the method's smaller fall came from funds like these ([stress test](stress_test.md)). Gold rose sharply until January 2026, then fell about 30% by December.
- **No severe crash in the window:** the Nifty's worst fall was −15.8%. These funds have not been tested here against a 2020-style shock.
- **Short record:** WhiteOak Multi Asset started in May 2023, so its history is close to the 3-year minimum.
- **Missing data:** NAV data has no expense ratio detail, AUM, holdings, credit quality, manager tenure, exit load or tax treatment.
- **Riskometer:** "moderate" here is measured from NAV behaviour. Check each fund's current SEBI riskometer and scheme documents.
- **Suitability:** the client's goals, horizon and tax position come before any screen.

## What changed in December 2026

First, the numbers were rebuilt with one metrics module and dated RBI repo rates. The five funds and their order stayed the same. Old and new values are in [`before_after.md`](../../upgrade/before_after.md).

Then, on 28 December, the data was brought forward from 27 May to 24 December 2026:

| | Data to 27 May | Data to 24 December |
|---|---:|---:|
| Schemes screened, passed the gate | 179, 49 | 186, 51 |
| Test windows | 11 | 18 |
| Shortlist return, worst fall | 9.47%, −3.60% | 7.92%, −4.15% |
| Peer return, worst fall | 9.45%, −4.70% | 8.35%, −5.35% |
| Windows with a higher return than peers | 5 of 11 | 5 of 18 |

- **Why the results moved:** the seven new windows cover a weaker market, and the shortlist trailed peers on return in all seven.
- **Funds that left:** DSP Regular Savings, Franklin India Balanced Advantage and SBI Multi Asset Allocation.
- **Funds that joined:** ICICI Prudential Regular Savings, Kotak Equity Savings and HDFC Multi Asset Allocation.

## Known limits

- Categories come from the December 2026 AMFI file, so a fund that changed category is labelled by its current one.
- The Nifty 50 is a price index, not total return. This affects return comparisons more than beta.
- Peer medians include funds alive at each test date, but schemes missing from the 2026 AMFI file cannot be included.

## Reproduce

```bash
python scripts/transformation/adjust_nav.py
python scripts/analytics/moderate_risk_shortlist.py
python -m scripts.analytics.shortlist_stress_test
```

Outputs: [`shortlist.csv`](shortlist.csv), [`walk_forward.csv`](walk_forward.csv), [`summary.json`](summary.json).
