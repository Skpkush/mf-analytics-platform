"""
================================================================
Analysis: Suggest a decision for each large NAV move (Task 2.2)
================================================================
Prepares the file a person reviews. Every suggestion follows a simple
rule and gives its reason. The `decision` and `source_url` columns are
left blank, because a person makes the final call.

Input:  docs/analysis/data_quality/nav_breaks.csv, top_returns.csv
Output: docs/analysis/data_quality/nav_break_review.csv

The reviewed copy belongs in data/reference/nav_break_decisions.csv.
This script never writes there.

Usage:
    python scripts/analysis/suggest_nav_decisions.py
================================================================
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "docs" / "analysis" / "data_quality"
BREAKS_FILE = DATA_DIR / "nav_breaks.csv"
TOP_FILE = DATA_DIR / "top_returns.csv"
REVIEW_FILE = DATA_DIR / "nav_break_review.csv"

CLOSE_TO_FACTOR = 0.02  # Splits further than this from the exact factor need more care.
LONG_GAP_DAYS = 7  # Longer than this between NAVs is not a one-day move.
MARKET_WINDOW = pd.Timedelta(days=4)  # AMCs date the same market move a few days apart.
MARKET_MIN_AMCS = 5  # This many AMCs moving together points to the market.
SILVER_PATTERN = "silver"
DECISION_ORDER = ["split", "bad_tick", "real", "exclude"]
CONFIDENCE_ORDER = ["low", "medium", "high"]
COLUMNS = [
    "row_id", "group", "review_type", "suggested_decision", "confidence", "reason",
    "decision", "source_url", "scheme_code", "scheme_name", "amc", "category", "date",
    "nav_before", "nav_after", "ratio", "split_factor", "days_since_previous_nav",
    "same_amc_breaks_that_day", "return_1y",
]  # fmt: skip

logger = logging.getLogger("suggest_nav_decisions")


def factor_value(label: str) -> float:
    """Turn a factor label into a number, because Excel reads '1/10' as a date.

    Args:
        label: Such as '1/10' or '10'.

    Returns:
        The factor, such as 0.1 or 10.0.
    """
    return 1 / float(label[2:]) if label.startswith("1/") else float(label)


def silver_amcs_nearby(breaks: pd.DataFrame) -> pd.Series:
    """Count the AMCs whose silver funds moved the same way within a few days.

    Args:
        breaks: The breaks table.

    Returns:
        One count per row. It is 0 for funds that don't hold silver.
    """
    silver = breaks[breaks["scheme_name"].str.contains(SILVER_PATTERN, case=False)]
    counts = pd.Series(0, index=breaks.index)
    for row in silver.itertuples():
        same = silver[
            ((silver["date"] - row.date).abs() <= MARKET_WINDOW)
            & ((silver["ratio"] > 1) == (row.ratio > 1))
        ]
        counts[row.Index] = same["amc"].nunique()
    return counts


def suggest(row: pd.Series) -> tuple[str, str, str]:
    """Suggest a decision for one move. The first matching rule wins.

    Args:
        row: One row of the breaks table, with `silver_amcs` added.

    Returns:
        (decision, confidence, reason).
    """
    held = row["held_5_nav_dates"]
    if row["is_segregated"]:
        return "exclude", "high", "Segregated portfolio: holds bad debt, not a normal fund."
    if row["looks_like_split"]:
        off = row["distance_from_factor"]
        confidence = "high" if off <= CLOSE_TO_FACTOR else "medium"
        kind = "split" if row["ratio"] < 1 else "consolidation"
        return "split", confidence, f"Unit {kind}: {off:.1%} from the exact factor, and it lasted."
    if row["days_since_previous_nav"] > LONG_GAP_DAYS:
        days = int(row["days_since_previous_nav"])
        return "exclude", "medium", f"No NAV for {days} days, so this is not a one-day move."
    if row["silver_amcs"] >= MARKET_MIN_AMCS:
        count = row["silver_amcs"]
        return "real", "high", f"Silver funds of {count} AMCs moved the same way within days."
    if held == "fund history ends":
        return "exclude", "medium", "The fund's NAVs stop within 5 dates. Likely a closing payout."
    if row["is_idcw"] and row["ratio"] < 1:
        return "exclude", "medium", "IDCW plan: the fall is probably a payout, not a loss."
    if row["returns_to_earlier_level"] and held == "no":
        return "bad_tick", "medium", "The NAV jumped and went back."
    if held == "yes":
        return "real", "low", "Not near a split factor, and it lasted. Find out what happened."
    return "exclude", "low", "Unexplained."


def build_review(breaks: pd.DataFrame, top: pd.DataFrame) -> pd.DataFrame:
    """Build the review table.

    Args:
        breaks: The breaks table from task 2.1.
        top: The top returns table from task 2.1.

    Returns:
        One row per move, plus the top returns that no move explains. Rows that can
        be decided together share a `group` number.
    """
    moves = breaks.copy()
    moves["silver_amcs"] = silver_amcs_nearby(moves)
    moves["split_factor"] = moves["nearest_split_factor"].astype(str).map(factor_value)
    moves["review_type"] = "large move"
    suggestions = [suggest(row) for _, row in moves.iterrows()]
    moves[["suggested_decision", "confidence", "reason"]] = suggestions
    moves.loc[moves["suggested_decision"] != "split", "split_factor"] = None
    returns = top.set_index("scheme_code")["return_1y"]
    in_window = moves["date"] > moves["scheme_code"].map(top.set_index("scheme_code")["start_date"])
    moves["return_1y"] = moves["scheme_code"].map(returns).where(in_window)

    smooth = top[top["breaks_in_window"] == 0].rename(columns={"largest_move_date": "date"})
    smooth = smooth.assign(
        review_type="top return",
        suggested_decision="real",
        confidence="low",
        reason=[
            f"1Y return of {value:.1%} with no move above 20%. Compare it with the fund's index."
            for value in smooth["return_1y"]
        ],
        ratio=1 + smooth["largest_daily_move"],
    )

    review = pd.concat([moves, smooth], ignore_index=True)
    review["row_id"] = review["scheme_code"].astype(str) + review["date"].dt.strftime("_%Y%m%d")
    review[["decision", "source_url"]] = ""
    review["_decision"] = review["suggested_decision"].map(DECISION_ORDER.index)
    review["_confidence"] = review["confidence"].map(CONFIDENCE_ORDER.index)
    review = review.sort_values(["_decision", "_confidence", "date", "amc", "scheme_code"])
    keys = ["_decision", "_confidence", "date", "amc", "review_type"]
    review["group"] = review.groupby(keys, sort=False).ngroup() + 1
    return review[COLUMNS].reset_index(drop=True)


def main() -> None:
    """Write the review file."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    try:
        breaks = pd.read_csv(BREAKS_FILE, parse_dates=["date"])
        top = pd.read_csv(TOP_FILE, parse_dates=["start_date", "largest_move_date"])
    except OSError:
        logger.exception("Run profile_nav_breaks.py first")
        raise
    review = build_review(breaks, top)
    review.to_csv(REVIEW_FILE, index=False, date_format="%Y-%m-%d", float_format="%.6g")
    logger.info("Wrote %s (%s rows, %s groups)", REVIEW_FILE.name, len(review),
                review["group"].nunique())


if __name__ == "__main__":
    main()
