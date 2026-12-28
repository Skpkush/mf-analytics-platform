"""
================================================================
Analysis: Compare dbt's tables with the Python pipeline (Task 5.1)
================================================================
dbt may only replace the Python scripts once its results are the same. This
compares every row both ways, so a missing, extra or changed row is counted.
Copied values must be identical. Calculated values may differ by rounding only.

dbt makes data/marts and nav_adjusted.parquet, so neither is used as the Python side.
Adjusted NAVs and final tables are calculated again from the raw files. With
--published, dbt's tables are compared with the files in data/marts instead, which
shows whether the published files are up to date.

Run `dbt build` first. Nothing is written except to the screen and a temporary folder.

Usage:
    python -m scripts.analysis.check_dbt_parity
    python -m scripts.analysis.check_dbt_parity --published
================================================================
"""

from __future__ import annotations

import argparse
import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from scripts.analysis.profile_nav_breaks import load_history
from scripts.analytics.fund_metrics import daily_returns, latest_file, load_benchmark
from scripts.etl.build_marts import build_all, combine_navs
from scripts.transformation.adjust_nav import adjust, drop_bad_ticks, load_decisions

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DBT_DIR = PROJECT_ROOT / "dbt"
DATABASE = PROJECT_ROOT / "data" / "dbt" / "mf_analytics.duckdb"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"
MARTS_DIR = PROJECT_ROOT / "data" / "marts"
ROUNDING = 1e-12  # Largest difference, relative for values above 1, that is only rounding.
METRICS = (
    "return_1y", "cagr_1y", "return_3y", "cagr_3y", "return_5y", "cagr_5y", "volatility_1y",
    "sharpe", "sortino", "beta", "alpha", "max_drawdown_1y", "max_drawdown_3y", "treynor",
)
MART_KEYS = {
    "dim_date": ("date_key",),
    "dim_fund": ("fund_key",),
    "dim_investor_demo": ("investor_key",),
    "fct_fund_metrics": ("fund_key",),
    "fct_fund_year": ("fund_key", "year"),
    "fct_holdings_demo": ("investor_key", "fund_key"),
    "fct_market_months": ("fund_key",),
    "fct_nav_monthly": ("fund_key", "date_key"),
    "fct_plan_gap": ("fund_key",),
    "fct_shortlist": ("fund_key",),
    "fct_shortlist_steps": ("step_order",),
    "fct_transactions_demo": ("transaction_key",),
    "fct_walk_forward": ("window_start", "approach_order"),
}
GARBLED_APOSTROPHE = "\u00e2\u0080\u0099"

logger = logging.getLogger("check_dbt_parity")


@dataclass(frozen=True)
class Comparison:
    """Two queries that must return the same rows.

    `close` names calculated columns, which may differ by ROUNDING. The rows are
    then matched on `keys`, and every other column must still be identical.
    """

    name: str
    expected: str
    actual: str
    keys: tuple[str, ...] = ()
    close: tuple[str, ...] = ()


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

    def only_in(left: str, right: str) -> int:
        if not check.close:
            return count(f"({left}) EXCEPT ALL ({right})")
        columns = connection.sql(f"SELECT * FROM ({left}) LIMIT 0").columns
        same = [
            f"(l.{name} IS NOT DISTINCT FROM r.{name} OR COALESCE(ABS(l.{name} - r.{name}) "
            f"<= {ROUNDING} * GREATEST(1, ABS(l.{name})), FALSE))"
            if name in check.close else f"l.{name} IS NOT DISTINCT FROM r.{name}"
            for name in columns if name not in check.keys
        ]
        matched = " AND ".join(f"l.{name} = r.{name}" for name in check.keys)
        return count(
            f"SELECT 1 FROM ({left}) AS l LEFT JOIN ({right}) AS r ON {matched} "
            f"WHERE r.{check.keys[0]} IS NULL OR NOT ({' AND '.join(same)})"
        )

    return Outcome(
        check.name,
        count(check.expected),
        count(check.actual),
        only_in(check.expected, check.actual),
        only_in(check.actual, check.expected),
    )


