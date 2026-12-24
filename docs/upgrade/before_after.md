# Published numbers before and after the metrics upgrade

Rebuilt on 23 December 2026 (task 2.6). "Before" is what the repo published at commit `2935e15`.

**The five shortlisted funds and their order did not change.** The shortlist's lead over similar funds on return fell from 0.11 to 0.02 percentage points, so it has no real return edge. Its smaller worst fall held up: -3.60% against -4.70%.

## Why numbers changed

| Reason | What changed |
|---|---|
| **Rates** | The RBI repo rate in force on each day replaced a flat 6.5%, which was right on only about 40% of the days. Putting 6.5% back reproduces the old walk-forward returns and falls exactly. |
| **End date** | Everything now ends on the Nifty 50's last close, 27 May 2026. Some series ran to 28 May. |
| **Random band** | Prophet draws its 80% band from random samples, so its coverage moved on every run. A fixed seed now makes it repeatable. The model did not change. |
| **Formulas** | See the table below. |

| Metric | Before | Now |
|---|---|---|
| Sortino | Averaged falls over the falling days only | Averages over all days |
| Beta | Full history | Last 3 years |
| Alpha | Longest period available, often 5 years | Last 3 years |
| Worst fall | Full history | Last 3 years |
| Sharpe, Sortino and Treynor for cash funds | Calculated | Blank |
| Start of a 1Y, 3Y or 5Y period | Each fund's own dates | Nifty 50 trading days |

Unit splits did not affect the shortlist, because none of its 179 funds had one.

## Shortlist and trend test

| Number | Before | After | Reason |
|---|---:|---:|---|
| Data date | 2026-05-28 | 2026-05-27 | End date |
| Valid baskets | 1,064 | 1,036 | End date |
| Nifty 50 volatility | 12.97% | 12.98% | End date |
| Basket 3Y return per year | 13.02% | 12.97% | End date |
| Walk-forward: shortlist 1Y return | 9.63% | 9.47% | Rates |
| Walk-forward: peers' 1Y return | 9.52% | 9.45% | Rates |
| Walk-forward: shortlist worst fall | -3.62% | -3.60% | Rates |
| Walk-forward: peers' worst fall | -4.83% | -4.70% | Rates |
| Walk-forward: random baskets' 1Y return | 8.43% | 8.44% | End date |
| Return percentile against random baskets | 76.7 | 72.0 | Rates |
| Drawdown percentile against random baskets | 58.0 | 60.0 | Rates |
| Funds kept across 500 weightings, of 5 | 3.26 | 3.27 | Rates, end date |
| Kept in weight tests: Parag Parikh Conservative Hybrid | 73.2% | 75.4% | Rates, end date |
| Kept in weight tests: DSP Regular Savings | 43.0% | 43.4% | Rates, end date |
| Kept in weight tests: WhiteOak Multi Asset | 72.4% | 74.2% | Rates, end date |
| Kept in weight tests: Franklin Balanced Advantage | 41.0% | 38.6% | Rates, end date |
| Kept in weight tests: SBI Multi Asset | 96.4% | 95.4% | Rates, end date |
| Valid baskets with a 20% looser gate | 9,035 | 9,028 | End date |
| Trend: 80% band held, 30 days | 31.0% | 29.2% | Random band |
| Trend: 80% band held, 90 days | 32.7% | 33.7% | Random band |

Every other number in [`metrics.json`](../metrics.json) is unchanged, including Prophet's error at all three horizons.

In the walk-forward test, the picks changed in 3 of the 11 windows. The shortlist still beat peers on return in 5 of 11 windows and had a shallower fall in all 11.

## App: ETFs and indices

One value means no change at two decimals. Blank means too little history for the period, or a cash fund.

### Risk metrics

