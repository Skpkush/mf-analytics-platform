"""List every comparable fund with a 1Y return above 50%, for a recorded decision.

A fund's return is easier to trust when similar funds show the same thing, so
each one is compared with its group. The person fills in the `decision` column,
and a rerun keeps what they wrote.

Input:  data/processed/nav_adjusted.parquet (run adjust_nav.py first),
        the latest AMFI fund list and Nifty 50 file in data/raw
Output: docs/analysis/data_quality/high_returns.csv

Usage:
    python scripts/analysis/review_high_returns.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics.fund_metrics import (  # noqa: E402
    DATA_RAW,
    build_fund_metrics,
    latest_file,
    load_benchmark,
    risk_free_rates,
)

ADJUSTED_NAV_FILE = PROJECT_ROOT / "data" / "processed" / "nav_adjusted.parquet"
OUTPUT_FILE = PROJECT_ROOT / "docs" / "analysis" / "data_quality" / "high_returns.csv"
SNAPSHOT_PATTERN = "amfi_nav_current_*.parquet"
HIGH_RETURN = 0.50
FAR_FROM_GROUP = 0.10  # Ask for a closer look when this far from the group's median.
# The first match wins, so a gold and silver fund gets its own group.
GROUPS = {
    "Gold and silver": r"gold and silver",
    "Silver": r"silver",
    "Gold": r"gold",
    "Nasdaq and US": r"nasdaq|\bUS\b",
}
OTHER_GROUP = "Other overseas and thematic"

logger = logging.getLogger(__name__)


def assign_group(names: pd.Series) -> pd.Series:
    """Group funds by what they hold, judged from the fund's name.

    Args:
        names: Scheme names.

    Returns:
        A group name for each fund.
    """
    groups = pd.Series(OTHER_GROUP, index=names.index)
    for group, pattern in reversed(GROUPS.items()):
        groups[names.str.contains(pattern, case=False, regex=True)] = group
    return groups


def review_table(metrics: pd.DataFrame, adjusted: pd.DataFrame) -> pd.DataFrame:
    """Compare each high return with its group.

    Args:
        metrics: Output of `build_fund_metrics`, with scheme_name.
        adjusted: Output of `adjust_nav.adjust`.

    Returns:
        One row per fund, indexed by scheme_code, with an empty decision column.
    """
    high = metrics[metrics["is_metric_eligible"] & (metrics["return_1y"] > HIGH_RETURN)]
    out = high[["as_of_date", "scheme_name", "return_1y"]].copy()
    out["as_of_date"] = pd.to_datetime(out["as_of_date"]).dt.date.astype(str)
    out.insert(0, "group", assign_group(out["scheme_name"]))
    out["group_median"] = out.groupby("group")["return_1y"].transform("median")
    out["gap_to_group"] = out["return_1y"] - out["group_median"]
    split = adjusted.loc[adjusted["adjustment_factor"] != 1, "scheme_code"].unique()
    out["split_adjusted"] = out.index.isin(split)
    far = (out["gap_to_group"].abs() > FAR_FROM_GROUP) | (out["group"] == OTHER_GROUP)
    out["suggestion"] = far.map({True: "look closer", False: "real: matches its group"})
    out["decision"] = ""
    out["decision_note"] = ""
    return out.sort_values(["group", "return_1y"], ascending=[True, False])


def keep_decisions(table: pd.DataFrame, saved: pd.DataFrame) -> pd.DataFrame:
    """Copy decisions already made into a new table.

    Args:
        table: Output of `review_table`.
        saved: The review file as it was, indexed by scheme_code.

    Returns:
        The new table with the saved decisions and notes.
    """
    out = table.copy()
    for column in ("decision", "decision_note"):
        out[column] = saved[column].reindex(out.index).fillna("")
    return out


def main() -> None:
    """Write the review file."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
    try:
        adjusted = pd.read_parquet(ADJUSTED_NAV_FILE)
        funds = pd.read_parquet(latest_file(DATA_RAW, SNAPSHOT_PATTERN))
        benchmark = load_benchmark()
    except (OSError, KeyError) as exc:
        logger.error("Could not load the inputs: %s", exc)
        raise SystemExit(1) from exc

    funds = funds.rename(columns={"scheme_type": "category"}).drop_duplicates("scheme_code")
    funds = funds.set_index("scheme_code")[["scheme_name", "category"]]
    metrics = build_fund_metrics(adjusted, funds, benchmark, risk_free_rates(benchmark.index))
    table = review_table(metrics.join(funds["scheme_name"]), adjusted)
    if OUTPUT_FILE.exists():
        saved = pd.read_csv(OUTPUT_FILE, dtype=str, keep_default_na=False)
        table = keep_decisions(table, saved.set_index("scheme_code"))
    table.round(4).to_csv(OUTPUT_FILE)
    undecided = int((table["decision"] == "").sum())
    logger.info("Wrote %s funds, %s without a decision", len(table), undecided)


if __name__ == "__main__":
    main()