def staging_checks() -> list[Comparison]:
    """Compare the staging models and seeds with the files Python uses.

    Returns:
        One comparison per model or seed.
    """
    def newest(folder: Path, pattern: str) -> str:
        return f"'{latest_file(folder, pattern).as_posix()}'"

    schemes = newest(PROCESSED_DIR, "nav_amfi_clean_*.parquet")
    prices = newest(PROCESSED_DIR, "nav_yahoo_clean_*.parquet")
    trades = newest(PROCESSED_DIR, "transactions_clean_*.parquet")
    decisions = (REFERENCE_DIR / "nav_break_decisions.csv").as_posix()
    rates = (REFERENCE_DIR / "risk_free_rate.csv").as_posix()
    return [
        Comparison(
            "stg_amfi__nav_history",
            "SELECT scheme_code, scheme_name, scheme_type, date::DATE, nav FROM python_history",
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


def python_returns(adjusted: pd.DataFrame, yahoo: pd.DataFrame) -> pd.DataFrame:
    """Calculate daily returns with fund_metrics.py, for every fund.

    Args:
        adjusted: Output of `adjust_nav.adjust`.
        yahoo: Clean Yahoo prices.

    Returns:
        scheme_code, nav_date, daily_return and follows_trading_day, one row per NAV
        on a trading day.
    """
    calendar = load_benchmark().index
    navs = combine_navs(adjusted, drop_bad_ticks(yahoo))
    navs = navs[navs["nav_adj"].notna() & navs["date"].isin(calendar)]
    panel = navs.pivot(index="date", columns="scheme_code", values="nav_adj").reindex(calendar)
    returns = daily_returns(panel).to_numpy()
    follows = panel.shift().notna().to_numpy()
    rows, columns = panel.notna().to_numpy().nonzero()
    return pd.DataFrame({
        "scheme_code": panel.columns.to_numpy()[columns],
        "nav_date": panel.index.to_numpy()[rows],
        "daily_return": returns[rows, columns],
        "follows_trading_day": follows[rows, columns],
    })


def adjustment_checks(
    connection: duckdb.DuckDBPyConnection, adjusted: pd.DataFrame, trail: pd.DataFrame
) -> list[Comparison]:
    """Compare the split fixes and daily returns with the Python results.

    Args:
        connection: Open database. The Python results are added as views.
        adjusted: First output of `adjust_nav.adjust`.
        trail: Second output of `adjust_nav.adjust`.

    Returns:
        One comparison per model.
    """
    yahoo = pd.read_parquet(latest_file(PROCESSED_DIR, "nav_yahoo_clean_*.parquet"))
    connection.register("python_returns", python_returns(adjusted, yahoo))
    connection.register("python_adjusted", adjusted)
    connection.register("python_trail", trail)
    return [
        Comparison(
            "int_nav_breaks",
            "SELECT row_id, action, ratio, "
            "CASE WHEN NOT ISNAN(split_factor) THEN split_factor END AS split_factor "
            "FROM python_trail WHERE action NOT LIKE 'bad_tick%'",
            "SELECT scheme_code || '_' || STRFTIME(nav_date, '%Y%m%d') AS row_id, action, ratio, "
            "split_factor FROM intermediate.int_nav_breaks",
            keys=("row_id",),
            close=("ratio", "split_factor"),
        ),
        Comparison(
            "int_nav_adjusted",
            "SELECT scheme_code, date::DATE AS nav_date, nav_raw, "
            "CASE WHEN NOT ISNAN(nav_adj) THEN nav_adj END AS nav_adj, adjustment_factor, "
            "quality_flag FROM python_adjusted",
            "SELECT scheme_code, nav_date, nav_raw, nav_adj, adjustment_factor, quality_flag "
            "FROM intermediate.int_nav_adjusted",
            keys=("scheme_code", "nav_date"),
            close=("nav_adj", "adjustment_factor"),
        ),
        Comparison(
            "int_daily_returns",
            "SELECT scheme_code, nav_date::DATE AS nav_date, "
            "CASE WHEN NOT ISNAN(daily_return) THEN daily_return END AS daily_return, "
            "follows_trading_day FROM python_returns",
            "SELECT scheme_code, nav_date, daily_return, follows_trading_day "
            "FROM intermediate.int_daily_returns",
            keys=("scheme_code", "nav_date"),
            close=("daily_return",),
        ),
    ]


def mart_checks(connection: duckdb.DuckDBPyConnection, folder: Path) -> list[Comparison]:
    """Compare the 13 final tables, and their column names, order and types.

    Args:
        connection: Open database.
        folder: Folder with one parquet file per table, built by Python.

    Returns:
        One comparison per table, and one for all the columns together.
    """
    checks, expected_columns, actual_columns = [], [], []
    for name, keys in MART_KEYS.items():
        expected = f"SELECT * FROM '{(folder / name).as_posix()}.parquet'"
        actual = f"SELECT * FROM marts.{name}"
        described = connection.sql(f"DESCRIBE {expected}").fetchall()
        close = tuple(row[0] for row in described if row[1] == "DOUBLE")
        checks.append(Comparison(name, expected, actual, keys, close))
        for query, parts in ((expected, expected_columns), (actual, actual_columns)):
            parts += [
                f"('{name}', {place}, '{row[0]}', '{row[1]}')"
                for place, row in enumerate(connection.sql(f"DESCRIBE {query}").fetchall())
            ]
    return [
        Comparison(
            "columns and types",
            f"SELECT * FROM (VALUES {', '.join(expected_columns)})",
            f"SELECT * FROM (VALUES {', '.join(actual_columns)})",
        ),
        *checks,
    ]


def write_python_marts(folder: Path, adjusted: pd.DataFrame) -> None:
    """Build the final tables with Python into a folder.

    Args:
        folder: Existing folder for the parquet files.
        adjusted: First output of `adjust_nav.adjust`.
    """
    for name, table in build_all(adjusted).items():
        table.to_parquet(folder / f"{name}.parquet", index=False)


def main() -> None:
    """Run every comparison and stop with an error if one differs."""
    parser = argparse.ArgumentParser(description="Compare dbt's tables with Python's")
    parser.add_argument(
        "--published", action="store_true", help="compare the final tables with data/marts"
    )
    published = parser.parse_args().published
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    if not DATABASE.exists():
        logger.error("%s does not exist. Run dbt build first.", DATABASE)
        raise SystemExit(1)
    os.chdir(DBT_DIR)  # dbt's views hold paths that start from its own folder.
    failed = 0
    side = "file" if published else "python"
    with (
        tempfile.TemporaryDirectory() as temporary,
        duckdb.connect(str(DATABASE), read_only=True) as connection,
    ):
        marts = MARTS_DIR if published else Path(temporary)
        if published:
            checks = mart_checks(connection, marts)
        else:
            history = load_history()
            connection.register("python_history", history.rename(columns={"amc": "scheme_type"}))
            adjusted, trail = adjust(history, load_decisions())
            write_python_marts(marts, adjusted)
            checks = [
                *staging_checks(), *adjustment_checks(connection, adjusted, trail),
                *mart_checks(connection, marts),
            ]
        for check in checks:
            result = compare(connection, check)
            failed += not result.matches
            logger.log(
                logging.INFO if result.matches else logging.ERROR,
                "%-24s %s %9s | dbt %9s | only %s %s | only dbt %s",
                result.name, side, f"{result.expected_rows:,}", f"{result.actual_rows:,}",
                side, f"{result.only_expected:,}", f"{result.only_actual:,}",
            )
    if failed:
        logger.error("%s comparisons differ", failed)
        raise SystemExit(1)
    logger.info("Every table matches")


if __name__ == "__main__":
    main()
