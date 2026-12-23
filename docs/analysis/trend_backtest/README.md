# Why the Prophet model is called trend exploration

**Finding:** Prophet does not predict NAV better than assuming the NAV stays where it is, so the project uses it to describe trends, not to forecast prices.

## Test

Each ETF was refit every quarter from June 2023, using only the data available on that date. The extended trend was then scored 30, 60 and 90 days later. This produced 321 scored outcomes across 11 ETFs.

| Horizon | Prophet error | No change | Trailing 1Y growth | 80% band actually held | Direction right | "Always up" right |
|---|---:|---:|---:|---:|---:|---:|
| 30 days | 4.73% | 3.38% | 3.16% | 29.2% | 56.6% | 61.9% |
| 60 days | 5.97% | 4.21% | 4.23% | 26.0% | 51.9% | 53.8% |
| 90 days | 7.77% | 5.80% | 5.49% | 33.7% | 51.9% | 63.5% |

Error is mean absolute percentage error.

## What this means

- **Accuracy:** Prophet's error was higher than both simple baselines at every horizon.
- **Uncertainty:** its 80% band held only 26% to 34% of the time, so the model was far too confident. Prophet draws the band from random samples, so the script uses a fixed seed to make reruns match.
- **Direction:** it was never better than assuming prices always rise.

## What changed

The app page is now **Trend Explorer**. It shows the fitted trend, its direction, and how far the NAV sits from it. The extended line is labelled a scenario, and this backtest appears on the page.

## Reproduce

```bash
python scripts/ml/backtest_nav_trend.py
```

Outputs: [`results.csv`](results.csv), [`summary.json`](summary.json). Backtest figures are also recorded in [`docs/metrics.json`](../../metrics.json).
