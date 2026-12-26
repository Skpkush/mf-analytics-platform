"""Run one SQL file from sql/analysis against the tables in data/marts.

Usage:
    python -m scripts.analysis.run_query q01
"""

from __future__ import annotations

import argparse
import io
import logging
import sys
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MARTS_DIR = PROJECT_ROOT / "data" / "marts"
QUERY_DIR = PROJECT_ROOT / "sql" / "analysis"
ROWS_SHOWN = 30

logger = logging.getLogger(__name__)


def run_query(sql: str) -> pd.DataFrame:
    """Run SQL with every mart available under its file name.

    Args:
        sql: One SQL query, such as ``SELECT * FROM dim_fund``.

    Returns:
        The result rows.

    Raises:
        ValueError: If there is no query to run.
        duckdb.Error: If the SQL is wrong.
    """
    with duckdb.connect() as connection:
        for path in sorted(MARTS_DIR.glob("*.parquet")):
            connection.read_parquet(str(path)).create_view(path.stem)
        result = connection.sql(sql)
        if result is None:
            raise ValueError("There is no query in this file yet.")
        return result.df()


def main() -> int:
    """Run the named query and show its first rows.

    Returns:
        0 when the query ran, 1 when it did not.
    """
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name", help="file name without .sql, such as q01")
    path = QUERY_DIR / f"{parser.parse_args().name}.sql"
    try:
        rows = run_query(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, duckdb.Error) as error:
        logger.error("%s", error)
        return 1
    logger.info("%s", rows.head(ROWS_SHOWN).to_string(index=False))
    logger.info("\n%s rows, showing up to %s", f"{len(rows):,}", ROWS_SHOWN)
    return 0


if __name__ == "__main__":
    sys.exit(main())
