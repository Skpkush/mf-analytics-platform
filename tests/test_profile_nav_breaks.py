"""Tests for the NAV break profile, using small made-up funds."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analysis.profile_nav_breaks import (  # noqa: E402
    find_breaks,
    gold_five_year,
    growth,
    nearest_split,
    top_returns,
)


def make_history(navs: list[float], code: str = "1", name: str = "Test Fund") -> pd.DataFrame:
    """Build a daily history for one fund."""
    return pd.DataFrame({
        "scheme_code": code,
        "scheme_name": name,
        "amc": "Test AMC",
        "category": "Open Ended Schemes(Other Scheme - Gold ETF)",
        "date": pd.date_range("2021-01-01", periods=len(navs)),
        "nav": navs,
    })


def test_ten_for_one_split_is_split_like() -> None:
    breaks = find_breaks(make_history([500.0] * 6 + [50.2] * 8))
    assert len(breaks) == 1
    row = breaks.iloc[0]
    assert (row["nav_before"], row["nav_after"]) == (500.0, 50.2)
    assert row["nearest_split_factor"] == "1/10"
    assert row["held_5_nav_dates"] == "yes"
    assert row["looks_like_split"]


def test_consolidation_is_split_like() -> None:
    row = find_breaks(make_history([10.0] * 6 + [100.0] * 8)).iloc[0]
    assert row["nearest_split_factor"] == "10"
    assert row["looks_like_split"]


def test_bad_tick_is_never_split_like() -> None:
    breaks = find_breaks(make_history([100.0] * 8 + [10.0] + [100.0] * 8))
    assert list(breaks["held_5_nav_dates"]) == ["no", "yes"]
    assert list(breaks["returns_to_earlier_level"]) == [False, True]
    assert not breaks["looks_like_split"].any()


def test_real_fall_is_not_split_like() -> None:
    row = find_breaks(make_history([100.0] * 6 + [70.0] * 8)).iloc[0]
    assert row["held_5_nav_dates"] == "yes"
    assert not row["looks_like_split"]


def test_move_on_last_day_is_too_early() -> None:
    row = find_breaks(make_history([100.0] * 8 + [10.0])).iloc[0]
    assert row["held_5_nav_dates"] == "too early"
    assert not row["looks_like_split"]


def test_move_just_before_a_fund_closes_is_marked() -> None:
    closed = make_history([100.0] * 8 + [10.0], "1")
    live = make_history([50.0] * 60, "2")
    row = find_breaks(pd.concat([closed, live])).iloc[0]
    assert row["held_5_nav_dates"] == "fund history ends"


def test_zero_nav_gives_no_ratio_and_no_break() -> None:
    assert find_breaks(make_history([10.0] * 4 + [0.0] * 3 + [10.1] * 6)).empty


def test_calm_fund_and_fund_boundary_give_no_break() -> None:
    history = pd.concat([make_history([10.0] * 6, "1"), make_history([900.0] * 6, "2")])
    assert find_breaks(history).empty


def test_exactly_twenty_percent_is_not_a_break() -> None:
    assert find_breaks(make_history([100.0] * 6 + [120.0] * 6)).empty


@pytest.mark.parametrize(
    ("ratio", "label"), [(0.0101, "1/100"), (0.5, "1/2"), (5.1, "5"), (0.00099, "1/1000")]
)
def test_nearest_split(ratio: float, label: str) -> None:
    found, distance = nearest_split(ratio)
    assert found == label
    assert distance < 0.05


def test_one_year_growth_and_top_returns() -> None:
    history = make_history([100.0] * 300 + [150.0] * 100)
    assert growth(history, 1)["growth"].iloc[0] == pytest.approx(0.5)
    top = top_returns(history, find_breaks(history))
    assert top.loc[0, "return_1y"] == pytest.approx(0.5)
    assert top.loc[0, "breaks_in_window"] == 1
    assert top.loc[0, "split_like_breaks"] == 0


def test_gold_split_is_allowed_for() -> None:
    history = make_history([1000.0] * 900 + [20.0] * 1000)
    row = gold_five_year(history, find_breaks(history)).iloc[0]
    assert row["split_factors"] == "1/50"
    assert row["cagr_5y_raw"] < -0.5
    assert row["cagr_5y_split_adjusted"] == pytest.approx(0)
