"""Check that every script and the app take their metrics from fund_metrics.py."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.analytics import fund_metrics as fm
from scripts.analytics.metrics_market import compute_beta_alpha
from scripts.analytics.metrics_returns import compute_returns_for_fund
from scripts.analytics.metrics_risk import compute_risk_for_fund
from scripts.analytics.metrics_risk_adjusted import compute_risk_adjusted_for_fund
from scripts.etl.build_marts import build_fct_fund_metrics, combine_navs, fund_key

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "streamlit"))

from utils import metrics as app_metrics  # noqa: E402

ALLOWED = {"fund_metrics.py", "risk_free_rate.py"}
FILES = [
    path
    for folder in ("scripts", "streamlit")
    for path in (PROJECT_ROOT / folder).rglob("*.py")
    if path.name not in ALLOWED
]
OWN_FORMULAS = {"cummax", "linregress"}
FLAT_RATES = {0.065, 6.5}


def _problems(source: str) -> list[str]:
    """List signs that a file defines its own metric or risk-free rate."""
    found = []
    for node in ast.walk(ast.parse(source)):
        name = getattr(node, "attr", None) or getattr(node, "id", None)
        if name in OWN_FORMULAS:
            found.append(f"line {node.lineno}: {name}")
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "sqrt":
            text = ast.unparse(node)
            if "252" in text or "TRADING_DAYS" in text:
                found.append(f"line {node.lineno}: {text}")
        if isinstance(node, ast.Assign):
            targets = " ".join(ast.unparse(target) for target in node.targets)
            value = node.value.value if isinstance(node.value, ast.Constant) else None
            if value in FLAT_RATES or (value == 252 and "TRADING" in targets):
                found.append(f"line {node.lineno}: {targets} = {value}")
    return found


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_no_file_defines_its_own_metrics(path: Path) -> None:
    assert _problems(path.read_text(encoding="utf-8-sig")) == []


@pytest.mark.parametrize(
    "source",
    ["RISK_FREE_RATE = 6.5", "TRADING_DAYS = 252", "v = r.std() * np.sqrt(TRADING_DAYS)",
     "d = p / p.cummax() - 1", "slope = linregress(x, y)"],
)
def test_the_check_catches_a_second_definition(source: str) -> None:
    assert _problems(source)


def _series(seed: int) -> pd.Series:
    dates = pd.bdate_range("2021-01-01", "2026-05-27")
    moves = np.random.default_rng(seed).normal(0.0004, 0.01, len(dates))
    return pd.Series(100 * np.cumprod(1 + moves), index=dates)


def test_database_scripts_return_the_module_values_in_percent() -> None:
    fund, nifty = _series(1), _series(2)
    rates = fm.risk_free_rates(nifty.index)
    row = fm.calculate_metrics(fund.to_frame("fund"), nifty, rates).loc["fund"]
    beta, alpha = compute_beta_alpha(fund, nifty)
    assert beta == pytest.approx(row["beta"], abs=1e-4)
    assert alpha == pytest.approx(row["alpha"] * 100, abs=1e-4)
    _, values = fm.metrics_for_fund(fund, nifty)
    assert values["cagr_3y"] == pytest.approx(row["cagr_3y"] * 100, abs=1e-4)
    assert values["sharpe"] == pytest.approx(row["sharpe"], abs=1e-4)

    # Without a benchmark, the scripts use the saved Nifty 50 file.
    as_of, saved = fm.metrics_for_fund(fund)
    assert compute_returns_for_fund(fund)[1]["cagr_5y"] == saved["cagr_5y"]
    assert compute_risk_for_fund(fund) == (
        as_of, {"std_dev_1y": saved["volatility_1y"], "max_drawdown": saved["max_drawdown_3y"]}
    )
    ratios = compute_risk_adjusted_for_fund(fund, saved["cagr_1y"], beta)
    assert ratios["sortino_ratio"] == saved["sortino"]


def test_short_or_old_history_gives_none() -> None:
    _, values = fm.metrics_for_fund(_series(1)[-30:], _series(2))
    assert set(values.values()) == {None}
    old = pd.Series([10.0, 11.0], index=pd.to_datetime(["2015-01-01", "2015-01-02"]))
    assert set(fm.metrics_for_fund(old)[1].values()) == {None}


def test_app_data_has_no_ratios_for_the_liquid_etf() -> None:
    series = {"^NSEI": _series(2), "NIFTYBEES.NS": _series(1), "LIQUIDBEES.NS": _series(3)}
    names = {"^NSEI": "Nifty 50", "NIFTYBEES.NS": "Nifty BeES", "LIQUIDBEES.NS": "Liquid BeES"}
    yahoo = pd.concat([
        pd.DataFrame({
            "ticker": code, "name": names[code], "date": nav.index, "nav": nav.to_numpy(),
            "source": "yahoo_benchmark" if code == "^NSEI" else "yahoo_etf",
        })
        for code, nav in series.items()
    ])
    amfi = pd.DataFrame(columns=["scheme_code", "date", "nav_adj", "quality_flag"])
    funds = pd.DataFrame({"scheme_name": pd.Series(names), "category": ""})
    latest = pd.DataFrame(index=funds.index)
    navs = combine_navs(amfi, yahoo)
    navs = navs.astype({"date": "datetime64[us]", "nav_adj": float})
    perf = build_fct_fund_metrics(navs, funds, latest, series["^NSEI"])
    perf.index = perf["fund_key"].map({fund_key(code): code for code in names})
    ratios = ["sharpe", "sortino", "treynor"]
    assert perf.loc["LIQUIDBEES.NS", ratios].isna().all()
    assert perf.loc["NIFTYBEES.NS", ratios].notna().all()
    assert perf.loc["^NSEI", "beta"] == pytest.approx(1)
    assert not perf["is_metric_eligible"].any()


def test_app_mix_chart_uses_the_average_rbi_rate() -> None:
    prices = pd.DataFrame({"a": _series(1), "b": _series(2)})
    mixes = app_metrics.efficient_frontier(prices, n_samples=5)
    rate = fm.average_risk_free_rate(prices.index[1:]) * 100
    expected = (mixes["ret"] - rate) / mixes["vol"]
    assert mixes["sharpe"].tolist() == pytest.approx(expected.tolist(), abs=1e-3)
