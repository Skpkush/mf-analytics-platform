"""Check the suggested decisions for large NAV moves."""

from __future__ import annotations

import pandas as pd
import pytest

from scripts.analysis import suggest_nav_decisions as sd

BASE = {
    "scheme_code": 1, "scheme_name": "Fund - Growth", "amc": "A", "category": "ETF",
    "date": pd.Timestamp("2024-01-10"), "nav_before": 100.0, "nav_after": 70.0, "ratio": 0.7,
    "nearest_split_factor": "1/2", "distance_from_factor": 0.4, "held_5_nav_dates": "yes",
    "returns_to_earlier_level": False, "looks_like_split": False, "days_since_previous_nav": 1,
    "is_idcw": False, "is_segregated": False, "same_amc_breaks_that_day": 1,
}  # fmt: skip
SPLIT = {"ratio": 0.1, "nearest_split_factor": "1/10", "distance_from_factor": 0.004,
         "looks_like_split": True}  # fmt: skip
# An unrelated fund whose return is already explained, so it adds no row.
NO_TOP = pd.DataFrame({
    "scheme_code": [999], "return_1y": [1.0], "start_date": [pd.Timestamp("2023-01-10")],
    "breaks_in_window": [1], "largest_move_date": [pd.Timestamp("2024-01-10")],
    "largest_daily_move": [-0.3],
})


@pytest.mark.parametrize(
    ("change", "decision", "confidence"),
    [
        (SPLIT, "split", "high"),
        (SPLIT | {"distance_from_factor": 0.04}, "split", "medium"),
        (SPLIT | {"is_segregated": True}, "exclude", "high"),
        ({"days_since_previous_nav": 90}, "exclude", "medium"),
        ({"held_5_nav_dates": "fund history ends"}, "exclude", "medium"),
        ({"is_idcw": True}, "exclude", "medium"),
        ({"is_idcw": True, "ratio": 1.4}, "real", "low"),
        ({"returns_to_earlier_level": True, "held_5_nav_dates": "no"}, "bad_tick", "medium"),
        ({}, "real", "low"),
        ({"held_5_nav_dates": "no"}, "exclude", "low"),
    ],
)
def test_rules(change: dict, decision: str, confidence: str) -> None:
    review = sd.build_review(pd.DataFrame([BASE | change]), NO_TOP)
    assert list(review.loc[0, ["suggested_decision", "confidence"]]) == [decision, confidence]


@pytest.mark.parametrize(("amcs", "decision"), [(5, "real"), (4, "exclude")])
def test_silver_needs_several_amcs(amcs: int, decision: str) -> None:
    rows = [
        BASE | {"scheme_code": i, "scheme_name": "Silver ETF", "amc": str(i),
                "held_5_nav_dates": "no"}
        for i in range(amcs)
    ]  # fmt: skip
    review = sd.build_review(pd.DataFrame(rows), NO_TOP)
    assert set(review["suggested_decision"]) == {decision}


@pytest.mark.parametrize(("label", "value"), [("1/10", 0.1), ("10", 10.0), ("1/1000", 0.001)])
def test_factor_value(label: str, value: float) -> None:
    assert sd.factor_value(label) == pytest.approx(value)


def test_saved_review_covers_every_row_and_leaves_decisions_blank() -> None:
    review = pd.read_csv(sd.REVIEW_FILE)
    breaks, top = pd.read_csv(sd.BREAKS_FILE), pd.read_csv(sd.TOP_FILE)
    assert review["row_id"].is_unique
    assert (review["review_type"] == "large move").sum() == len(breaks)
    assert set(top["scheme_code"]) <= set(review["scheme_code"])
    assert review[["decision", "source_url"]].isna().all(axis=None)
    assert review["split_factor"].notna().equals(review["suggested_decision"] == "split")
