"""Join the dated files in data/raw, so a new download only holds the new days.

GitHub refuses files above 100 MB, and the full history is already 56 MB. So each load adds
a small file instead of a new full copy. When two files hold the same day, the newer file
wins, because AMFI sometimes corrects a NAV. dbt follows the same rule in
stg_amfi__nav_history.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

HISTORY_PATTERN = "amfi_nav_history_*.parquet"
NAV_KEY = ["scheme_code", "date"]


def load_nav_history(folder: Path, columns: Sequence[str]) -> pd.DataFrame:
    """Load every AMFI history file as one table.

    Args:
        folder: The data/raw folder.
        columns: Columns to read. Must include `scheme_code` and `date`.

    Returns:
        One row per scheme and date.

    Raises:
        FileNotFoundError: If there is no history file.
    """
    files = sorted(folder.glob(HISTORY_PATTERN))  # Names end in a date, so the newest is last.
    if not files:
        raise FileNotFoundError(f"No file matches {HISTORY_PATTERN} in {folder}.")
    tables = [pd.read_parquet(path, columns=list(columns)) for path in files]
    # Only days that a newer file can hold are compared, because the full table is large.
    for position, table in enumerate(tables[:-1]):
        newer = pd.concat([later[NAV_KEY] for later in tables[position + 1:]])
        overlap = table[table["date"] >= newer["date"].min()]
        replaced = pd.MultiIndex.from_frame(overlap[NAV_KEY]).isin(
            pd.MultiIndex.from_frame(newer)
        )
        tables[position] = table.drop(index=overlap.index[replaced])
    return pd.concat(tables, ignore_index=True)


def keep_dropped_prices(new: pd.DataFrame, earlier: pd.DataFrame) -> pd.DataFrame:
    """Add back old Yahoo prices that a new download no longer has.

    Yahoo sometimes cuts a ticker's history: in December 2026 it sent only 96 days for two
    SBI ETFs. Rows from before a ticker's first new date are kept from the earlier file.

    Args:
        new: The new download, with ticker and date columns.
        earlier: The previous Yahoo file.

    Returns:
        The new rows, plus the kept ones, sorted by ticker and date.
    """
    first = earlier["ticker"].map(new.groupby("ticker")["date"].min())
    kept = earlier[first.isna() | (earlier["date"] < first)]
    return pd.concat([new, kept], ignore_index=True).sort_values(
        ["ticker", "date"], ignore_index=True
    )
