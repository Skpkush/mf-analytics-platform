"""
================================================================
Analysis: Find large one-day NAV moves (Task 2.1)
================================================================
Lists every one-day NAV move above 20% in the AMFI history, so a
person can decide which are unit splits, bad prices or real moves.

This script only investigates. It never changes a NAV. The nearest
split factor is a hint for the reviewer, not a decision.

Outputs in docs/analysis/data_quality/:
    nav_breaks.csv   one row per move above 20%
    top_returns.csv  the 50 highest 1Y returns among live funds
    gold_5y.csv      gold ETF 5Y growth, as published and split-adjusted
    summary.json     counts used in the README

Returns and moves are stored as decimals (0.25 means 25%).

Usage:
    python scripts/analysis/profile_nav_breaks.py
================================================================
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics.fund_metrics import latest_file  # noqa: E402
from scripts.ingestion.raw_files import HISTORY_PATTERN, load_nav_history  # noqa: E402

RAW_DIR = PROJECT_ROOT / "data" / "raw"
CURRENT_FILE = latest_file(RAW_DIR, "amfi_nav_current_*.parquet")
PERFORMANCE_FILE = PROJECT_ROOT / "data" / "app" / "fund_performance.parquet"
OUTPUT_DIR = PROJECT_ROOT / "docs" / "analysis" / "data_quality"

BREAK_THRESHOLD = 0.20
SPLIT_SIZES = (2, 5, 10, 20, 50, 100, 1000)
SPLIT_TOLERANCE = 0.05  # Largest relative distance that still looks like a split.
HOLD_DAYS = 5  # NAV dates after the move that must stay at the new level.
TOP_RETURNS = 50
MIN_NAV_DATES = {1: 200, 5: 1_000}  # Same limits as fund_metrics.py.
MAX_DATE_GAP_DAYS = 30  # Same limit as fund_metrics.py.
LIVE_WITHIN_DAYS = 10  # A live fund has a NAV this close to the end of the file.
UNKNOWN_CATEGORY = "Unknown (not in current AMFI file)"
GOLD_CATEGORY = "Gold ETF"
YAHOO_GOLD_ETF = "GOLDBEES.NS"  # Counted with the gold ETFs in the old dashboard.
OLD_OUTLIER_Z = 5.0  # Outlier rule in run_amfi_historical_pipeline.py.
IDCW_PATTERN = r"idcw|dividend|payout|reinvest|income distribution"
SEGREGATED_PATTERN = r"segregat"

logger = logging.getLogger("profile_nav_breaks")


def load_history(
    raw_dir: Path = RAW_DIR, current_file: Path = CURRENT_FILE
) -> pd.DataFrame:
    """Load the NAV history and add each fund's AMFI category.

    In the history file the amc column is blank and scheme_type holds the AMC
    name, so the category comes from the current AMFI file. Closed funds are
    missing from that file.

    Args:
        raw_dir: Folder with the AMFI NAV history files.
        current_file: AMFI current NAV parquet.

    Returns:
        One row per fund and date, with a category column.

    Raises:
        OSError: If a raw file can't be read.
    """
    try:
        nav = load_nav_history(
            raw_dir, ["scheme_code", "scheme_name", "scheme_type", "date", "nav"]
        ).rename(columns={"scheme_type": "amc"})
        current = pd.read_parquet(current_file, columns=["scheme_code", "scheme_type"])
    except OSError:
        logger.exception("Could not read the raw AMFI files")
        raise
    category = current.drop_duplicates("scheme_code").set_index("scheme_code")["scheme_type"]
    nav["category"] = nav["scheme_code"].map(category).fillna(UNKNOWN_CATEGORY)
    return nav


def nearest_split(ratio: float) -> tuple[str, float]:
    """Find the split factor closest to a NAV ratio.

    Args:
        ratio: NAV after the move divided by NAV before it.

    Returns:
        (label such as '1/10' or '10', relative distance from that factor).
    """
    factors = {f"1/{size}": 1 / size for size in SPLIT_SIZES}
    factors |= {str(size): float(size) for size in SPLIT_SIZES}
    label = min(factors, key=lambda name: abs(np.log(ratio / factors[name])))
    return label, abs(ratio / factors[label] - 1)


def _held_new_level(before: float, after: float, later: np.ndarray, is_live: bool) -> str:
    """Say whether the NAV stayed at its new level after a move.

    Args:
        before: NAV before the move.
        after: NAV on the day of the move.
        later: Up to HOLD_DAYS following NAVs.
        is_live: Whether the fund still had NAVs at the end of the file.

    Returns:
        'yes', 'no', 'too early' or 'fund history ends'.
    """
    midpoint = np.sqrt(before * after)
    same_side = later > midpoint if after > before else later < midpoint
    if not same_side.all():
        return "no"
    if len(later) == HOLD_DAYS:
        return "yes"
    return "too early" if is_live else "fund history ends"


def find_breaks(history: pd.DataFrame) -> pd.DataFrame:
    """List every move above BREAK_THRESHOLD between consecutive NAVs of a fund.

    Zero NAVs are skipped, because a move from zero has no ratio.

    Args:
        history: Output of `load_history`.

    Returns:
        One row per move, sorted by date, AMC and scheme code.
    """
    nav = history[history["nav"] > 0].sort_values(["scheme_code", "date"], ignore_index=True)
    fund = nav.groupby("scheme_code", sort=False)
    nav["nav_before"] = fund["nav"].shift()
    nav["days_since_previous_nav"] = (nav["date"] - fund["date"].shift()).dt.days
    nav["ratio"] = nav["nav"] / nav["nav_before"]
    moved = nav.index[(nav["ratio"] - 1).abs() > BREAK_THRESHOLD]

    live_from = nav["date"].max() - pd.Timedelta(days=LIVE_WITHIN_DAYS)
    is_live = (fund["date"].transform("max") >= live_from).to_numpy()
    values = nav["nav"].to_numpy()
    codes = nav["scheme_code"].to_numpy()
    held, reverses = [], []
    for pos in moved:
        window = slice(pos + 1, pos + 1 + HOLD_DAYS)
        later = values[window][codes[window] == codes[pos]]
        held.append(_held_new_level(values[pos - 1], values[pos], later, is_live[pos]))
        # A jump back to a level seen just before an earlier, opposite jump.
        start = max(pos - 1 - HOLD_DAYS, 0)
        earlier = values[start : pos - 1][codes[start : pos - 1] == codes[pos]]
        reverses.append(bool((np.abs(earlier / values[pos] - 1) < SPLIT_TOLERANCE).any()))

    breaks = nav.loc[moved].rename(columns={"nav": "nav_after"})
    splits = [nearest_split(ratio) for ratio in breaks["ratio"]]
    breaks["nearest_split_factor"] = [label for label, _ in splits]
    breaks["distance_from_factor"] = [distance for _, distance in splits]
    breaks["held_5_nav_dates"] = held
    breaks["returns_to_earlier_level"] = reverses
    breaks["looks_like_split"] = (
        (breaks["distance_from_factor"] <= SPLIT_TOLERANCE)
        & (breaks["held_5_nav_dates"] == "yes")
        & ~breaks["returns_to_earlier_level"]
    )
    names = breaks["scheme_name"]
    breaks["is_idcw"] = names.str.contains(IDCW_PATTERN, case=False)
    breaks["is_segregated"] = names.str.contains(SEGREGATED_PATTERN, case=False)
    breaks["same_amc_breaks_that_day"] = breaks.groupby(["amc", "date"])["nav_after"].transform(
        "size"
    )
    columns = [
        "scheme_code", "scheme_name", "amc", "category", "date", "nav_before", "nav_after",
        "ratio", "nearest_split_factor", "distance_from_factor", "held_5_nav_dates",
        "returns_to_earlier_level", "looks_like_split", "days_since_previous_nav",
        "is_idcw", "is_segregated", "same_amc_breaks_that_day",
    ]  # fmt: skip
    return breaks[columns].sort_values(["date", "amc", "scheme_code"], ignore_index=True)


def growth(history: pd.DataFrame, years: int) -> pd.DataFrame:
    """Compute each fund's total growth over a window ending at its last NAV.

    Follows fund_metrics.py: the last NAV on or before the start date is
    used, or else the first one after it, both within MAX_DATE_GAP_DAYS.

    Args:
        history: Output of `load_history`.
        years: Window length. Must be a key of MIN_NAV_DATES.

    Returns:
        One row per eligible fund, with start and end NAVs and `growth`.
    """
    nav = history[history["nav"] > 0].sort_values(["scheme_code", "date"])
    fund = nav.groupby("scheme_code", sort=False)
    ends = fund.tail(1).rename(columns={"date": "end_date", "nav": "nav_end"})
    ends = ends[ends["scheme_code"].map(fund.size()) >= MIN_NAV_DATES[years]]
    ends["target"] = ends["end_date"] - pd.DateOffset(years=years)
    ends = ends.sort_values("target")

    points = nav[["scheme_code", "date", "nav"]].sort_values("date")
    points = points.rename(columns={"date": "start_date", "nav": "nav_start"})
    keys = {"left_on": "target", "right_on": "start_date", "by": "scheme_code"}
    gap = pd.Timedelta(days=MAX_DATE_GAP_DAYS)
    back = pd.merge_asof(ends, points, direction="backward", tolerance=gap, **keys)
    ahead = pd.merge_asof(ends, points, direction="forward", tolerance=gap, **keys)
    for column in ("start_date", "nav_start"):
        back[column] = back[column].fillna(ahead[column])
    back = back.dropna(subset=["nav_start"]).drop(columns="target")
    back["growth"] = back["nav_end"] / back["nav_start"] - 1
    return back


def top_returns(history: pd.DataFrame, breaks: pd.DataFrame) -> pd.DataFrame:
    """Rank live funds by 1Y return and show the breaks inside each window.

    Args:
        history: Output of `load_history`.
        breaks: Output of `find_breaks`.

    Returns:
        The TOP_RETURNS highest 1Y returns.
    """
    returns = growth(history, 1).rename(columns={"growth": "return_1y"})
    live_from = history["date"].max() - pd.Timedelta(days=LIVE_WITHIN_DAYS)
    top = returns[returns["end_date"] >= live_from].nlargest(TOP_RETURNS, "return_1y")

    moves = history[(history["nav"] > 0) & history["scheme_code"].isin(top["scheme_code"])]
    moves = moves.sort_values(["scheme_code", "date"])
    moves = moves.assign(move=moves.groupby("scheme_code")["nav"].pct_change())
    rows = []
    for row in top.itertuples():
        inside = moves[(moves["scheme_code"] == row.scheme_code) & (moves["date"] > row.start_date)]
        biggest = inside.loc[inside["move"].abs().idxmax()]
        own = breaks[(breaks["scheme_code"] == row.scheme_code) & (breaks["date"] > row.start_date)]
        rows.append({
            "breaks_in_window": len(own),
            "split_like_breaks": int(own["looks_like_split"].sum()),
            "largest_daily_move": biggest["move"],
            "largest_move_date": biggest["date"],
        })
    top = pd.concat([top.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    top.insert(0, "rank", range(1, len(top) + 1))
    first = ["rank", "scheme_code", "scheme_name", "amc", "category", "return_1y"]
    return top[first + [column for column in top.columns if column not in first]]


def gold_five_year(history: pd.DataFrame, breaks: pd.DataFrame) -> pd.DataFrame:
    """Compare gold ETF 5Y CAGR before and after allowing for split-like breaks.

    Also repeats the old pipeline, which dropped NAVs far from the fund's mean
    before calculating returns, to explain the figure on the old dashboard.

    Args:
        history: Output of `load_history`.
        breaks: Output of `find_breaks`.

    Returns:
        One row per gold ETF with a 5Y history.
    """
    gold = history[history["category"].str.contains(GOLD_CATEGORY, regex=False)]
    result = growth(gold, 5)
    factors = []
    for row in result.itertuples():
        own = breaks[
            (breaks["scheme_code"] == row.scheme_code)
            & (breaks["date"] > row.start_date)
            & breaks["looks_like_split"]
        ]
        factors.append(" x ".join(own["nearest_split_factor"]))
    result["split_factors"] = factors
    combined = [
        np.prod([1 / int(f[2:]) if "/" in f else int(f) for f in text.split(" x ")]) if text else 1
        for text in factors
    ]
    result["cagr_5y_raw"] = (1 + result["growth"]) ** (1 / 5) - 1
    result["cagr_5y_split_adjusted"] = ((1 + result["growth"]) / combined) ** (1 / 5) - 1

    positive = gold[gold["nav"] > 0]
    by_fund = positive.groupby("scheme_code")["nav"]
    distance = (positive["nav"] - by_fund.transform("mean")).abs() / by_fund.transform("std")
    kept = positive[~(distance > OLD_OUTLIER_Z)]
    old = growth(kept, 5).set_index("scheme_code")["growth"]
    result["cagr_5y_old_pipeline"] = (1 + result["scheme_code"].map(old)) ** (1 / 5) - 1
    return result.drop(columns=["growth", "category"]).sort_values("cagr_5y_raw", ignore_index=True)


def yahoo_gold_cagr(performance_file: Path = PERFORMANCE_FILE) -> float:
    """Read the published 5Y CAGR of the Yahoo gold ETF.

    Args:
        performance_file: App snapshot of fund performance, in percent.

    Returns:
        The CAGR as a decimal.
    """
    perf = pd.read_parquet(performance_file).set_index("scheme_code")
    return float(perf.loc[YAHOO_GOLD_ETF, "cagr_5y"]) / 100


def summarise(
    history: pd.DataFrame,
    breaks: pd.DataFrame,
    top: pd.DataFrame,
    gold: pd.DataFrame,
    yahoo_gold: float,
) -> dict:
    """Collect the counts reported in the README.

    Args:
        history: Output of `load_history`.
        breaks: Output of `find_breaks`.
        top: Output of `top_returns`.
        gold: Output of `gold_five_year`.
        yahoo_gold: Output of `yahoo_gold_cagr`.

    Returns:
        A JSON-friendly dictionary.
    """
    zero = history[history["nav"] <= 0]
    kind = np.select(
        [breaks["is_segregated"], breaks["looks_like_split"], breaks["is_idcw"]],
        ["segregated portfolio", "split-like", "IDCW option"],
        default="other",
    )
    old_dashboard = [*gold["cagr_5y_old_pipeline"].dropna(), yahoo_gold]
    return {
        "source_files": sorted(path.name for path in RAW_DIR.glob(HISTORY_PATTERN)),
        "nav_rows": len(history),
        "funds": int(history["scheme_code"].nunique()),
        "first_date": str(history["date"].min().date()),
        "last_date": str(history["date"].max().date()),
        "zero_nav_rows": len(zero),
        "zero_nav_funds": int(zero["scheme_code"].nunique()),
        "breaks": len(breaks),
        "funds_with_breaks": int(breaks["scheme_code"].nunique()),
        "breaks_down": int((breaks["ratio"] < 1).sum()),
        "breaks_up": int((breaks["ratio"] > 1).sum()),
        "held_5_nav_dates": breaks["held_5_nav_dates"].value_counts().to_dict(),
        "breaks_after_gap_over_7_days": int((breaks["days_since_previous_nav"] > 7).sum()),
        "breaks_by_kind": pd.Series(kind).value_counts().to_dict(),
        "split_like_total": int(breaks["looks_like_split"].sum()),
        "breaks_by_category": breaks["category"].value_counts().to_dict(),
        "breaks_by_amc": breaks["amc"].value_counts().to_dict(),
        "top_returns_with_break": int((top["breaks_in_window"] > 0).sum()),
        "top_returns_with_split_like_break": int((top["split_like_breaks"] > 0).sum()),
        "gold_etfs_with_5y": len(gold),
        "gold_etfs_with_split": int((gold["split_factors"] != "").sum()),
        "gold_old_dashboard_funds": len(old_dashboard),
        "gold_old_dashboard_cagr_5y": round(float(np.mean(old_dashboard)), 4),
        "gold_mean_cagr_5y_raw": round(float(gold["cagr_5y_raw"].mean()), 4),
        "gold_mean_cagr_5y_split_adjusted": round(
            float(gold["cagr_5y_split_adjusted"].mean()), 4
        ),
    }


def main() -> None:
    """Profile the raw NAV history and write the review files."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    history = load_history()
    breaks = find_breaks(history)
    top = top_returns(history, breaks)
    gold = gold_five_year(history, breaks)
    summary = summarise(history, breaks, top, gold, yahoo_gold_cagr())

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tables = {"nav_breaks.csv": breaks, "top_returns.csv": top, "gold_5y.csv": gold}
    for name, table in tables.items():
        table.to_csv(
            OUTPUT_DIR / name, index=False, date_format="%Y-%m-%d", float_format="%.6f"
        )
        logger.info("Wrote %s (%s rows)", name, len(table))
    (OUTPUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
