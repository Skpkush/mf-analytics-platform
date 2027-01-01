"""Tests for the metric definitions. NAVs and rates are made up."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.analytics import fund_metrics as fm

DATES = pd.bdate_range("2020-01-01", "2026-05-29")


def _nifty(seed: int = 1) -> pd.Series:
    moves = np.random.default_rng(seed).normal(0.0004, 0.01, len(DATES))
    return pd.Series(100 * np.cumprod(1 + moves), index=DATES)


def _rate(value: float = 0.05) -> pd.Series:
    return pd.Series(value, index=DATES)


def _build(navs: dict[str, pd.Series], names: dict[str, str] | None = None,
           flags: dict[str, str] | None = None, category: str = "Equity") -> pd.DataFrame:
    rows = [
        pd.DataFrame({"scheme_code": code, "date": nav.index, "nav_adj": nav.to_numpy(),
                      "quality_flag": "ok"})
        for code, nav in navs.items()
    ]
    adjusted = pd.concat(rows, ignore_index=True)
    for code, flag in (flags or {}).items():
        adjusted.loc[adjusted.index[adjusted["scheme_code"] == code][50], "quality_flag"] = flag
    funds = pd.DataFrame({
        "scheme_name": [(names or {}).get(code, "Fund - Growth") for code in navs],
        "category": category,
    }, index=list(navs))
    return fm.build_fund_metrics(adjusted, funds, _nifty(), _rate())


def test_ratios_match_a_hand_calculation() -> None:
    excess = pd.DataFrame({"a": [0.02, -0.01, 0.03, -0.02]})
    # Mean 0.005. Sample variance (0.015^2 + 0.015^2 + 0.025^2 + 0.025^2) / 3.
    sharpe = 0.005 / np.sqrt(0.0017 / 3) * np.sqrt(252)
    # All 4 days count: sqrt((0.01^2 + 0.02^2) / 4). Only negative days would divide by 2.
    sortino = 0.005 * 252 / (np.sqrt(0.0005 / 4) * np.sqrt(252))
    assert fm.sharpe_ratio(excess)["a"] == pytest.approx(sharpe)
    assert fm.sortino_ratio(excess)["a"] == pytest.approx(sortino)


def test_drawdown_and_returns_match_a_hand_calculation() -> None:
    prices = pd.DataFrame({"a": [100.0, 120.0, 90.0, np.nan, 99.0]})
    assert fm.max_drawdown(prices)["a"] == pytest.approx(-0.25)
    returns = fm.daily_returns(prices)["a"]
    assert returns.tolist()[1:3] == pytest.approx([0.2, -0.25])
    assert np.isnan(returns[3])
    assert returns[4] == pytest.approx(0.1)


def test_beta_matches_a_hand_calculation() -> None:
    market = pd.Series([0.01, -0.01, 0.02, -0.02])
    funds = pd.DataFrame({"half": market / 2 + 0.001, "gap": market * 2})
    funds.loc[1, "gap"] = np.nan
    assert fm.beta(funds, market).tolist() == pytest.approx([0.5, 2.0])


def test_steady_growth_gives_that_cagr() -> None:
    days = (DATES - DATES[0]).days.to_numpy()
    nav = pd.DataFrame({"a": 10 * 1.12 ** (days / 365.25)}, index=DATES)
    out = fm.calculate_metrics(nav, _nifty(), _rate()).loc["a"]
    assert out[["cagr_1y", "cagr_3y", "cagr_5y"]].tolist() == pytest.approx([0.12] * 3)
    assert out[["max_drawdown_1y", "max_drawdown_3y"]].tolist() == [0, 0]


def test_nifty_against_itself_has_beta_one_and_no_alpha() -> None:
    nifty = _nifty()
    rate = _rate()
    rate[DATES > "2024-06-01"] = 0.07  # A changing rate must cancel out too.
    out = fm.calculate_metrics(nifty.to_frame("nifty"), nifty, rate).loc["nifty"]
    assert out["beta"] == pytest.approx(1)
    assert out["alpha"] == pytest.approx(0, abs=1e-12)


def test_alpha_uses_the_average_rate_of_its_window() -> None:
    days = (DATES - DATES[0]).days.to_numpy()
    nav = pd.DataFrame({"a": 1.12 ** (days / 365.25)}, index=DATES)
    rate = pd.Series(np.linspace(0.04, 0.08, len(DATES)), index=DATES)
    nifty = _nifty()
    out = fm.calculate_metrics(nav, nifty, rate).loc["a"]
    start = DATES[DATES <= DATES[-1] - pd.DateOffset(years=3)][-1]
    years = (DATES[-1] - start).days / 365.25
    average = rate[DATES > start].mean()
    market = (nifty.iloc[-1] / nifty[start]) ** (1 / years) - 1
    expected = 0.12 - (average + out["beta"] * (market - average))
    assert out["alpha"] == pytest.approx(expected)


def test_short_history_gives_empty_values() -> None:
    nifty = _nifty()
    out = _build({"new": nifty[nifty.index > "2024-06-01"]}).loc["new"]
    assert pd.notna(out["cagr_1y"]) and pd.notna(out["sharpe"])
    assert out[["cagr_3y", "cagr_5y", "beta", "alpha", "max_drawdown_3y"]].isna().all()
    assert out["is_metric_eligible"]


def test_values_are_decimals_in_a_sensible_range() -> None:
    out = _build({str(seed): _nifty(seed) for seed in range(2, 12)})
    assert out["volatility_1y"].between(0.10, 0.25).all()
    for column in ("max_drawdown_1y", "max_drawdown_3y"):
        assert out[column].between(-1, 0).all()
    assert (out["max_drawdown_3y"] <= out["max_drawdown_1y"]).all()
    assert out["cagr_5y"].between(-1, 1).all()


def test_weekend_navs_change_nothing() -> None:
    nifty = _nifty()
    daily = nifty.reindex(pd.date_range(DATES[0], DATES[-1])).ffill()
    out = _build({"weekdays": nifty, "every_day": daily})
    metrics = out.drop(columns=["ineligible_reason", "as_of_date"]).astype(float)
    pd.testing.assert_series_equal(
        metrics.loc["weekdays"], metrics.loc["every_day"], check_names=False
    )


def test_eligibility_rules() -> None:
    nifty = _nifty()
    recent = nifty.index > "2025-06-15"
    navs = {
        "good": nifty, "etf": nifty, "closed": nifty[:"2026-01-01"], "idcw": nifty,
        "pool": nifty,
        "gappy": nifty[~(recent & (np.arange(len(nifty)) % 10 == 0))],
        "review": nifty, "excluded": nifty, "split": nifty,
    }
    names = {
        "idcw": "Fund - Growth & IDCW Payout",
        "pool": "Liquid Fund - Unclaimed Redemption Plan - Growth",
    }
    flags = {"review": "needs_review", "excluded": "exclude_reviewed", "split": "split_auto"}
    out = _build(navs, names, flags)
    assert out["ineligible_reason"].to_dict() == {
        "good": "", "etf": "", "split": "", "closed": "not live",
        "idcw": "not a growth plan or ETF", "pool": "not a growth plan or ETF",
        "gappy": "less than 95% of days in the last year",
        "review": "unresolved large move", "excluded": "unresolved large move",
    }
    assert out.loc["closed", ["cagr_1y", "sharpe"]].isna().all()


def test_etf_needs_no_growth_in_its_name() -> None:
    names = pd.Series(["Gold BeES", "Gold ETF FoF - Direct", "Gold Fund IDCW"])
    kinds = pd.Series(["Other Scheme - Gold ETF", "Other Scheme - FoF Domestic", "Gold ETF"])
    assert fm.is_growth_or_etf(names, kinds).tolist() == [True, False, False]


@pytest.mark.parametrize("name", ["X Liquid Fund - Growth", "X Overnight - Growth",
                                  "X Money Market Fund - Growth"])
def test_cash_funds_have_no_sharpe_or_sortino(name: str) -> None:
    out = _build({"cash": _nifty()}, {"cash": name}).loc["cash"]
    assert out[["sharpe", "sortino"]].isna().all()
    assert pd.notna(out["volatility_1y"])


def test_different_dates_are_refused() -> None:
    nifty = _nifty()
    with pytest.raises(ValueError, match="same dates"):
        fm.calculate_metrics(nifty.to_frame(), nifty[1:], _rate())


def test_latest_file_uses_the_date_in_the_name(tmp_path: Path) -> None:
    for name in ("nav_20260601.parquet", "nav_20251231.parquet", "nav_old.parquet"):
        (tmp_path / name).touch()
    assert fm.latest_file(tmp_path, "nav_*.parquet").name == "nav_20260601.parquet"
    with pytest.raises(FileNotFoundError):
        fm.latest_file(tmp_path, "other_*.parquet")
