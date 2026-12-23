"""
================================================================
Plotly chart builders
================================================================
Every figure here returns a go.Figure with the shared look applied
via _base_layout(). No Streamlit calls, so charts stay testable.

Colour rules: each asset class keeps one colour on every page, navy
marks the subject, grey is context, and red is only for falls.
================================================================
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd
import plotly.graph_objects as go
from plotly.colors import sample_colorscale

from .metrics import NAVY

if TYPE_CHECKING:  # Only a type hint: a real import would load database code on every page.
    from scripts.ml.nav_trend import TrendResult

INK = "#1B2A41"
MUTED = "#5B6778"
CONTEXT = "#B4BECC"
ACCENT = "#D9910A"
FALL = "#B3423A"
BAND_FILL = "rgba(91,103,120,0.16)"
GRID = "rgba(27,42,65,0.08)"
LAKH = 100_000
LABEL_ROOM = 0.35  # Share of the bar range kept free for labels left of negative bars.
# Checked for colour-blind readers with every pair compared. Marker shapes back them up.
ASSET_COLORS = {"Equity": "#2458A6", "Gold": ACCENT, "Index": "#A0527A", "Liquid": "#1A9E96"}
ASSET_SYMBOLS = {"Equity": "circle", "Gold": "diamond", "Index": "square", "Liquid": "triangle-up"}
BLUES = ["#DCE6F4", "#8FB0DC", "#2458A6", "#14305C"]
BUBBLE_SIZE = 14
LEGEND_MARGIN = 80  # Room under the plot for the axis title and legend.
# Volatility is close to zero for these, so their Sharpe ratio has no useful meaning.
NO_SHARPE_CLASSES = ("Liquid",)


def _base_layout(fig: go.Figure, height: int = 420, ytitle: str | None = None) -> go.Figure:
    """Apply the shared look to any figure."""
    fig.update_layout(
        height=height,
        margin=dict(
            l=10, r=10, t=44 if fig.layout.title.text else 12,
            b=LEGEND_MARGIN if len(fig.data) > 1 else 10,
        ),
        font=dict(color=INK),
        plot_bgcolor="white",
        paper_bgcolor="white",
        colorway=list(ASSET_COLORS.values()),
        legend=dict(
            orientation="h", yref="container", yanchor="bottom", y=0, xanchor="left", x=0,
        ),
        hovermode="x unified",
    )
    if fig.layout.title.text:  # Styling an empty title makes the browser print "undefined".
        fig.update_layout(title=dict(x=0, xanchor="left", font=dict(size=16, color=INK)))
    fig.update_xaxes(showgrid=False, zeroline=False, tickfont=dict(color=MUTED))
    fig.update_yaxes(
        showgrid=True, gridcolor=GRID, zeroline=False, title=ytitle, tickfont=dict(color=MUTED)
    )
    return fig


def _bar_layout(fig: go.Figure, rows: int) -> go.Figure:
    """Style labelled horizontal bars, which need no grid or value axis."""
    _base_layout(fig, height=max(150, 34 * rows + 60))
    fig.update_traces(
        marker_cornerradius=4, textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{text}<extra></extra>",
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(showgrid=False, ticksuffix="  ", automargin=True, tickfont=dict(color=INK))
    return fig.update_layout(hovermode="closest", bargap=0.35, margin=dict(r=48))


# ----------------------------------------------------------------
# NAV / forecast
# ----------------------------------------------------------------
def nav_line_chart(history: pd.DataFrame, title: str = "") -> go.Figure:
    """5-year NAV line from a [date, nav] DataFrame."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=history["date"], y=history["nav"], mode="lines",
        line=dict(color=NAVY, width=2), name="NAV",
    ))
    if title:
        fig.update_layout(title=title)
    return _base_layout(fig, ytitle="NAV (₹)")


def trend_chart(result: TrendResult, horizon_days: int, history_tail_days: int = 730) -> go.Figure:
    """Actual NAV, the fitted trend, and that trend extended as a scenario."""
    history = result.history
    start = history.index.max() - pd.Timedelta(days=history_tail_days)
    recent = history[history.index >= start]
    fitted = result.fitted[result.fitted["ds"] >= start]
    cutoff = history.index.max() + pd.Timedelta(days=horizon_days)
    forecast = result.forecast[result.forecast["ds"] <= cutoff]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=forecast["ds"], y=forecast["yhat_upper"], mode="lines",
        line=dict(width=0), showlegend=False, hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=forecast["ds"], y=forecast["yhat_lower"], mode="lines",
        line=dict(width=0), fill="tonexty", fillcolor=BAND_FILL,
        name=f"{result.interval_width:.0%} model band", hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=recent.index, y=recent.to_numpy(), mode="lines",
        line=dict(color=NAVY, width=2), name="Actual NAV",
    ))
    fig.add_trace(go.Scatter(
        x=fitted["ds"], y=fitted["trend"], mode="lines",
        line=dict(color=ACCENT, width=2), name="Fitted trend",
    ))
    fig.add_trace(go.Scatter(
        x=forecast["ds"], y=forecast["yhat"], mode="lines",
        line=dict(color=ACCENT, width=2, dash="dot"), name="Trend extended (scenario)",
    ))
    return _base_layout(fig, ytitle="NAV (₹)")