| Fund or index | Sharpe | Sortino | Beta | Alpha | Worst fall |
|---|---:|---:|---:|---:|---:|
| BSE Sensex | -1.01 → -0.93 | -0.97 → -1.24 | 1.00 → 0.99 | -1.06% → -2.23% | -16.85% → -16.18% |
| HDFC Nifty 50 ETF | -0.68 → -0.59 | -0.65 → -0.80 | 0.85 | 1.26% → 1.57% | -15.33% |
| ICICI Prudential Bharat 22 ETF | 0.40 → 0.48 | 0.39 → 0.66 | 0.95 → 1.06 | 16.80% → 15.27% | -21.84% |
| Motilal Oswal NASDAQ 100 ETF | 2.25 → 2.34 | 2.81 → 4.21 | 0.70 → 0.69 | 19.14% → 35.21% | -28.51% → -26.02% |
| Motilal Oswal Nifty 500 ETF | -0.30 → -0.20 | -0.30 → -0.29 | 0.74 → blank | 2.39% → blank | -18.64% → blank |
| Nifty 50 | -0.75 → -0.66 | -0.71 → -0.89 | 1.00 | 0.00% | -17.23% → -15.77% |
| Nifty 500 | -0.36 → -0.28 | -0.34 → -0.38 | 1.01 → 1.04 | 2.70% → 4.49% | -18.84% |
| Nifty Bank | -0.39 → -0.32 | -0.37 → -0.44 | 1.08 → 1.06 | -0.05% → -1.48% | -20.91% → -18.32% |
| Nifty IT | -1.40 → -1.35 | -1.33 → -1.73 | 0.95 → 0.87 | -7.53% → -9.07% | -40.52% |
| Nippon India ETF Bank BeES | -0.36 → -0.28 | -0.36 → -0.40 | 0.97 → 0.93 | 0.89% → -0.38% | -20.55% → -18.08% |
| Nippon India ETF Gold BeES | 1.50 → 1.57 | 1.41 → 2.18 | 0.08 → 0.22 | 18.12% → 29.22% | -24.44% |
| Nippon India ETF Junior BeES | 0.18 → 0.24 | 0.16 → 0.33 | 0.91 → 0.93 | 5.80% → 11.97% | -25.89% |
| Nippon India ETF Liquid BeES | -577.33 → blank | -15.87 → blank | -0.00 | -6.50% → -6.10% | -0.00% |
| Nippon India ETF Nifty BeES | -0.68 → -0.61 | -0.67 → -0.83 | 0.89 → 0.88 | 1.51% → 1.55% | -16.11% → -15.23% |
| SBI ETF Nifty 50 | -0.70 → -0.64 | -0.69 → -0.87 | 0.89 | 1.49% → 1.51% | -16.95% → -15.23% |
| SBI ETF Nifty Bank | -0.36 → -0.28 | -0.36 → -0.40 | 0.94 → 0.87 | 0.94% → -0.26% | -20.50% → -18.17% |

### Returns, volatility and Treynor

