"""Tests for the shortlist logic, bad-tick cleaning and the numbers of record."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics import build_metrics_manifest as manifest_builder  # noqa: E402
from scripts.analytics import moderate_risk_shortlist as shortlist  # noqa: E402
from scripts.etl.fund_labels import risk_tier  # noqa: E402
from scripts.transformation.adjust_nav import drop_bad_ticks  # noqa: E402


@pytest.mark.parametrize(
    ("name", "plan", "expected"),
    [
        ("DSP Regular Savings Fund - Direct Plan - Growth", "direct", True),
        ("Axis Hybrid Fund - Regular Plan - Growth", "direct", False),
        ("Axis Hybrid Fund - Regular Plan - Growth", "regular", True),
        ("Axis Hybrid Fund - Direct Plan - IDCW", "direct", False),
        ("Axis Hybrid Fund - Direct Plan - Bonus Option", "direct", False),
    ],
)
def test_is_plan_growth(name: str, plan: str, expected: bool) -> None:
    assert shortlist.is_plan_growth(name, plan) is expected


def test_extract_category_only_allows_open_ended_mandate() -> None:
    assert (
        shortlist.extract_category("Open Ended Schemes(Hybrid Scheme - Multi Asset Allocation)")
        == "Multi Asset"
    )
    assert shortlist.extract_category("Open Ended Schemes(Equity Scheme - Small Cap Fund)") is None
    assert shortlist.extract_category("Close Ended Schemes(Income)") is None
    # AMFI's names since mid-2026.
    renamed = "Open Ended Schemes(Hybrid Schemes - Multi Asset Allocation Fund)"
    assert shortlist.extract_category(renamed) == "Multi Asset"


def test_score_rewards_better_funds_on_every_metric() -> None:
    metrics = pd.DataFrame(
        {
            "consistency": [0.9, 0.2],
            "sortino": [2.0, 0.5],
            "max_drawdown": [-0.02, -0.10],
            "downside_capture": [0.2, 0.5],
        },
        index=["good", "bad"],
    )
    scores = shortlist.score_funds(metrics)
    assert scores["good"] == 100
    assert scores["good"] > scores["bad"]


def _basket_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build seven uncorrelated funds with a controllable mix of labels."""
    codes = [f"f{i}" for i in range(7)]
    gated = pd.DataFrame({"beta": [0.4] * 7}, index=codes)
    meta = pd.DataFrame(
        {
            "amc": ["A", "B", "C", "D", "E", "F", "A"],
            "category": ["x", "x", "x", "y", "y", "z", "z"],
        },
        index=codes,
    )
    rng = np.random.default_rng(1)
    returns = pd.DataFrame(rng.normal(size=(300, 7)), columns=codes)
    return gated, meta, returns


def test_baskets_respect_category_and_amc_limits() -> None:
    gated, meta, returns = _basket_inputs()
    baskets = shortlist.enumerate_baskets(gated, meta, returns)
    assert len(baskets) > 0
    for row in baskets:
        members = meta.iloc[row]
        assert members["amc"].is_unique
        assert members["category"].value_counts().max() <= shortlist.MAX_PER_CATEGORY


def test_baskets_respect_beta_band() -> None:
    gated, meta, returns = _basket_inputs()
    gated["beta"] = 0.10
    assert len(shortlist.enumerate_baskets(gated, meta, returns)) == 0


def test_baskets_respect_correlation_cap() -> None:
    gated, meta, returns = _basket_inputs()
    returns["f1"] = returns["f0"] * 2
    for row in shortlist.enumerate_baskets(gated, meta, returns):
        assert not {0, 1} <= set(row.tolist())


def test_best_basket_picks_highest_total_and_handles_no_basket() -> None:
    scores = pd.Series([1.0, 5.0, 9.0], index=["a", "b", "c"])
    baskets = np.array([[0, 1], [1, 2]])
    assert shortlist.best_basket(baskets, scores) == ["c", "b"]
    assert shortlist.best_basket(np.empty((0, 2), dtype=int), scores) == []


def test_drop_bad_ticks_removes_reversing_run_only() -> None:
    dates = pd.date_range("2024-01-01", periods=6)
    nav = pd.DataFrame(
        {
            "ticker": ["A"] * 6 + ["B"] * 6,
            "date": list(dates) * 2,
            "nav": [100, 101, 10, 11, 102, 103, 100, 200, 201, 202, 203, 204],  # B's jump lasts.
        }
    )
    cleaned = drop_bad_ticks(nav)
    assert cleaned[cleaned["ticker"] == "A"]["nav"].tolist() == [100, 101, 102, 103]
    assert len(cleaned[cleaned["ticker"] == "B"]) == 6


@pytest.mark.parametrize(
    ("volatility", "tier"),
    [(0.01, "Very Low"), (5, "Low"), (12.1, "Medium"), (26, "High"), (31, "Very High")],
)
def test_risk_tier_matches_view(volatility: float, tier: str) -> None:
    assert risk_tier(volatility) == tier


def test_readme_matches_manifest() -> None:
    manifest = json.loads(manifest_builder.MANIFEST_FILE.read_text(encoding="utf-8"))
    readme = manifest_builder.README_FILE.read_text(encoding="utf-8")
    assert manifest_builder.render_readme_block(manifest) in readme


def test_manifest_reconciles() -> None:
    manifest = json.loads(manifest_builder.MANIFEST_FILE.read_text(encoding="utf-8"))
    uni = manifest["universe"]
    assert uni["schemes_listed"] + uni["etfs"] + uni["benchmark_indices"] == uni["dim_fund_rows"]
    assert uni["schemes_live"] < uni["schemes_listed"]
    assert manifest["nav"]["history_rows_usable"] < manifest["nav"]["history_rows_raw"]