# ----------------------------------------------------------------
# Peer comparison
# ----------------------------------------------------------------
def peer_bar(peers: pd.DataFrame, metric: str, highlight: str, label: str) -> go.Figure:
    """Horizontal ranked bar of peers on `metric`, highlighting one fund."""
    d = peers.dropna(subset=[metric]).sort_values(metric)
    fig = go.Figure(go.Bar(
        x=d[metric], y=d["fund_name"], orientation="h",
        marker_color=[NAVY if c == highlight else CONTEXT for c in d["scheme_code"]],
        text=[f"{v:.1f}%" for v in d[metric]],
    ))
    fig.update_layout(title=label)
    _bar_layout(fig, len(d))
    low, high = min(d[metric].min(), 0), max(d[metric].max(), 0)
    if low < 0:
        fig.update_xaxes(range=[low - LABEL_ROOM * (high - low), high])
    return fig


def compare_bar(labels: list[str], values: list[float], title: str) -> go.Figure:
    """Compare a few percentages, with the first one highlighted.

    Args:
        labels: Row names, most important first.
        values: Percentages, in the same order.
        title: What is being compared.

    Returns:
        Horizontal bars. Falls grow to the right, so a shorter bar is a smaller fall.
    """
    fig = go.Figure(go.Bar(
        x=[abs(v) for v in values], y=labels, orientation="h",
        marker_color=[NAVY] + [CONTEXT] * (len(labels) - 1),
        text=[f"{v:.1f}%" for v in values],
    ))
    fig.update_layout(title=title)
    _bar_layout(fig, len(labels))
    return fig.update_yaxes(autorange="reversed")


# ----------------------------------------------------------------
# Risk dashboard
# ----------------------------------------------------------------
def risk_return_scatter(df: pd.DataFrame) -> go.Figure:
    """Volatility (x) vs CAGR (y), coloured by asset class.

    Only the standout funds are labelled. The rest show their name on hover.
    """
    d = df.dropna(subset=["std_dev_1y", "cagr_1y"]).copy()
    standouts = (
        {d["cagr_1y"].idxmax(), d["cagr_1y"].idxmin(), d["std_dev_1y"].idxmax()}
        if not d.empty else set()
    )
    d["label"] = [code if i in standouts else "" for i, code in d["scheme_code"].items()]
    d["sharpe_text"] = [
        "n/a" if pd.isna(v) or ac in NO_SHARPE_CLASSES else f"{v:.2f}"
        for v, ac in zip(d["sharpe_ratio"], d["asset_class"], strict=True)
    ]
    fig = go.Figure()
    for ac, grp in d.groupby("asset_class"):
        fig.add_trace(go.Scatter(
            x=grp["std_dev_1y"], y=grp["cagr_1y"], mode="markers+text",
            text=grp["label"], textposition="top left",
            customdata=grp[["fund_name", "sharpe_text"]],
            name=str(ac),
            marker=dict(
                size=BUBBLE_SIZE, color=ASSET_COLORS.get(ac), symbol=ASSET_SYMBOLS.get(ac),
                line=dict(color="white", width=2),
            ),
            hovertemplate=(
                "%{customdata[0]}<br>Volatility %{x:.1f}%<br>1Y return %{y:.1f}%"
                "<br>Sharpe %{customdata[1]}<extra></extra>"
            ),
        ))
    fig.update_layout(title="Risk and return")
    fig.update_xaxes(title="Volatility (%)")
    _base_layout(fig, ytitle="1Y return (%)")
    return fig.update_layout(hovermode="closest")


def sharpe_heatmap(df: pd.DataFrame) -> go.Figure:
    """Sharpe heatmap: asset_class (rows) × fund (cols).

    AMC dimension is intentionally not used — the metric-bearing funds carry
    no AMC, so asset_class × fund is the honest cross-tab. Liquid funds are
    left out: one value near -577 would hide every other difference.
    """
    d = df.dropna(subset=["sharpe_ratio"]).copy()
    d = d[~d["asset_class"].isin(NO_SHARPE_CLASSES)]
    pivot = d.pivot_table(
        index="asset_class", columns="scheme_code",
        values="sharpe_ratio", aggfunc="mean",
    )
    fig = go.Figure(go.Heatmap(
        z=pivot.to_numpy(), x=list(pivot.columns), y=list(pivot.index),
        colorscale=[[0, FALL], [0.5, "#EEF0F3"], [1, ASSET_COLORS["Equity"]]], zmid=0,
        xgap=2, ygap=2,
        colorbar=dict(title="Sharpe"),
        hovertemplate="%{y} · %{x}<br>Sharpe %{z:.2f}<extra></extra>",
    ))
    fig.update_layout(title="Sharpe ratio by fund")
    fig.update_xaxes(dtick=1)  # Name every fund, even when space is tight.
    return _base_layout(fig, height=420)


