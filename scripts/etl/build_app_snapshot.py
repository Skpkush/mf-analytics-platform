"""Write the daily price series behind the app's charts.

The app reads everything else from data/marts/, built by build_marts.py. The
marts hold monthly NAVs only, which are too coarse for the app's charts.

Input:  data/processed/nav_yahoo_clean_*.parquet
Output: data/app/nav_series.parquet, 11 ETFs and 5 indices, bad ticks removed

Usage:
    python scripts/etl/build_app_snapshot.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics.fund_metrics import latest_file  # noqa: E402
from scripts.transformation.adjust_nav import drop_bad_ticks  # noqa: E402

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
YAHOO_PATTERN = "nav_yahoo_clean_*.parquet"
OUTPUT_FILE = PROJECT_ROOT / "data" / "app" / "nav_series.parquet"

logger = logging.getLogger("build_app_snapshot")


def main() -> None:
    """Build and write the daily series."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s", force=True
    )
    try:
        yahoo = drop_bad_ticks(pd.read_parquet(latest_file(PROCESSED_DIR, YAHOO_PATTERN)))
        OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        yahoo[["ticker", "name", "source", "date", "nav"]].to_parquet(OUTPUT_FILE, index=False)
    except OSError as exc:
        logger.error("Could not build the daily series: %s", exc)
        raise SystemExit(1) from exc
    logger.info("Wrote %s daily rows for %s tickers", len(yahoo), yahoo["ticker"].nunique())


if __name__ == "__main__":
    main()
