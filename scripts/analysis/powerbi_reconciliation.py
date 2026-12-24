"""Compare every card in the Power BI report with a separate SQL calculation.

A person reads each card in Power BI Desktop and types it into the
`powerbi_value` column. Values already typed are kept when the file is rebuilt.

Input:  tests/reconciliation/powerbi_checks.sql, data/marts/*.parquet
Output: docs/powerbi/reconciliation.csv

Usage:
    python scripts/analysis/powerbi_reconciliation.py          # build the file
    python scripts/analysis/powerbi_reconciliation.py --check  # compare the values
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
QUERY_FILE = PROJECT_ROOT / "tests" / "reconciliation" / "powerbi_checks.sql"
OUTPUT_FILE = PROJECT_ROOT / "docs" / "powerbi" / "reconciliation.csv"

KEYS = ["page", "choice", "card"]
COLUMNS = [*KEYS, "sql_value", "powerbi_value"]
BLANK = "blank"  # What to type when a card shows nothing.
BLANK_WORDS = {BLANK, "(blank)", "--"}
PERCENT_DECIMALS = {"percent0": 0, "percent1": 1, "percent2": 2}
FLOAT_NOISE = 1e-6
# Excel only shows the rupee sign correctly when the file starts with this marker.
ENCODING = "utf-8-sig"

logger = logging.getLogger(__name__)


def run_sql() -> pd.DataFrame:
    """Return one row per card and slicer choice, worked out from the marts."""
    query = QUERY_FILE.read_text(encoding="utf-8")
    with duckdb.connect() as connection:
        connection.execute(f"SET file_search_path = '{PROJECT_ROOT.as_posix()}'")
        return connection.execute(query).df()


def display(shown: str, value: float, label: str | None) -> str:
    """Write a SQL value the way the card shows it.

    Args:
        shown: The display type from the SQL, such as "percent1".
        value: The number, with returns as decimals.
        label: The text, for a card that shows text.

    Returns:
        The text a reader would see, or "blank".
    """
    if shown == "text":
        return BLANK if pd.isna(label) else str(label)
    if pd.isna(value):
        return BLANK
    if shown in PERCENT_DECIMALS:
        return f"{value * 100:.{PERCENT_DECIMALS[shown]}f}%"
    return f"{value:,.0f}"


def matches(typed: str, shown: str, value: float, label: str | None) -> bool:
    """Say whether a typed card value equals the SQL value, allowing for rounding.

    Args:
        typed: What the person read from the card.
        shown: The display type from the SQL.
        value: The number, with returns as decimals.
        label: The text, for a card that shows text.

    Returns:
        True when the two agree at the number of decimals the card shows.
    """
    text = " ".join(typed.lower().split())
    expected = display(shown, value, label)
    if expected == BLANK or text in BLANK_WORDS:
        return expected == BLANK and text in BLANK_WORDS
    if shown == "text":
        return text == expected.lower()
    if shown in PERCENT_DECIMALS and not text.endswith("%"):
        return False
    try:
        number = float(text.replace("₹", "").replace(",", "").rstrip("%"))
    except ValueError:
        return False
    decimals = PERCENT_DECIMALS.get(shown, 0)
    exact = value * 100 if shown in PERCENT_DECIMALS else value
    return abs(number - exact) <= 0.5 * 10**-decimals + FLOAT_NOISE


def read_typed() -> pd.DataFrame:
    """Return the keys and typed values from the file, or an empty table."""
    if not OUTPUT_FILE.exists():
        return pd.DataFrame(columns=[*KEYS, "powerbi_value"], dtype=str)
    saved = pd.read_csv(OUTPUT_FILE, dtype=str, keep_default_na=False, encoding=ENCODING)
    return saved[[*KEYS, "powerbi_value"]]


def build() -> pd.DataFrame:
    """Write the file with fresh SQL values, keeping what was already typed."""
    rows = run_sql()
    rows["sql_value"] = [
        display(row.shown, row.value, row.label) for row in rows.itertuples(index=False)
    ]
    rows = rows.merge(read_typed(), on=KEYS, how="left", validate="one_to_one")
    rows["powerbi_value"] = rows["powerbi_value"].fillna("")
    rows[COLUMNS].to_csv(OUTPUT_FILE, index=False, encoding=ENCODING, lineterminator="\n")
    return rows[COLUMNS]


def check() -> pd.DataFrame:
    """Compare the typed values with fresh SQL values.

    Returns:
        One row per card, with `result` as "match", "MISMATCH" or "not filled in".
    """
    rows = run_sql().merge(read_typed(), on=KEYS, how="left", validate="one_to_one")
    typed = rows["powerbi_value"].fillna("").str.strip()
    rows["powerbi_value"] = typed
    rows["result"] = [
        "not filled in"
        if not text
        else "match"
        if matches(text, row.shown, row.value, row.label)
        else "MISMATCH"
        for text, row in zip(typed, rows.itertuples(index=False), strict=True)
    ]
    return rows


def main() -> int:
    """Build the file, or compare it. Returns 0 only when nothing is wrong."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Compare Power BI cards with SQL.")
    parser.add_argument("--check", action="store_true", help="compare the typed values")
    if not parser.parse_args().check:
        logger.info("Wrote %d rows to %s", len(build()), OUTPUT_FILE.relative_to(PROJECT_ROOT))
        return 0

    rows = check()
    for row in rows[rows["result"] == "MISMATCH"].itertuples(index=False):
        logger.info(
            "MISMATCH: %s | %s | %s: Power BI shows %s, SQL gives %s",
            row.page,
            row.choice,
            row.card,
            row.powerbi_value,
            display(row.shown, row.value, row.label),
        )
    counts = rows["result"].value_counts()
    logger.info(
        "%d of %d match, %d do not match, %d not filled in",
        counts.get("match", 0),
        len(rows),
        counts.get("MISMATCH", 0),
        counts.get("not filled in", 0),
    )
    return 0 if counts.get("match", 0) == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
