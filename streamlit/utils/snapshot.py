"""
================================================================
Offline data layer
================================================================
Serves the same shapes as utils/db.py from files committed to the
repo, so the app still works when the hosted database is down.

Rebuild with:  python scripts/etl/build_app_snapshot.py
================================================================
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_DATA = PROJECT_ROOT / "data" / "app"
NAV_FILE = APP_DATA / "nav_series.parquet"
MANIFEST_FILE = PROJECT_ROOT / "docs" / "metrics.json"
SHORTLIST_DIR = PROJECT_ROOT / "docs" / "analysis" / "moderate_risk"
MIN_HISTORY_ROWS = 200


def manifest() -> dict[str, object]:
    """Load the numbers of record from docs/metrics.json."""
    return json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))


def fund_performance() -> pd.DataFrame:
    """Return metrics and risk tier for the 16 tickers."""
    return pd.read_parquet(APP_DATA / "fund_performance.parquet")


def fund_directory() -> pd.DataFrame:
    """Return every listed scheme and ticker."""
    return pd.read_parquet(APP_DATA / "fund_directory.parquet")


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
    return pd.read_csv(SHORTLIST_DIR / "shortlist.csv", dtype={"scheme_code": str})


def shortlist_summary() -> dict[str, object]:
    """Return the shortlist funnel, backtest and sensitivity results."""
    return json.loads((SHORTLIST_DIR / "summary.json").read_text(encoding="utf-8"))
