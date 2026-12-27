"""
================================================================
Offline data layer
================================================================
Serves the same shapes as utils/db.py from files committed to the
repo, so the app still works when the hosted database is down.

Rebuild with:  dbt build and dbt run-operation publish (see README.md)
               python scripts/etl/build_app_snapshot.py  (daily prices)
================================================================
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MARTS = PROJECT_ROOT / "data" / "marts"
NAV_FILE = PROJECT_ROOT / "data" / "app" / "nav_series.parquet"
MANIFEST_FILE = PROJECT_ROOT / "docs" / "metrics.json"
SHORTLIST_DIR = PROJECT_ROOT / "docs" / "analysis" / "moderate_risk"
MIN_HISTORY_ROWS = 200
AMFI_SOURCE = "amfi"
METRIC_DECIMALS = 4
# Column name in the marts -> name used by the database views and the pages.
METRIC_NAMES = {
    "volatility_1y": "std_dev_1y", "max_drawdown_3y": "max_drawdown", "sharpe": "sharpe_ratio",
    "sortino": "sortino_ratio", "treynor": "treynor_ratio",
}
PERCENT_COLUMNS = [
    "return_1y", "cagr_1y", "return_3y", "cagr_3y", "return_5y", "cagr_5y",
    "std_dev_1y", "max_drawdown", "alpha", "treynor_ratio",
]
RATIO_COLUMNS = ["sharpe_ratio", "sortino_ratio", "beta"]
# The pages and the CSV downloads show only these columns.
PERFORMANCE_COLUMNS = [
    "scheme_code", "fund_name", "base_fund_name", "source", "is_benchmark", "amc_name",
    "amc_short_name", "asset_class", "sub_category", "as_of_date", "return_1y", "cagr_1y",
    "return_3y", "cagr_3y", "return_5y", "cagr_5y", "std_dev_1y", "max_drawdown",
    "sharpe_ratio", "sortino_ratio", "treynor_ratio", "alpha", "beta", "risk_tier",
]
DIRECTORY_COLUMNS = [
    "scheme_code", "fund_name", "base_fund_name", "plan_type", "option_type", "source",
    "is_benchmark", "amc", "asset_class", "sub_category", "latest_nav", "latest_nav_date",
    "n_obs",
]
SHORTLIST_NAMES = {
    "fund_name": "scheme_name", "amc_name": "amc", "cagr_756d": "cagr",
    "volatility_756d": "volatility", "max_drawdown_756d": "max_drawdown", "beta_756d": "beta",
    "sortino_756d": "sortino",
}


def manifest() -> dict[str, object]:
    """Load the numbers of record from docs/metrics.json."""
    return json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))


def _mart(name: str) -> pd.DataFrame:
    """Read one table from data/marts."""
    return pd.read_parquet(MARTS / f"{name}.parquet")


def fund_performance() -> pd.DataFrame:
    """Return metrics and risk tier for the 16 tickers.

    The marts store decimals. The database views and the app's tables use
    percentages, so this converts them.
    """
    funds = _mart("dim_fund")
    tickers = funds[funds["source"] != AMFI_SOURCE]
    out = tickers.merge(_mart("fct_fund_metrics"), on="fund_key", validate="one_to_one")
    out = out.rename(columns=METRIC_NAMES)
    out[PERCENT_COLUMNS] = (out[PERCENT_COLUMNS] * 100).round(METRIC_DECIMALS)
    out[RATIO_COLUMNS] = out[RATIO_COLUMNS].round(METRIC_DECIMALS)
    out["as_of_date"] = pd.to_datetime(out["as_of_date_key"].astype(str)).dt.date
    return out.sort_values("fund_name").reset_index(drop=True)[PERFORMANCE_COLUMNS]


def fund_directory() -> pd.DataFrame:
    """Return every listed scheme and ticker, with its latest NAV."""
    latest = _mart("fct_fund_metrics")[["fund_key", "latest_nav", "latest_nav_date"]]
    out = _mart("dim_fund").merge(latest, on="fund_key", validate="one_to_one")
    out["amc"] = out["amc_short_name"]
    out["latest_nav_date"] = out["latest_nav_date"].dt.date
    daily = pd.read_parquet(NAV_FILE, columns=["ticker"])["ticker"].value_counts()
    out["n_obs"] = out["scheme_code"].map(daily).fillna(1).astype(int)
    return out[DIRECTORY_COLUMNS]


def nav_history(scheme_code: str) -> pd.DataFrame:
    """Return daily NAV for one ticker.

    Args:
        scheme_code: Ticker code.

    Returns:
        Frame with date and nav columns, empty for a snapshot-only scheme.
    """
    df = pd.read_parquet(NAV_FILE, columns=["ticker", "date", "nav"])
    df = df[df["ticker"] == scheme_code].sort_values("date")
    return df[["date", "nav"]].reset_index(drop=True)


def funds_with_history() -> pd.DataFrame:
    """Return tickers with enough history for time-series pages."""
    df = pd.read_parquet(NAV_FILE, columns=["ticker", "name"])
    grouped = df.groupby(["ticker", "name"]).size().reset_index(name="n_obs")
    grouped = grouped[grouped["n_obs"] >= MIN_HISTORY_ROWS]
    grouped = grouped.rename(columns={"ticker": "scheme_code", "name": "fund_name"})
    return grouped.sort_values("fund_name").reset_index(drop=True)


def price_matrix(scheme_codes: tuple[str, ...]) -> pd.DataFrame:
    """Return a wide NAV frame aligned on common dates.

    Args:
        scheme_codes: Tickers to include.

    Returns:
        Dates-by-ticker NAV frame.
    """
    if not scheme_codes:
        return pd.DataFrame()
    df = pd.read_parquet(NAV_FILE, columns=["ticker", "date", "nav"])
    df = df[df["ticker"].isin(scheme_codes)]
    return df.pivot(index="date", columns="ticker", values="nav").astype(float).dropna()


def shortlist() -> pd.DataFrame:
    """Return the five shortlisted funds. Returns and falls are decimals."""
    funds = _mart("dim_fund")[["fund_key", "scheme_code", "fund_name", "amc_name"]]
    out = _mart("fct_shortlist").merge(funds, on="fund_key", validate="one_to_one")
    return out.rename(columns=SHORTLIST_NAMES).sort_values("rank").reset_index(drop=True)


def shortlist_summary() -> dict[str, object]:
    """Return the shortlist funnel, backtest and sensitivity results."""
    return json.loads((SHORTLIST_DIR / "summary.json").read_text(encoding="utf-8"))


def stress_test() -> dict[str, dict[str, float]]:
    """Return the results of the harder tests of the shortlist."""
    return json.loads((SHORTLIST_DIR / "stress_test.json").read_text(encoding="utf-8"))
