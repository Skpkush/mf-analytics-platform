"""Check the written results against the output files, and the high-return review."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.analysis.review_high_returns import assign_group, keep_decisions, review_table

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ANALYSIS = PROJECT_ROOT / "docs" / "analysis"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("−", "-").replace("*", "")


@pytest.mark.parametrize("path", [PROJECT_ROOT / "README.md", ANALYSIS / "moderate_risk/README.md"])
def test_walk_forward_table_matches_the_results(path: Path) -> None:
    summary = json.loads((ANALYSIS / "moderate_risk/summary.json").read_text(encoding="utf-8"))
    test = summary["walk_forward"]
    text = _text(path)
    for label, who in (("This shortlist", "shortlist"), ("Same-category peers", "peer"),
                       ("Top 5 by last year's return", "chaser")):
        row = f"| {label} | {test[f'{who}_return_pct']:.2f}% | {test[f'{who}_drawdown_pct']:.2f}% |"
        assert row in text


def test_shortlist_readme_matches_the_results() -> None:
    text = _text(ANALYSIS / "moderate_risk/README.md")
    funds = pd.read_csv(ANALYSIS / "moderate_risk/shortlist.csv")
    for fund in funds.itertuples():
        numbers = (f"| {fund.cagr * 100:.1f}% | {fund.volatility * 100:.1f}% "
                   f"| {fund.max_drawdown * 100:.1f}% | {fund.beta:.2f} |")
        assert numbers in text, fund.scheme_name


def test_trend_readme_matches_the_results() -> None:
    text = _text(ANALYSIS / "trend_backtest/README.md")
    summary = json.loads((ANALYSIS / "trend_backtest/summary.json").read_text(encoding="utf-8"))
    for days in (30, 60, 90):
        row = summary["horizons"][f"{days}d"]
        numbers = [f"{row[key]:.2f}%" for key in ("mape_prophet", "mape_no_change", "mape_drift")]
        numbers += [f"{row[key]:.1f}%" for key in (
            "band_coverage_pct", "direction_hit_pct", "always_up_hit_pct")]
        assert f"| {days} days | " + " | ".join(numbers) + " |" in text


def _review() -> pd.DataFrame:
    metrics = pd.DataFrame({
        "as_of_date": pd.Timestamp("2026-05-27"),
        "scheme_name": ["A Silver ETF", "B Silver ETF", "C Silver ETF", "Low Fund", "Closed Gold"],
        "return_1y": [1.60, 1.62, 2.50, 0.10, 0.60],
        "is_metric_eligible": [True, True, True, True, False],
    }, index=pd.Index(["1", "2", "3", "4", "5"], name="scheme_code"))
    adjusted = pd.DataFrame({"scheme_code": ["1", "2"], "adjustment_factor": [0.1, 1.0]})
    return review_table(metrics, adjusted)


def test_review_lists_only_comparable_high_returns() -> None:
    table = _review()
    assert set(table.index) == {"1", "2", "3"}
    assert table["split_adjusted"].to_dict() == {"1": True, "2": False, "3": False}
    assert table.loc["3", "suggestion"] == "look closer"
    assert table.loc["1", "suggestion"].startswith("real")
    assert (table["decision"] == "").all()


def test_rerun_keeps_saved_decisions() -> None:
    saved = pd.DataFrame({"decision": ["real"], "decision_note": ["checked"]}, index=["2"])
    out = keep_decisions(_review(), saved)
    assert out.loc["2", ["decision", "decision_note"]].tolist() == ["real", "checked"]
    assert out.loc["1", "decision"] == ""


def test_fund_groups() -> None:
    names = pd.Series(["X Gold and Silver FOF", "X Silver ETF", "X Gold Fund", "X NASDAQ 100",
                       "Kotak US Specific Equity", "Industrial Trust"])
    assert assign_group(names).tolist() == [
        "Gold and silver", "Silver", "Gold", "Nasdaq and US", "Nasdaq and US",
        "Other overseas and thematic"]
