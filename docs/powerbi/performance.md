# Report performance

Measured on 24 December 2026 with Performance Analyzer in Power BI Desktop 2.153.

| | Old report | New report |
|---|---|---|
| Pages | 4 | 9, and a hover card |
| File size | 169.4 MB | 7.4 MB |
| Slowest visual on refresh | 37.88 s | 0.36 s |
| Visuals over 1 second | 1 | 0 |

Every visual timed in the new report is under the 1 second target, on refresh and on first load.

## New report

| Page | First load | Refresh | Slowest visual on refresh | Its time |
|---|---|---|---|---|
| Summary | Not recorded | 0.24 s | Technology funds, 3Y return a year | 0.22 s |
| Market Overview | 1.06 s | 0.29 s | Share of funds that beat the index | 0.23 s |
| Sector Analysis | 0.43 s | 0.26 s | Funds in these sectors | 0.22 s |
| Fund Finder | 0.51 s | 0.29 s | What 100 invested became | 0.26 s |
| Risk | 0.53 s | 0.39 s | Equity funds that fell further | 0.35 s |
| Cost | 0.53 s | 0.36 s | Fund pairs compared, 3Y | 0.31 s |
| Advisor Shortlist | 0.40 s | 0.25 s | The risk limits removed most funds | 0.20 s |
| Fund Detail | 0.62 s | 0.40 s | Sharpe rank in its category | 0.36 s |
| Investor Demo | 0.60 s | 0.40 s | SIP growth, 2025 (synthetic) | 0.34 s |

## Old report

| Page | First load | Refresh | Slowest visual on refresh | Its time |
|---|---|---|---|---|
| Risk & Volatility | Not recorded | 37.95 s | Drawdown vs Return — Risk-Reward Analysis | 37.88 s |
| Executive Overview | 0.82 s | 0.50 s | Card | 0.44 s |
| Fund Performance | 0.70 s | 0.52 s | Rolling returns — Top 15 funds (1Y / 3Y / 5Y) | 0.44 s |
| Investor Analytics | 0.93 s | 0.61 s | Card | 0.56 s |

## What was slow

One scatter chart on the old Risk page, "Drawdown vs Return", took about 38 seconds on each of three
refreshes. Almost all of that was the DAX query (37.26 s), not the drawing.

The query lists every drawdown value in every asset class, using fields from two different tables. It
works out several measures for each pair, and does this twice because the chart also filters on them. This is
the likely cause: the chart was read, not changed and timed again.

The new Risk page plots one point per category, so its query is far smaller. No visual needed a fix.

## What made the file smaller

The new model loads month-end prices, where the old one loaded 9.7 million daily rows. It also has no
automatic date tables and no calculated columns.

## How it was measured

- Each page was refreshed three times with **Refresh visuals**. The tables show the middle result.
- A page is ready when its last visual finishes.
- First load is one reading, taken when the page was first opened. The page a report opens on has none,
  because it loads before recording can start.
- The computer has an Intel Core i3-1220P and 16 GB of memory. Other programs were open.

Every reading is in `performance_timings.csv`. To print these tables again:

```powershell
python scripts/analysis/powerbi_performance.py show
```

## Limits

- The two reports have different pages and visuals, so this does not compare the same page twice.
- Times come from one computer and change between runs. Power BI Service was not tested.
- The hover card and filter clicks were not timed.
