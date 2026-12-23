"""Tests for the NAV adjustment, using small made-up funds."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from scripts.transformation.adjust_nav import adjust, load_decisions

NONE = pd.Series(dtype=object)


def _fund(navs: list[float], code: str = "1") -> pd.DataFrame:
    return pd.DataFrame({
        "scheme_code": code, "scheme_name": f"Fund {code}", "amc": "Test AMC",
        "category": "Equity", "date": pd.date_range("2024-01-01", periods=len(navs)), "nav": navs,
    })


def _decide(value: str, day: int, code: str = "1") -> pd.Series:
    return pd.Series({f"{code}_202401{day:02d}": value})


def test_ten_for_one_split_keeps_the_latest_nav() -> None:
    result, trail = adjust(_fund([500.0] * 7 + [50.5] * 7), NONE)
    assert result["nav_adj"].tolist() == pytest.approx([50.0] * 7 + [50.5] * 7)
    assert result["nav_raw"].tolist() == [500.0] * 7 + [50.5] * 7
    assert result["adjustment_factor"].tolist() == pytest.approx([0.1] * 7 + [1.0] * 7)
    assert result.loc[7, "quality_flag"] == "split_auto"
    assert trail["action"].tolist() == ["split_auto"]
    assert not trail["reviewed"].any()


def test_two_splits_in_one_fund_are_combined() -> None:
    result, _ = adjust(_fund([1000.0] * 7 + [100.0] * 7 + [20.0] * 7), NONE)
    assert result["nav_adj"].tolist() == pytest.approx([20.0] * 21)
    assert result.loc[0, "adjustment_factor"] == pytest.approx(0.02)
    assert result.loc[10, "adjustment_factor"] == pytest.approx(0.2)


def test_consolidation_raises_earlier_navs() -> None:
    result, _ = adjust(_fund([100.0] * 7 + [1000.0] * 7), NONE)
    assert result["nav_adj"].tolist() == pytest.approx([1000.0] * 14)


def test_halving_waits_for_a_decision() -> None:
    history = _fund([100.0] * 7 + [50.0] * 7)
    result, trail = adjust(history, NONE)
    assert result["nav_adj"].tolist() == result["nav_raw"].tolist()
    assert trail["action"].tolist() == ["needs_review"]
    real, _ = adjust(history, _decide("real", 8))
    assert real["nav_adj"].tolist() == real["nav_raw"].tolist()
    assert real.loc[7, "quality_flag"] == "real_reviewed"
    split, trail = adjust(history, _decide("split", 8))
    assert split["nav_adj"].tolist() == pytest.approx([50.0] * 14)
    assert trail["reviewed"].all()


def test_bad_price_gets_no_adjusted_nav() -> None:
    result, trail = adjust(_fund([100.0] * 7 + [10.0] * 2 + [101.0] * 7), NONE)
    assert result["nav_adj"].isna().tolist() == [False] * 7 + [True] * 2 + [False] * 7
    assert result["nav_raw"].notna().all()
    assert (result["adjustment_factor"] == 1).all()
    assert trail["action"].tolist() == ["bad_tick_auto"] * 2


def test_fund_without_large_moves_is_unchanged() -> None:
    result, trail = adjust(_fund([100.0, 101.0, 95.0, 110.0]), NONE)
    assert result["nav_adj"].tolist() == result["nav_raw"].tolist()
    assert (result["quality_flag"] == "ok").all()
    assert trail.empty


@pytest.mark.parametrize("decision", ["real", "exclude"])
def test_decision_overrides_automatic_split(decision: str) -> None:
    result, trail = adjust(_fund([500.0] * 7 + [50.0] * 7), _decide(decision, 8))
    assert result["nav_adj"].tolist() == result["nav_raw"].tolist()
    assert trail["action"].tolist() == [f"{decision}_reviewed"]


def test_decision_overrides_automatic_bad_price() -> None:
    history = _fund([100.0] * 7 + [10.0] * 2 + [100.0] * 7)
    kept, trail = adjust(history, _decide("real", 8))
    assert kept["nav_adj"].notna().all()
    assert trail["action"].tolist() == ["real_reviewed", "needs_review"]
    removed, _ = adjust(history, _decide("bad_tick", 8))
    assert removed.loc[7:8, "quality_flag"].tolist() == ["bad_tick_reviewed"] * 2


def test_smaller_bad_price_can_be_decided() -> None:
    history = _fund([100.0] * 7 + [70.0] + [100.0] * 7)
    both = pd.concat([_decide("bad_tick", 8), _decide("bad_tick", 9)])
    result, _ = adjust(history, both)
    assert result.index[result["nav_adj"].isna()].tolist() == [7]


def test_one_split_does_not_change_another_fund() -> None:
    history = pd.concat([_fund([500.0] * 7 + [50.0] * 7), _fund([30.0] * 14, "2")])
    result, _ = adjust(history, NONE)
    assert (result.loc[result["scheme_code"] == "2", "nav_adj"] == 30).all()


def test_top_return_decision_is_flagged() -> None:
    result, _ = adjust(_fund([100.0, 101.0, 102.0]), _decide("exclude", 2))
    assert result["quality_flag"].tolist() == ["ok", "exclude_reviewed", "ok"]


def test_zero_nav_gets_no_adjusted_nav() -> None:
    result, _ = adjust(_fund([100.0, 0.0, 101.0]), NONE)
    assert result["quality_flag"].tolist() == ["ok", "no_nav", "ok"]
    assert pd.isna(result.loc[1, "nav_adj"])


@pytest.mark.parametrize(
    ("decisions", "message"),
    [
        (_decide("split", 3), "no large move"),
        (_decide("real", 30), "No NAV matches"),
        (_decide("bad_tick", 8), "does not go back"),
        (_decide("split", 8), "not near any split factor"),
    ],
)
def test_decisions_that_do_not_fit_are_refused(decisions: pd.Series, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        adjust(_fund([100.0] * 7 + [70.0] * 7), decisions)


def test_decision_file_ignores_blanks_and_refuses_typos(tmp_path: Path) -> None:
    path = tmp_path / "decisions.csv"
    path.write_text("row_id,decision\n1_20240101,\n2_20240101, Split \n", encoding="utf-8")
    assert load_decisions(path).to_dict() == {"2_20240101": "split"}
    path.write_text("row_id,decision\n1_20240101,spilt\n", encoding="utf-8")
    with pytest.raises(ValueError, match="spilt"):
        load_decisions(path)
    path.write_text("row_id,decision\n1_1,real\n1_1,split\n", encoding="utf-8")
    with pytest.raises(ValueError, match="repeats row_id"):
        load_decisions(path)
    assert load_decisions(tmp_path / "missing.csv").empty
