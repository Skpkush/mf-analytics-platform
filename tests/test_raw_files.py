"""Check that new downloads are added to the old files correctly."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from scripts.ingestion import fetch_amfi_nav
from scripts.ingestion.raw_files import keep_dropped_prices, load_nav_history

COLUMNS = ["scheme_code", "date", "nav"]


def _navs(*rows: tuple[str, str, float]) -> pd.DataFrame:
    """Build NAV rows from (scheme code, date, NAV)."""
    table = pd.DataFrame(rows, columns=COLUMNS)
    return table.assign(date=pd.to_datetime(table["date"]))


OLD = _navs(("1", "2026-05-28", 10.0), ("1", "2026-05-29", 11.0), ("2", "2026-05-29", 5.0))
NEW = _navs(("1", "2026-05-29", 11.5), ("1", "2026-06-01", 12.0))


def _save(folder: Path) -> None:
    OLD.to_parquet(folder / "amfi_nav_history_20260601.parquet", index=False)
    NEW.to_parquet(folder / "amfi_nav_history_20261228.parquet", index=False)


def test_newer_file_wins_and_no_row_is_lost(tmp_path: Path) -> None:
    """A corrected NAV replaces the old one. Funds missing from the new file stay."""
    _save(tmp_path)
    table = load_nav_history(tmp_path, COLUMNS).sort_values(["scheme_code", "date"])
    assert table["nav"].tolist() == [10.0, 11.5, 12.0, 5.0]


def test_missing_history_is_an_error(tmp_path: Path) -> None:
    """No file must not look like no NAVs."""
    with pytest.raises(FileNotFoundError):
        load_nav_history(tmp_path, COLUMNS)


def test_loading_the_same_days_again_adds_nothing() -> None:
    """Only new and corrected NAVs are saved."""
    assert fetch_amfi_nav.only_new_rows(OLD, OLD).empty
    added = fetch_amfi_nav.only_new_rows(pd.concat([OLD, NEW.tail(1)]), OLD)
    assert added["nav"].tolist() == [12.0]
    assert fetch_amfi_nav.only_new_rows(NEW, OLD)["nav"].tolist() == [11.5, 12.0]


def test_raw_files_are_never_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second run on the same day stops instead of replacing the file."""
    monkeypatch.setattr(fetch_amfi_nav, "DATA_RAW", tmp_path)
    fetch_amfi_nav.save_parquet(OLD, "amfi_nav_history")
    with pytest.raises(FileExistsError):
        fetch_amfi_nav.save_parquet(NEW, "amfi_nav_history")


def test_history_requests_cover_every_day_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """No day is skipped, and the last request is never just a weekend."""
    asked: list[tuple[datetime, datetime]] = []

    def answer(start: datetime, end: datetime) -> str:
        asked.append((start, end))
        return (
            "Scheme Code;Scheme Name;Net Asset Value;Date\n"
            f"1;A Fund;10;{start:%d-%b-%Y}\n"
        )

    monkeypatch.setattr(fetch_amfi_nav, "fetch_history_text", answer)
    monkeypatch.setattr(fetch_amfi_nav.time, "sleep", lambda seconds: None)
    for last in (datetime(2026, 6, 3), datetime(2026, 6, 17), datetime(2026, 7, 19)):
        asked.clear()
        fetch_amfi_nav.fetch_amfi_historical(datetime(2026, 6, 1), last)
        assert asked[0][0] == datetime(2026, 6, 1)
        assert asked[-1][1] == last
        gaps = {(later[0] - earlier[1]).days for earlier, later in zip(asked, asked[1:])}
        assert gaps <= {1}
        assert len(asked) == 1 or (asked[-1][1] - asked[-1][0]).days >= 7


def test_prices_that_yahoo_dropped_are_kept() -> None:
    """Old rows stay only from before the new download starts for that ticker."""
    earlier = _navs(("A", "2026-05-01", 1.0), ("A", "2026-05-28", 2.0), ("B", "2026-05-28", 9.0))
    new = _navs(("A", "2026-05-27", 1.9), ("A", "2026-06-01", 3.0))
    earlier, new = (table.rename(columns={"scheme_code": "ticker"}) for table in (earlier, new))
    result = keep_dropped_prices(new, earlier)
    assert list(zip(result["ticker"], result["nav"])) == [
        ("A", 1.0), ("A", 1.9), ("A", 3.0), ("B", 9.0)
    ]