| Fund or index | 1Y return | 3Y per year | 5Y per year | Volatility | Treynor |
|---|---:|---:|---:|---:|---:|
| BSE Sensex | -6.97% | 6.67% | 7.87% → 7.89% | 12.90% | -13.50 → -12.44 |
| HDFC Nifty 50 ETF | -2.60% → -2.61% | 9.81% → 9.92% | blank | 12.45% | -10.75 → -9.46 |
| ICICI Prudential Bharat 22 ETF | 11.40% → 11.29% | 24.38% → 24.34% | 25.61% → 25.68% | 13.85% → 13.91% | 5.17 → 5.57 |
| Motilal Oswal NASDAQ 100 ETF | 84.44% → 85.95% | 43.32% → 43.26% | 27.34% → 27.41% | 26.14% → 26.25% | 111.83 → 115.94 |
| Motilal Oswal Nifty 500 ETF | 1.39% → 1.56% | blank | blank | 13.92% → 13.98% | -6.95 → blank |
| Nifty 50 | -3.70% | 8.92% → 8.91% | 8.94% → 8.96% | 12.77% | -10.20 → -9.10 |
| Nifty 500 | 0.66% | 13.53% → 13.51% | 11.67% → 11.70% | 13.68% | -5.77 → -4.56 |
| Nifty Bank | -0.90% | 7.61% → 7.60% | 9.08% → 9.10% | 15.86% | -6.87 → -5.95 |
| Nifty IT | -22.92% → -22.93% | -0.51% | 1.29% | 21.85% | -30.88 → -32.40 |
| Nippon India ETF Bank BeES | -0.15% → -0.16% | 8.34% → 8.33% | 9.76% → 9.78% | 15.36% → 15.42% | -6.84 → -6.00 |
| Nippon India ETF Gold BeES | 61.18% → 62.25% | 35.97% → 35.92% | 24.82% → 24.88% | 31.24% → 31.37% | 672.56 → 263.79 |
| Nippon India ETF Junior BeES | 8.27% → 8.02% | 20.72% → 20.69% | 14.52% → 14.55% | 15.71% → 15.78% | 1.95 → 2.82 |
| Nippon India ETF Liquid BeES | 0.00% | -0.00% | 0.00% | 0.01% | 65,000.00 → blank |
| Nippon India ETF Nifty BeES | -2.43% → -2.63% | 10.13% → 10.12% | 10.19% → 10.21% | 12.09% → 12.14% | -9.99 → -9.15 |
| SBI ETF Nifty 50 | -2.51% → -2.81% | 10.12% → 10.11% | 10.16% → 10.19% | 11.92% → 11.97% | -10.10 → -9.26 |
| SBI ETF Nifty Bank | -0.33% → -0.22% | 8.30% → 8.29% | 9.74% → 9.76% | 15.72% → 15.78% | -7.23 → -6.45 |

- **Motilal Oswal Nasdaq 100 ETF** has the largest alpha change. The old figure compared 5 years of growth, and the new one compares 3.
- **Motilal Oswal Nifty 500 ETF** has less than 3 years of history, so its beta, alpha and worst fall are now blank.
- These are market prices from Yahoo, not NAVs, so they can differ from AMFI figures for the same ETF.

The Portfolio Analyzer mix chart now uses the average repo rate over the funds' shared history. In a mix of Nifty, Gold and Bank BeES, the best Sharpe went from 1.03 to 1.09.

## Power BI: not updated yet

The PBIX and its screenshots still hold the older metrics. These figures no longer match, or are wrong:

| Page | Shown | Problem |
|---|---|---|
| Fund Performance | Gold 5Y CAGR -4.58% | Caused by unit splits. AMFI gold ETFs returned 24.5% to 24.8% a year |
| Risk & Volatility | Gold worst fall -39.6% | Includes false falls from unit splits |
| Executive Overview, Fund Performance | "Nifty 50 benchmark" 8.94 beside 1Y returns | 8.94% is the Nifty's 5Y growth per year. Its 1Y return is -3.70% |
| Executive Overview | Nifty volatility 12.09 | This is Nifty BeES. The Nifty 50 is 12.77% |
| All three | Average Sharpe -0.69, Sortino -1.75, Treynor 11.53 | Use a flat 6.5% and include cash funds |
| Executive Overview, Fund Performance | 65% of funds with alpha above 0 | Uses the old alpha period and 6.5% |
| Risk & Volatility | Average beta 0.50, average worst fall -12.54 | Use full history, not 3 years |

## Reproduce

```bash
python scripts/transformation/adjust_nav.py
python scripts/etl/build_app_snapshot.py
python scripts/analytics/moderate_risk_shortlist.py
python scripts/ml/backtest_nav_trend.py
python scripts/analytics/build_metrics_manifest.py
python scripts/etl/build_marts.py
```

## Correction in task 3.3: Dividend Yield funds

All 46 Dividend Yield plans were treated as payout plans, because the rule looked for the word "dividend" in the name.
The 20 live growth plans among them now count as funds with usable metrics. No fund's own return or risk figure changed,
and the shortlist is the same.

| Across funds with usable metrics | Before | After |
|---|---:|---:|
| Funds | 3,267 | 3,287 |
| Median 1Y return | 4.57% | 4.53% |
| Median 3Y return a year | 10.10% | 10.15% |
| Median 5Y return a year | 9.65% | 9.71% |
| Median beta | 0.569 | 0.578 |