def drawdown_bar(df: pd.DataFrame) -> go.Figure:
    """Worst fall from a peak, largest first."""
    d = df.dropna(subset=["max_drawdown"]).sort_values("max_drawdown", ascending=False)
    fig = go.Figure(go.Bar(
        x=d["max_drawdown"].abs(), y=d["fund_name"], orientation="h", marker_color=FALL,
        text=[f"{round(v, 1) + 0.0:.1f}%" for v in d["max_drawdown"]]  # No "-0.0%",
    ))
    fig.update_layout(title="Worst fall from a peak")
    return _bar_layout(fig, len(d))


def beta_ladder(df: pd.DataFrame) -> go.Figure:
    """Beta against the Nifty 50, with a reference line at 1."""
    d = df.dropna(subset=["beta"]).sort_values("beta")
    fig = go.Figure(go.Bar(
        x=d["beta"].round(2) + 0.0, y=d["fund_name"], orientation="h", marker_color=NAVY,
        text=[f"{round(v, 2) + 0.0:.2f}" for v in d["beta"]],
    ))
    fig.update_layout(title="Beta: sensitivity to the Nifty 50")
    _bar_layout(fig, len(d))
    fig.update_traces(textposition="auto")  # Inside, so labels don't cross the line.
    return fig.add_vline(x=1.0, line=dict(color=ACCENT, width=2, dash="dot"))


# ----------------------------------------------------------------
# SIP
# ----------------------------------------------------------------
def sip_growth_chart(schedule: pd.DataFrame) -> go.Figure:
    """Invested vs portfolio value over time (filled area)."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=schedule["year"], y=schedule["invested"] / LAKH, mode="lines",
        line=dict(color=MUTED, width=2), name="Invested",
    ))
    fig.add_trace(go.Scatter(
        x=schedule["year"], y=schedule["value"] / LAKH, mode="lines",
        line=dict(color=NAVY, width=2), fill="tonexty",
        fillcolor="rgba(27,58,107,0.10)", name="Portfolio value",
    ))
    fig.update_layout(title="Growth over time")
    fig.update_xaxes(title="Years")
    fig.update_traces(hovertemplate="₹%{y:,.1f} lakh")
    return _base_layout(fig, ytitle="₹ lakh")


def scenario_compare_chart(scenarios: pd.DataFrame) -> go.Figure:
    """Grouped bars: maturity vs invested across named scenarios."""
    fig = go.Figure()
    fig.add_trace(go.Bar(x=scenarios["label"], y=scenarios["invested"] / LAKH,
                         name="Invested", marker_color=CONTEXT))
    fig.add_trace(go.Bar(x=scenarios["label"], y=scenarios["maturity"] / LAKH,
                         name="Final value", marker_color=NAVY))
    fig.update_layout(title="Invested and final value", barmode="group", barcornerradius=4)
    fig.update_traces(hovertemplate="₹%{y:,.1f} lakh")
    return _base_layout(fig, ytitle="₹ lakh")


# ----------------------------------------------------------------
# Portfolio
# ----------------------------------------------------------------
def allocation_pie(weights: dict[str, float]) -> go.Figure:
    """Donut of portfolio allocation.

    Shades of blue only, because the other colours stand for asset classes.
    """
    steps = [i / max(len(weights) - 1, 1) for i in range(len(weights))]
    fig = go.Figure(go.Pie(
        labels=list(weights.keys()), values=list(weights.values()),
        hole=0.45, textinfo="label+percent", textposition="inside",
        marker=dict(
            colors=sample_colorscale(BLUES[::-1], steps), line=dict(color="white", width=2),
        ),
    ))
    fig.update_layout(title="Allocation")
    _base_layout(fig, height=360)
    return fig.update_layout(showlegend=False)  # The slices are already labelled.


def frontier_scatter(
    cloud: pd.DataFrame,
    current: tuple[float, float] | None = None,
) -> go.Figure:
    """Efficient-frontier cloud coloured by Sharpe; mark the current portfolio."""
    fig = go.Figure(go.Scatter(
        x=cloud["vol"], y=cloud["ret"], mode="markers",
        marker=dict(size=5, color=cloud["sharpe"], colorscale=BLUES,
                    colorbar=dict(title="Sharpe"), showscale=True),
        name="Random portfolios",
        hovertemplate="Vol %{x:.1f}%<br>Ret %{y:.1f}%<extra></extra>",
    ))
    if current is not None:
        fig.add_trace(go.Scatter(
            x=[current[1]], y=[current[0]], mode="markers",
            marker=dict(size=18, color=ACCENT, symbol="star", line=dict(color="white", width=1)),
            name="Your portfolio",
        ))
    fig.update_layout(title="Possible mixes of these funds")
    fig.update_xaxes(title="Volatility (%)")
    return _base_layout(fig, ytitle="Expected return (%)")
