# KPI Definitions — Mutual Fund Analytics Platform

This document defines every metric computed in the analytics layer
(`scripts/analytics/`), exposed through the SQL views (`scripts/sql/views/`),
and surfaced in the Power BI dashboard and Streamlit app.

> **Scope note:** in the app, time-series metrics cover **11 ETFs and 5 benchmark
> indices** (≥ 200 trading days of history). Other schemes appear in the directory
> with one NAV. Daily AMFI history is used by the moderate-risk analysis.
> Project-level counts live in [`metrics.json`](metrics.json), not here.

## Rules for every metric

- **One module:** `scripts/analytics/fund_metrics.py` holds every formula. Other scripts and the app import it.
- **Trading days:** the Nifty 50's own dates. All series end on its last close, 24 December 2026 in this data.
- **Risk-free rate:** the RBI repo rate in force on each day, from `data/reference/risk_free_rate.csv`. It averages about 5.3% over the last year. A flat 6.5% was used before December 2026.
- **Unit splits:** AMFI NAVs are adjusted for splits and cleaned first, by `scripts/transformation/adjust_nav.py`.
- **Power BI** still shows the older figures. See [`before_after.md`](upgrade/before_after.md).

| Metric | Period | Daily returns needed |
|---|---|---:|
| 1Y return, volatility, Sharpe, Sortino, Treynor | 1 year | 200 |
| 3Y CAGR, beta, alpha, maximum drawdown | 3 years | 550 |
| 5Y CAGR | 5 years | 1,000 |

---

## Return Metrics

### CAGR (1Y / 3Y / 5Y)
**Compound Annual Growth Rate** — the constant annual rate that grows the
starting NAV to the ending NAV over the period.

```
CAGR = (NAV_end / NAV_start) ^ (365.25 / days) − 1
```

- **Interpretation:** smooths volatile year-to-year returns into a single
  annualised figure. A 5Y CAGR of 10.21% (e.g. NIFTYBEES) means the fund grew
  ~10.21% per year on average over 5 years.

### Total Return (1Y / 3Y / 5Y)
Point-to-point returns measured over a fixed lookback window ending on the
latest available trading day.

```
Return_nY = (NAV_today / NAV_(today − nY)) − 1
```

- **Interpretation:** the full growth over the period, not a yearly rate. It depends
  on the start and end dates chosen.

### Absolute Return
Total, non-annualised point-to-point return over the available history.

```
Absolute Return = (NAV_end / NAV_start) − 1
```

- **Interpretation:** raw cumulative gain/loss, not adjusted for time. Useful
  for short horizons (< 1 year) where annualising would distort the figure.

---

## Risk Metrics

### Sharpe Ratio
Excess return (over the risk-free rate) per unit of **total** risk.

```
Sharpe = mean(daily excess return) / stdev(daily excess return) × √252
```

- **Daily excess return** = the fund's return minus that day's repo rate / 252.
- **Thresholds:** `> 1` good · `0–1` acceptable · `< 0` the fund underperformed
  the risk-free rate (poor risk-adjusted outcome).
- **Cash funds:** left blank for liquid, overnight and money market funds, because
  their tiny volatility makes the ratio meaningless.

### Sortino Ratio
Like Sharpe, but penalises only **downside** volatility (it does not punish
upside swings).

```
Sortino = mean(daily excess return) × 252 / σ_downside
σ_downside = √( mean( min(daily excess return, 0)² ) ) × √252
```

- **σ_downside** averages over **all** days, and days above the risk-free rate count as
  zero. The older version averaged over the falling days only, which overstated risk.
- **Difference from Sharpe:** Sharpe uses total volatility; Sortino isolates
  harmful (downside) volatility, so it rewards funds whose volatility is mostly
  to the upside.

### Treynor Ratio
Excess return per unit of **systematic (market) risk** rather than total risk.

```
Treynor = (1Y CAGR − average R_f) / β
```

- **Interpretation:** measures reward per unit of non-diversifiable market risk.
  Best compared across funds within the same market exposure. It is unreliable when
  β is near zero, as for gold (GOLDBEES β = 0.22), and is left blank for cash funds.

### Standard Deviation / Volatility
Annualised dispersion of periodic returns around the mean.

```
σ = stdev(daily returns) × √252
```

- **Interpretation:** higher σ = wider swings = higher total risk. NIFTYBEES
  σ ≈ 12.14% (1Y) is typical for a large-cap equity index ETF.

