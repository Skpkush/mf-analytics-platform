"""Check the dated risk-free rate. The rates here are made up for the tests."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from scripts.analytics import risk_free_rate as rf

HEADER = "effective_date,annual_rate,source_url\n"
LINK = "https://example.com/release"
GOOD = f"2021-01-01,0.04,{LINK}\n2022-05-04,0.05,{LINK}\n"


def _file(folder: Path, rows: str) -> Path:
    path = folder / "rates.csv"
    path.write_text(HEADER + rows, encoding="utf-8")
    return path


def test_rate_changes_on_the_effective_date(tmp_path: Path) -> None:
    rates = rf.load_rates(_file(tmp_path, GOOD))
    days = ["2022-05-05", "2022-05-03", "2022-05-04", "2021-01-01", "2030-01-01"]
    dates = pd.Series(pd.to_datetime(days), index=[9, 8, 7, 6, 5])
    found = rf.rate_on(dates, rates)
    assert list(found) == [0.05, 0.04, 0.05, 0.04, 0.05]
    assert list(found.index) == [9, 8, 7, 6, 5]


def test_dates_saved_by_excel_are_read_day_first(tmp_path: Path) -> None:
    rates = rf.load_rates(_file(tmp_path, f"04-05-2022,0.05,{LINK}\n"))
    assert rates.loc[0, "effective_date"] == pd.Timestamp("2022-05-04")


def test_date_before_the_first_rate_is_refused(tmp_path: Path) -> None:
    rates = rf.load_rates(_file(tmp_path, GOOD))
    with pytest.raises(ValueError, match="first rate starts on 2021-01-01"):
        rf.rate_on(pd.Series([pd.Timestamp("2020-12-31")]), rates)


def test_missing_date_is_refused(tmp_path: Path) -> None:
    rates = rf.load_rates(_file(tmp_path, GOOD))
    with pytest.raises(ValueError, match="missing date"):
        rf.rate_on(pd.Series([pd.NaT]), rates)


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ("", "no rates yet"),
        (GOOD + f"2023-01-01,6.5,{LINK}\n", "line 4: the rate must be a decimal"),
        (f"2021-01-01,,{LINK}\n", "line 2: the rate must be a decimal"),
        ("2021-01-01,0.04,\n", "line 2: source_url needs a web link"),
        (f"1 Jan 2021,0.04,{LINK}\n", "line 2: the date is not"),
        (GOOD + f"2022-05-04,0.06,{LINK}\n", "line 4: the date must be later"),
        (GOOD + f"2021-06-01,0.06,{LINK}\n", "line 4: the date must be later"),
    ],
)
def test_bad_files_are_refused(tmp_path: Path, rows: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        rf.load_rates(_file(tmp_path, rows))


def test_missing_column_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "rates.csv"
    path.write_text("effective_date,rate\n2021-01-01,0.04\n", encoding="utf-8")
    with pytest.raises(ValueError, match="annual_rate, source_url"):
        rf.load_rates(path)


def test_project_file_has_the_right_columns() -> None:
    assert list(pd.read_csv(rf.RATE_FILE).columns) == rf.COLUMNS


def test_project_rates_load_and_cover_the_nav_history() -> None:
    rates = rf.load_rates()
    assert rates["effective_date"].iloc[0] <= pd.Timestamp("2021-05-31")
    assert rates["source_url"].str.startswith("https://www.rbi.org.in/").all()
