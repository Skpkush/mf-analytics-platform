"""Check that the app's charts stay readable."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "streamlit"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from utils import charts, snapshot  # noqa: E402

MAX_BUBBLE_PX = 30


@pytest.fixture(scope="module")
def perf() -> pd.DataFrame:
    """Return the metrics the live Risk page uses."""
    return snapshot.fund_performance()


def _legend_charts(perf: pd.DataFrame) -> list[go.Figure]:
    schedule = pd.DataFrame({"year": [1, 2], "invested": [1, 2], "value": [1, 3]})
    scenarios = pd.DataFrame({"label": ["A", "B"], "invested": [1, 1], "maturity": [2, 3]})
    cloud = pd.DataFrame({"vol": [1, 2], "ret": [1, 2], "sharpe": [0.5, 1]})
    return [
        charts.sip_growth_chart(schedule),
        charts.scenario_compare_chart(scenarios),
        charts.risk_return_scatter(perf),
        charts.frontier_scatter(cloud, current=(1.0, 1.0)),
    ]


def test_legend_sits_below_the_plot(perf: pd.DataFrame) -> None:
    for fig in _legend_charts(perf):
        legend = fig.layout.legend
        assert (legend.yref, legend.y, legend.yanchor) == ("container", 0, "bottom")
        assert fig.layout.margin.b >= charts.LEGEND_MARGIN


def test_only_the_two_funds_with_missing_prices_have_no_risk_figures(perf: pd.DataFrame) -> None:
    """Yahoo has no prices for these two from June to mid-July 2026."""
    missing = set(perf.loc[perf["std_dev_1y"].isna(), "scheme_code"])
    assert missing == {"SETFNIF50.NS", "SETFNIFBK.NS"}
    no_ratio = set(perf.loc[perf["sharpe_ratio"].isna(), "scheme_code"])
    assert no_ratio == missing | {"LIQUIDBEES.NS"}


def test_scatter_bubbles_stay_small(perf: pd.DataFrame) -> None:
    fig = charts.risk_return_scatter(perf)
    assert all(trace.marker.size <= MAX_BUBBLE_PX for trace in fig.data)
    assert sum(len(trace.x) for trace in fig.data) == perf["std_dev_1y"].notna().sum()


def test_scatter_labels_only_standouts(perf: pd.DataFrame) -> None:
    fig = charts.risk_return_scatter(perf)
    labels = {text for trace in fig.data for text in trace.text if text}
    assert perf.loc[perf["cagr_1y"].idxmax(), "scheme_code"] in labels
    assert perf.loc[perf["cagr_1y"].idxmin(), "scheme_code"] in labels
    assert len(labels) <= 3


def test_heatmap_leaves_out_liquid_funds(perf: pd.DataFrame) -> None:
    assert "Liquid" in set(perf["asset_class"]), "the test data should contain a liquid fund"
    heatmap = charts.sharpe_heatmap(perf).data[0]
    assert "Liquid" not in heatmap.y
    shown = (perf["asset_class"] != "Liquid") & perf["std_dev_1y"].notna()
    assert set(heatmap.x) == set(perf.loc[shown, "scheme_code"])


def test_risk_charts_handle_only_liquid_funds(perf: pd.DataFrame) -> None:
    liquid = perf[perf["asset_class"] == "Liquid"]
    charts.risk_return_scatter(liquid)
    charts.sharpe_heatmap(liquid)


def test_allocation_donut_has_no_legend() -> None:
    assert charts.allocation_pie({"A": 50.0, "B": 50.0}).layout.showlegend is False