### Maximum Drawdown
The largest peak-to-trough decline over the last 3 years.

```
Max Drawdown = min over t of [ (NAV_t − running_peak_t) / running_peak_t ]
```

- **Interpretation:** worst loss an investor would have suffered if they bought
  at the peak and sold at the trough. Always ≤ 0; closer to 0 is better.
  A −15.23% drawdown means the fund fell 15.23% from its high at the worst point.

---

## Market Metrics

### Alpha (Jensen's Alpha)
Return earned **above** what CAPM predicts for the fund's level of market risk.

```
Alpha = R_p − [ R_f + β × (R_m − R_f) ]
```

- **R_p, R_m** = 3Y CAGR of the fund and the Nifty 50. **R_f** = average repo rate over
  the same 3 years.
- **Interpretation:** positive alpha = manager/strategy added value beyond market
  exposure (e.g. GOLDBEES α ≈ +29.22%); negative alpha = underperformed the
  risk-adjusted expectation (e.g. Nifty IT α ≈ −9.07%).

### Beta (OLS vs Nifty 50)
Sensitivity of fund returns to market (Nifty 50) returns — the OLS regression
slope of fund returns on benchmark returns.

```
β = Cov(R_p, R_m) / Var(R_m)        (OLS slope, daily returns, 3 years)
```

- **Thresholds:** `β < 1` defensive (moves less than the market) ·
  `β ≈ 1` market-like · `β > 1` aggressive (amplifies market moves).
- **Sanity checks:** `^NSEI` self-beta = 1.0, α = 0.0; NIFTYBEES β ≈ 0.88;
  LIQUIDBEES β ≈ 0 (no equity-market correlation).

### Information Ratio
> **Not implemented.** Definition only: no script calculates this metric yet.

Active return over a benchmark per unit of **tracking error** (consistency of
outperformance).

```
Information Ratio = (R_p − R_b) / TrackingError
TrackingError    = stdev(R_p − R_b)
```

- **Interpretation:** how reliably a fund beats its benchmark. Higher = more
  consistent active outperformance, not just a one-off lucky period.

---

## Dashboard KPIs

These are the aggregate cards/measures shown on the Power BI dashboard and the
Streamlit home page.

### Scheme Count
Total number of mutual fund **schemes** ingested into `Dim_Fund`
(plan/option variants counted separately).

```
Scheme Count = COUNT(Dim_Fund rows where is_active)
```

### Unique Funds
Distinct underlying funds after collapsing plan/option variants (Regular/Direct,
Growth/IDCW) to their base name.

```
Unique Funds = DISTINCTCOUNT(Dim_Fund[base_fund_name])
```

- **Why it differs from Scheme Count:** one fund can appear as many schemes
  (Direct-Growth, Regular-IDCW, …); this collapses them to the real fund count.

### Outperforming %
Share of the metric-bearing universe that beat its CAPM expectation
(positive Jensen's alpha).

```
Outperforming % = COUNT(funds where alpha > 0) / COUNT(funds with metrics) × 100
```

### Avg Sharpe (Power BI)
Mean Sharpe ratio across the metric-bearing universe, **capped at ±10** before
averaging to prevent near-zero-volatility cash funds (e.g. LIQUIDBEES,
Sharpe ≈ −578) from distorting the average.

```
Avg Sharpe = AVERAGE( CLAMP(sharpe_ratio, −10, +10) )
```

- **Why the cap:** a handful of cash-equivalent funds produce mathematically
  correct but extreme ratios; clamping keeps the headline KPI representative of
  the equity/ETF universe.

---

## Data Sources

| Source | Use | Detail |
|---|---|---|
| **AMFI India** | Daily NAV history + latest snapshot | Counts in [`metrics.json`](metrics.json) |
| **Yahoo Finance** | ETF + benchmark daily time series | 11 ETFs + 5 benchmarks (~1,236 trading days each) — the metric-bearing universe |
| **Risk-free rate** | Sharpe / Sortino / Treynor / Alpha | **RBI repo rate on each day** (`data/reference/risk_free_rate.csv`) |
| **Benchmark** | Beta, Alpha | **Nifty 50 (`^NSEI`)** |

---

_Formulas implemented in `scripts/analytics/`; exposed via
`vw_fund_performance`, `vw_risk_summary`, and `vw_aum_summary`._
