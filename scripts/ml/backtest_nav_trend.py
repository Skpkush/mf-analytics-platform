"""
================================================================
ML: Walk-forward backtest of the Prophet NAV trend
================================================================
Tests whether Prophet's extended trend would have been a useful
prediction. For each ETF it refits at regular origins, using only
data up to that date, and scores the result 30 / 60 / 90 days later
against two simple baselines:

    no_change : NAV stays at its last value.
    drift     : NAV keeps growing at its trailing 1Y rate.

The result decides how the model is described. It is presented as
trend exploration because it does not beat the no-change baseline.

Usage:
    python scripts/ml/backtest_nav_trend.py
================================================================
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.ml.nav_trend import DEFAULT_INTERVAL_WIDTH, TREND_HORIZONS, explore_trend  # noqa: E402

NAV_FILE = PROJECT_ROOT / "data" / "app" / "nav_series.parquet"  # Bad ticks removed.
OUTPUT_DIR = PROJECT_ROOT / "docs" / "analysis" / "trend_backtest"

ETF_SOURCE = "yahoo_etf"
MIN_TRAIN_DAYS = 504  # Two years of trading days before the first origin.
ORIGIN_STEP_DAYS = 63  # One quarter of trading days between refits.
DRIFT_LOOKBACK_DAYS = 365
DAYS_PER_YEAR = 365.25
RANDOM_SEED = 42  # Prophet samples its band at random, so a fixed seed keeps it repeatable.

logger = logging.getLogger("backtest_nav_trend")


def load_etf_series() -> dict[str, pd.Series]:
    """Load the daily NAV series of each ETF.

    Returns:
        Mapping of ticker to NAV series indexed by date.
    """
    df = pd.read_parquet(NAV_FILE, columns=["ticker", "date", "nav", "source"])
    df = df[df["source"] == ETF_SOURCE]
    return {
        ticker: grp.set_index("date")["nav"].sort_index().rename(ticker)
        for ticker, grp in df.groupby("ticker")
    }


def actual_at(series: pd.Series, date: pd.Timestamp) -> float | None:
    """Return the last NAV on or before `date`, if `date` is inside the series.

    Args:
        series: Full NAV series.
        date: Target date.

    Returns:
        NAV at the target date, or None if it is beyond the data.
    """
    if date > series.index.max():
        return None
    return float(series.loc[:date].iloc[-1])


def drift_baseline(train: pd.Series, days: int) -> float:
    """Extend the trailing 1Y growth rate from the last NAV.

    Args:
        train: NAV history up to the origin.
        days: Calendar days ahead.

    Returns:
        Baseline NAV `days` after the origin.
    """
    start_date = train.index.max() - pd.Timedelta(days=DRIFT_LOOKBACK_DAYS)
    start = float(train.loc[:start_date].iloc[-1])
    growth = float(train.iloc[-1]) / start
    return float(train.iloc[-1]) * growth ** (days / DRIFT_LOOKBACK_DAYS)


def backtest_fund(series: pd.Series) -> list[dict[str, object]]:
    """Score one fund at every origin and horizon.

    Args:
        series: Full NAV series.

    Returns:
        One record per origin and horizon.
    """
    np.random.seed(RANDOM_SEED)
    rows: list[dict[str, object]] = []
    for pos in range(MIN_TRAIN_DAYS, len(series), ORIGIN_STEP_DAYS):
        train = series.iloc[: pos + 1]
        origin = train.index.max()
        if origin + pd.Timedelta(days=min(TREND_HORIZONS)) > series.index.max():
            break
        result = explore_trend(train)
        last = float(train.iloc[-1])
        for days in TREND_HORIZONS:
            actual = actual_at(series, origin + pd.Timedelta(days=days))
            if actual is None:
                continue
            point = result.at_horizon(days)
            rows.append({
                "ticker": series.name,
                "origin": origin.date().isoformat(),
                "horizon": days,
                "actual": actual,
                "last": last,
                "prophet": point["yhat"],
                "drift": drift_baseline(train, days),
                "lower": point["yhat_lower"],
                "upper": point["yhat_upper"],
            })
    return rows


def summarise(results: pd.DataFrame) -> dict[str, object]:
    """Compare Prophet with the baselines at each horizon.

    Args:
        results: Output rows from `backtest_fund`.

    Returns:
        Error, direction and band coverage per horizon, in percent.
    """
    frame = results.copy()
    for model, col in (("prophet", "prophet"), ("no_change", "last"), ("drift", "drift")):
        frame[f"ape_{model}"] = (frame[col] / frame["actual"] - 1).abs() * 100
    went_up = frame["actual"] > frame["last"]
    frame["direction_hit"] = (frame["prophet"] > frame["last"]) == went_up
    frame["went_up"] = went_up
    frame["in_band"] = frame["actual"].between(frame["lower"], frame["upper"])

    out: dict[str, object] = {}
    for days, grp in frame.groupby("horizon"):
        out[f"{days}d"] = {
            "n": int(len(grp)),
            "mape_prophet": round(float(grp["ape_prophet"].mean()), 2),
            "mape_no_change": round(float(grp["ape_no_change"].mean()), 2),
            "mape_drift": round(float(grp["ape_drift"].mean()), 2),
            "direction_hit_pct": round(float(grp["direction_hit"].mean()) * 100, 1),
            "always_up_hit_pct": round(float(grp["went_up"].mean()) * 100, 1),
            "band_coverage_pct": round(float(grp["in_band"].mean()) * 100, 1),
        }
    return out


def main() -> None:
    """Run the backtest across all ETFs and write the output files."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
    logging.getLogger("nav_trend").setLevel(logging.WARNING)
    try:
        funds = load_etf_series()
    except (OSError, KeyError) as exc:
        logger.error("Could not load NAV data: %s", exc)
        raise SystemExit(1) from exc

    rows: list[dict[str, object]] = []
    for ticker, series in funds.items():
        if len(series) <= MIN_TRAIN_DAYS:
            logger.info("%s: skipped, only %s rows", ticker, len(series))
            continue
        fund_rows = backtest_fund(series)
        rows.extend(fund_rows)
        logger.info("%s: %s scored points", ticker, len(fund_rows))

    results = pd.DataFrame(rows)
    summary = {
        "funds": int(results["ticker"].nunique()),
        "origins": int(results["origin"].nunique()),
        "scored_points": int(len(results)),
        "nominal_band_pct": int(DEFAULT_INTERVAL_WIDTH * 100),
        "first_origin": str(results["origin"].min()),
        "last_origin": str(results["origin"].max()),
        "horizons": summarise(results),
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results.round(4).to_csv(OUTPUT_DIR / "results.csv", index=False)
    (OUTPUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info("Summary: %s", json.dumps(summary, indent=2))


if __name__ == "__main__":
    np.seterr(invalid="ignore")
    main()
