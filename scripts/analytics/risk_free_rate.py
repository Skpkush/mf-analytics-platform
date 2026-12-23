"""
================================================================
Analytics: Dated risk-free rate (Task 2.4)
================================================================
Gives the risk-free rate in force on any date, from the RBI repo rate
changes in data/reference/risk_free_rate.csv. A person enters that file
from RBI press releases.

Rates are decimals per year, so 0.065 means 6.5%.
================================================================
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RATE_FILE = PROJECT_ROOT / "data" / "reference" / "risk_free_rate.csv"
COLUMNS = ["effective_date", "annual_rate", "source_url"]
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y")  # Excel in India saves dates in the second form.
MAX_RATE = 0.20  # A higher value was almost certainly typed as a percent.

logger = logging.getLogger("risk_free_rate")


def _parse_dates(text: pd.Series) -> pd.Series:
    """Read dates written in one of DATE_FORMATS.

    Args:
        text: Dates as text.

    Returns:
        Dates, with NaT where no format fits.
    """
    dates = pd.to_datetime(text, format=DATE_FORMATS[0], errors="coerce")
    for date_format in DATE_FORMATS[1:]:
        dates = dates.fillna(pd.to_datetime(text, format=date_format, errors="coerce"))
    return dates


def load_rates(rate_file: Path = RATE_FILE) -> pd.DataFrame:
    """Load and check the rate changes.

    Args:
        rate_file: CSV with the columns in COLUMNS.

    Returns:
        One row per rate change, oldest first.

    Raises:
        OSError: If the file can't be read.
        ValueError: If the file is empty or a row is not usable.
    """
    try:
        raw = pd.read_csv(rate_file, dtype=str).dropna(how="all")
    except OSError:
        logger.exception("Could not read %s", rate_file)
        raise
    missing = [name for name in COLUMNS if name not in raw.columns]
    if missing:
        raise ValueError(f"{rate_file.name} has no column named {', '.join(missing)}.")
    if raw.empty:
        raise ValueError(f"{rate_file.name} has no rates yet. Add them from RBI's website.")

    rates = pd.DataFrame({
        "effective_date": _parse_dates(raw["effective_date"].str.strip()),
        "annual_rate": pd.to_numeric(raw["annual_rate"], errors="coerce"),
        "source_url": raw["source_url"].str.strip(),
    })
    linked = rates["source_url"].str.match(r"https?://\S+", na=False)
    problems = {
        "the date is not YYYY-MM-DD or DD-MM-YYYY": rates["effective_date"].isna(),
        "the rate must be a decimal such as 0.065, not 6.5": ~rates["annual_rate"].between(
            0, MAX_RATE, inclusive="right"
        ),
        "source_url needs a web link": ~linked,
        "the date must be later than the row above": rates["effective_date"].diff()
        <= pd.Timedelta(0),
    }
    for message, failed in problems.items():
        if failed.any():
            lines = ", ".join(str(index + 2) for index in rates.index[failed])
            raise ValueError(f"{rate_file.name}, line {lines}: {message}.")
    return rates.reset_index(drop=True)


def rate_on(dates: pd.Series, rates: pd.DataFrame) -> pd.Series:
    """Pick the rate in force on each date.

    Args:
        dates: Dates to look up, in any order.
        rates: Output of `load_rates`.

    Returns:
        Annual rates as decimals, with the same index as `dates`.

    Raises:
        ValueError: If a date is missing or earlier than the first rate.
    """
    if dates.isna().any():
        raise ValueError("Can't pick a rate for a missing date.")
    first = rates["effective_date"].iloc[0]
    if (dates < first).any():
        raise ValueError(
            f"No rate for {dates.min().date()}: the first rate starts on {first.date()}."
        )
    position = rates["effective_date"].searchsorted(dates, side="right") - 1
    return pd.Series(rates["annual_rate"].to_numpy()[position], index=dates.index, name="rate")
