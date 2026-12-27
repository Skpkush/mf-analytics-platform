"""
================================================================
Transformation: Adjust NAVs for splits and bad prices (Task 2.3)
================================================================
Makes every fund's NAV history comparable over time. A unit split
multiplies all earlier NAVs by its factor, so the latest NAV never
changes. Bad prices get no adjusted NAV.

A person's decision in data/reference/nav_break_decisions.csv always wins.
Where there is none, clear splits and bad prices are handled by rule and
flagged `_auto`. Everything else is flagged `needs_review`.

dbt follows the same rules in int_nav_adjusted and normally writes the first file.
check_dbt_parity.py compares the two.

Outputs:
    data/processed/nav_adjusted.parquet             every NAV (not in git)
    docs/analysis/data_quality/nav_adjustments.csv  one row per large move

Usage:
    python scripts/transformation/adjust_nav.py
================================================================
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analysis.profile_nav_breaks import (  # noqa: E402
    SPLIT_TOLERANCE,
    UNKNOWN_CATEGORY,
    find_breaks,
    load_history,
)

DECISIONS_FILE = PROJECT_ROOT / "data" / "reference" / "nav_break_decisions.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "processed" / "nav_adjusted.parquet"
TRAIL_FILE = PROJECT_ROOT / "docs" / "analysis" / "data_quality" / "nav_adjustments.csv"

BAD_TICK_MOVE = 0.50  # A one-day move this large is a candidate bad print.
MAX_BAD_RUN = 5  # Trading days a bad print may last before it counts as a real move.
DECISIONS = ("split", "bad_tick", "real", "exclude")
NEVER_AUTO = ("2", "1/2")  # A real 50% fall looks the same as a 2-for-1 split.
OUTPUT_COLUMNS = ["scheme_code", "date", "nav_raw", "nav_adj", "adjustment_factor", "quality_flag"]

logger = logging.getLogger("adjust_nav")


def find_bad_ticks(nav: pd.DataFrame, key: str = "ticker") -> list[int]:
    """Find short price runs that a jump opens and an opposite jump closes.

    Args:
        nav: Rows sorted by fund and date, with a unique index and a nav column.
        key: Column that identifies the fund.

    Returns:
        Index labels of the bad rows.
    """
    bad: list[int] = []
    for _, grp in nav.groupby(key):
        move = grp["nav"].pct_change()
        jumps = np.flatnonzero(move.abs() > BAD_TICK_MOVE)
        for first, second in zip(jumps, jumps[1:]):
            opposite = move.iloc[first] * move.iloc[second] < 0
            if opposite and second - first <= MAX_BAD_RUN:
                bad.extend(grp.index[first:second])
    return bad


def drop_bad_ticks(nav: pd.DataFrame) -> pd.DataFrame:
    """Remove short price runs that a jump opens and an opposite jump closes.

    Example: MON100.NS printed near 10 on 2021-06-17 and 18 between closes near
    100, which created a false -90% drawdown. Lasting moves are kept.

    Args:
        nav: Rows with ticker, date and nav columns.

    Returns:
        The same rows without bad ticks, sorted by ticker and date.
    """
    df = nav.sort_values(["ticker", "date"]).reset_index(drop=True)
    bad = find_bad_ticks(df)
    for row in df.loc[bad].itertuples():
        logger.info("Dropped bad tick: %s on %s (nav %s)", row.ticker, row.date.date(), row.nav)
    return df.drop(index=bad).reset_index(drop=True)


def _row_id(rows: pd.DataFrame) -> pd.Series:
    """Build the `scheme_yyyymmdd` id that the review file uses."""
    return rows["scheme_code"].astype(str) + "_" + rows["date"].dt.strftime("%Y%m%d")


def load_decisions(decisions_file: Path = DECISIONS_FILE) -> pd.Series:
    """Load the decisions a person has filled in. Blank rows are left out.

    Args:
        decisions_file: Completed copy of nav_break_review.csv. May not exist yet.

    Returns:
        Decision per row_id.

    Raises:
        OSError: If the file exists but can't be read.
        ValueError: If a decision is not allowed or a row_id is repeated.
    """
    if not decisions_file.exists():
        logger.warning("%s does not exist, so nothing has been reviewed", decisions_file.name)
        return pd.Series(dtype=object)
    try:
        rows = pd.read_csv(decisions_file, dtype=str)
    except OSError:
        logger.exception("Could not read %s", decisions_file)
        raise
    repeated = rows.loc[rows["row_id"].duplicated(), "row_id"]
    if not repeated.empty:
        raise ValueError(f"{decisions_file.name} repeats row_id {', '.join(repeated)}.")
    decision = rows.set_index("row_id")["decision"].str.strip().str.lower()
    decision = decision[decision.fillna("") != ""]
    unknown = decision[~decision.isin(DECISIONS)]
    if not unknown.empty:
        listed = ", ".join(f"{row} ({value})" for row, value in unknown.items())
        raise ValueError(f"Decisions must be one of {', '.join(DECISIONS)}. Check: {listed}.")
    return decision


def _factor(label: str) -> float:
    """Turn a split label such as '1/10' into a number."""
    return 1 / int(label[2:]) if label.startswith("1/") else float(label)


def _bad_rows(nav: pd.DataFrame, decisions: pd.Series) -> pd.Series:
    """Choose the NAVs to remove as bad prices.

    Args:
        nav: Positive NAVs of the funds that have large moves, sorted, with row_id.
        decisions: Output of `load_decisions`.

    Returns:
        Flag (bad_tick_auto or bad_tick_reviewed) per index label.

    Raises:
        ValueError: If a bad_tick decision is on a price that never goes back.
    """
    flags = pd.Series(dtype=object)
    decided = nav["row_id"].map(decisions)
    auto = nav.loc[find_bad_ticks(nav, "scheme_code")]
    # A run belongs to the day it starts, so a decision there covers all of it.
    new_run = auto.index.to_series().diff().ne(1) | auto["scheme_code"].ne(
        auto["scheme_code"].shift()
    )
    for _, run in auto.groupby(new_run.cumsum()):
        start = decided[run.index[0]]
        if pd.isna(start) or start == "bad_tick":
            flag = "bad_tick_auto" if pd.isna(start) else "bad_tick_reviewed"
            flags = pd.concat([flags, pd.Series(flag, index=run.index)])
    left = decided.index[(decided == "bad_tick") & ~decided.index.isin(flags.index)]
    for label in left:
        position = nav.index.get_loc(label)
        same_fund = nav["scheme_code"] == nav.at[label, "scheme_code"]
        before = nav["nav"].iloc[max(position - 1 - MAX_BAD_RUN, 0) : position][same_fund]
        after = nav["nav"].iloc[position + 1 : position + 1 + MAX_BAD_RUN][same_fund]
        if before.empty:
            raise ValueError(f"{nav.at[label, 'row_id']}: no earlier NAV to compare with.")
        if ((before.iloc[:-1] / nav.at[label, "nav"] - 1).abs() < SPLIT_TOLERANCE).any():
            continue  # This is the jump back to the right level, so the NAV is good.
        back = after.index[(after / before.iloc[-1] - 1).abs() < SPLIT_TOLERANCE]
        if back.empty:
            raise ValueError(
                f"{nav.at[label, 'row_id']} is marked bad_tick, but the NAV does not go back "
                f"within {MAX_BAD_RUN} NAV dates."
            )
        run = nav.loc[label : back[0]].index[:-1]
        flags = pd.concat([flags, pd.Series("bad_tick_reviewed", index=run)])
    return flags


def adjust(history: pd.DataFrame, decisions: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Adjust every NAV and explain each large move.

    Args:
        history: Output of `load_history`.
        decisions: Output of `load_decisions`.

    Returns:
        (one row per NAV with OUTPUT_COLUMNS, one row per large move with the
        action taken and whether a person reviewed it).

    Raises:
        ValueError: If a fund has two NAVs on one date, or a decision can't be used.
    """
    nav = history.sort_values(["scheme_code", "date"], ignore_index=True)
    if nav.duplicated(["scheme_code", "date"]).any():
        raise ValueError("Some funds have two NAVs on one date.")
    flag = pd.Series("ok", index=nav.index, dtype=object)
    flag[~(nav["nav"] > 0)] = "no_nav"

    first_look = find_breaks(nav)
    affected = nav[(nav["nav"] > 0) & nav["scheme_code"].isin(first_look["scheme_code"])].copy()
    affected["row_id"] = _row_id(affected)
    known = set(affected["row_id"])
    # Top returns are reviewed too, and those funds may have no large move.
    others = decisions.index.difference(list(known))
    extra = nav[nav["scheme_code"].isin({row.split("_")[0] for row in others})]
    extra_ids = _row_id(extra) if len(extra) else pd.Series(dtype=object)
    missing = others.difference(list(extra_ids))
    if len(missing):
        raise ValueError(f"No NAV matches these decisions: {', '.join(missing)}.")

    bad = _bad_rows(affected, decisions)
    flag[bad.index] = bad
    breaks = find_breaks(affected.drop(index=bad.index))
    breaks["row_id"] = _row_id(breaks)
    breaks["decision"] = breaks["row_id"].map(decisions)
    label = breaks["nearest_split_factor"]
    automatic = breaks["looks_like_split"] & ~label.isin(NEVER_AUTO) & breaks["decision"].isna()
    decided_split = breaks["decision"] == "split"
    wrong = decided_split & (breaks["distance_from_factor"] > SPLIT_TOLERANCE)
    if wrong.any():
        listed = ", ".join(breaks.loc[wrong, "row_id"])
        raise ValueError(f"Marked split, but not near any split factor: {listed}.")
    breaks["split_factor"] = label.map(_factor).where(automatic | decided_split)
    breaks["action"] = np.select(
        [breaks["decision"].notna(), automatic],
        [breaks["decision"].fillna("").astype(str) + "_reviewed", "split_auto"],
        "needs_review",
    )

    position = pd.Series(affected.index, index=affected["row_id"])
    flag[position[breaks["row_id"]].to_numpy()] = breaks["action"].to_numpy()
    all_ids = pd.concat([affected["row_id"], extra_ids])
    all_ids = all_ids[all_ids.isin(decisions.index)]
    quiet = all_ids[(flag[all_ids.index] == "ok").to_numpy()]
    unusable = quiet[quiet.map(decisions) == "split"]
    if not unusable.empty:
        raise ValueError(f"Marked split, but there is no large move: {', '.join(unusable)}.")
    quiet = quiet[quiet.map(decisions) != "bad_tick"]  # The good end of a bad run.
    flag[quiet.index] = quiet.map(decisions).astype(str) + "_reviewed"

    # Each NAV is multiplied by every split that comes after it.
    step = pd.Series(1.0, index=nav.index)
    splits = breaks[breaks["split_factor"].notna()]
    step[position[splits["row_id"]].to_numpy()] = splits["split_factor"].to_numpy()
    factor = pd.Series(1.0, index=nav.index)
    for _, steps in step[nav["scheme_code"].isin(splits["scheme_code"])].groupby(
        nav["scheme_code"]
    ):
        factor[steps.index] = steps[::-1].cumprod().shift(fill_value=1.0)[::-1]

    result = nav[["scheme_code", "date"]].assign(
        nav_raw=nav["nav"], adjustment_factor=factor, quality_flag=flag
    )
    usable = ~flag.isin(["no_nav", "bad_tick_auto", "bad_tick_reviewed"])
    result["nav_adj"] = (nav["nav"] * factor).where(usable)

    trail = breaks[[
        "row_id", "scheme_code", "scheme_name", "amc", "category", "date", "nav_before",
        "nav_after", "ratio", "split_factor", "action",
    ]]  # fmt: skip
    if len(bad):
        ticks = affected.loc[bad.index].rename(columns={"nav": "nav_after"}).assign(action=bad)
        trail = pd.concat([trail, ticks[[c for c in trail.columns if c in ticks]]])
    trail = trail.sort_values(["date", "amc", "scheme_code"], ignore_index=True)
    trail["reviewed"] = trail["action"].str.endswith("_reviewed")
    return result[OUTPUT_COLUMNS], trail


def main() -> None:
    """Adjust the AMFI history and save the result with its trail."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    adjusted, trail = adjust(load_history(), load_decisions())
    try:
        OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        adjusted.astype({"quality_flag": "category"}).to_parquet(OUTPUT_FILE, index=False)
        trail.to_csv(TRAIL_FILE, index=False, float_format="%.6f", lineterminator="\n")
    except OSError:
        logger.exception("Could not save the adjusted NAVs")
        raise
    logger.info("Saved %s NAVs and %s large moves", len(adjusted), len(trail))
    for action, count in trail["action"].value_counts().items():
        logger.info("  %s: %s", action, count)
    waiting = trail[trail["action"] == "needs_review"]
    open_funds = waiting.loc[waiting["category"] != UNKNOWN_CATEGORY, "scheme_code"].nunique()
    if not trail["reviewed"].all():
        logger.warning(
            "NOT FINAL: %s of %s moves have no human decision. %s current funds still have an "
            "unexplained move.", (~trail["reviewed"]).sum(), len(trail), open_funds,
        )


if __name__ == "__main__":
    main()
