"""
================================================================
Analysis: Compare dbt's tables with the Python pipeline (Task 5.1)
================================================================
dbt may only replace the Python scripts once its results are the same. This
compares every row both ways, so a missing, extra or changed row is counted.

Run `dbt build` first. Nothing is written except to the screen.

Usage:
    python -m scripts.analysis.check_dbt_parity
================================================================
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import duckdb

from scripts.analytics.fund_metrics import latest_file

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DBT_DIR = PROJECT_ROOT / "dbt"
DATABASE = PROJECT_ROOT / "data" / "dbt" / "mf_analytics.duckdb"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"
GARBLED_APOSTROPHE = "\u00e2\u0080\u0099"

logger = logging.getLogger("check_dbt_parity")


@dataclass(frozen=True)
class Comparison:
    """Two queries that must return the same rows."""

    name: str
    expected: str
    actual: str


@dataclass(frozen=True)
class Outcome:
    """Row counts of one comparison."""

    name: str
    expected_rows: int
    actual_rows: int
    only_expected: int
    only_actual: int

    @property
    def matches(self) -> bool:
        """Say whether both sides hold the same rows, and at least one."""
        return self.expected_rows > 0 and self.only_expected == self.only_actual == 0


def compare(connection: duckdb.DuckDBPyConnection, check: Comparison) -> Outcome:
    """Count the rows that only one side has. Repeated rows count too.

    Args:
        connection: Open database.
        check: The two queries.

    Returns:
        The counts.
    """
    def count(query: str) -> int:
        return connection.sql(f"SELECT COUNT(*) FROM ({query})").fetchall()[0][0]

    return Outcome(
        check.name,
        count(check.expected),
        count(check.actual),
        count(f"({check.expected}) EXCEPT ALL ({check.actual})"),
        count(f"({check.actual}) EXCEPT ALL ({check.expected})"),
    )


def staging_checks() -> list[Comparison]:
    """Compare the staging models and seeds with the files Python uses.

    Returns:
        One comparison per model or seed.
    """
    def newest(folder: Path, pattern: str) -> str:
        return f"'{latest_file(folder, pattern).as_posix()}'"

    history = newest(RAW_DIR, "amfi_nav_history_*.parquet")
    schemes = newest(PROCESSED_DIR, "nav_amfi_clean_*.parquet")
    prices = newest(PROCESSED_DIR, "nav_yahoo_clean_*.parquet")
    trades = newest(PROCESSED_DIR, "transactions_clean_*.parquet")
    decisions = (REFERENCE_DIR / "nav_break_decisions.csv").as_posix()
    rates = (REFERENCE_DIR / "risk_free_rate.csv").as_posix()
    return [
        Comparison(
            "stg_amfi__nav_history",
            f"SELECT scheme_code, scheme_name, scheme_type, date::DATE, nav FROM {history}",
            "SELECT scheme_code, scheme_name, amc, nav_date, nav "
            "FROM staging.stg_amfi__nav_history",
        ),
        Comparison(
            "stg_amfi__schemes",
            f"SELECT ticker, name, amc, REPLACE(category, '{GARBLED_APOSTROPHE}', ''''), "
            f"date::DATE, nav FROM {schemes}",
            "SELECT scheme_code, scheme_name, amc, amfi_category, nav_date, nav "
            "FROM staging.stg_amfi__schemes",
        ),
        Comparison(
            "stg_yahoo__prices",
            f"SELECT ticker, name, source, date::DATE, nav FROM {prices}",
            "SELECT ticker, fund_name, source, price_date, price FROM staging.stg_yahoo__prices",
        ),
        Comparison(
            "stg_demo__transactions",
            "SELECT investor_id, scheme_code, transaction_date, transaction_type, amount, units, "
            f"nav_at_transaction FROM {trades}",
            "SELECT investor_id, scheme_code, transacted_at, transaction_type, amount, units, "
            "nav_at_transaction FROM staging.stg_demo__transactions",
        ),
        Comparison(
            "nav_break_decisions",
            f"SELECT row_id, decision FROM read_csv('{decisions}', all_varchar = true)",
            "SELECT row_id, decision FROM reference.nav_break_decisions",
        ),
        Comparison(
            "risk_free_rate",
            "SELECT effective_date, annual_rate::DOUBLE "
            f"FROM read_csv('{rates}', all_varchar = true)",
            "SELECT effective_date, annual_rate FROM reference.risk_free_rate",
        ),
    ]


def main() -> None:
    """Run every comparison and stop with an error if one differs."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    if not DATABASE.exists():
        logger.error("%s does not exist. Run dbt build first.", DATABASE)
        raise SystemExit(1)
    os.chdir(DBT_DIR)  # dbt's views hold paths that start from its own folder.
    failed = 0
    with duckdb.connect(str(DATABASE), read_only=True) as connection:
        for check in staging_checks():
            result = compare(connection, check)
            failed += not result.matches
            logger.log(
                logging.INFO if result.matches else logging.ERROR,
                "%-24s python %9s | dbt %9s | only python %s | only dbt %s",
                result.name, f"{result.expected_rows:,}", f"{result.actual_rows:,}",
                f"{result.only_expected:,}", f"{result.only_actual:,}",
            )
    if failed:
        logger.error("%s comparisons differ", failed)
        raise SystemExit(1)
    logger.info("Every table matches")


if __name__ == "__main__":
    main()
