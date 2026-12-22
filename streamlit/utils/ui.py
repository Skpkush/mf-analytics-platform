"""
================================================================
Shared page elements
================================================================
One header, one card style and one set of table formats, so every
page looks the same. Pages should use these instead of raw HTML.

Metrics from the app snapshot are already in percent (10.18 means
10.18%). The shortlist file stores decimals, so `shortlist_table`
converts them for display.
================================================================
"""

from __future__ import annotations

import re
from typing import NamedTuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import streamlit as st

from .charts import NO_SHARPE_CLASSES

NO_VALUE = "n/a"
LIQUID_NOTE = (
    "Sharpe and Sortino are not shown for liquid funds. They barely move, so dividing by "
    "volatility gives a meaningless number."
)
DISCLAIMER = "Portfolio project using past data. Not investment advice."

ROLES = {
    "Conservative Hybrid": "Stabiliser",
    "Multi Asset": "Diversifier",
    "Balanced Advantage": "Equity flex",
    "Equity Savings": "Stabiliser",
    "Corporate Bond": "Debt anchor",
    "Banking & PSU": "Debt anchor",
    "Short Duration": "Debt anchor",
}

FUND_COLUMN_PX = 270
_PERCENT = "%.1f%%"
# Column name in the data -> (heading, number format or None for text, help text).
TABLE_COLUMNS: dict[str, tuple[str, str | None, str | None]] = {
    "fund_name": ("Fund", None, None),
    "scheme_code": ("Code", None, None),
    "asset_class": ("Asset class", None, None),
    "risk_tier": ("Risk level", None, "Based on 1-year volatility."),
    "cagr_1y": ("1Y return", _PERCENT, None),
    "std_dev_1y": ("Volatility", _PERCENT, "How much daily returns vary, per year."),
    "sharpe_ratio": ("Sharpe", "%.2f", "Return above the risk-free rate, per unit of volatility."),
    "sortino_ratio": ("Sortino", "%.2f", "Like Sharpe, but counts only falls as risk."),
    "beta": ("Beta", "%.2f", "Sensitivity to the Nifty 50. 1 moves with the index."),
    "alpha": ("Alpha", _PERCENT, "Return beyond what beta explains."),
    "max_drawdown": ("Worst fall", _PERCENT, "Largest fall from a peak."),
}


class Kpi(NamedTuple):
    """One metric card."""

    label: str
    value: str
    help: str | None = None
    note: str | None = None


def page_header(title: str, question: str, as_of: object | None = None) -> None:
    """Show the title, the question the page answers, and the data date.

    Args:
        title: Page title.
        question: One sentence saying what the page answers.
        as_of: Date of the latest data, when the page shows market data.
    """
    st.title(title, anchor=False)
    st.markdown(question)
    if as_of is not None:
        st.caption(f"Data as of {as_of}")


def kpi_row(items: list[Kpi]) -> None:
    """Show metric cards that wrap on small screens.

    Args:
        items: Cards, in reading order.
    """
    row = st.container(horizontal=True, gap="small")
    for item in items:
        row.metric(
            item.label, item.value, delta=item.note, delta_color="off", delta_arrow="off",
            help=item.help, border=True,
        )


def chart(fig: go.Figure) -> None:
    """Show a chart without the floating toolbar, which covers titles on phones.

    Args:
        fig: Figure to show.
    """
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def without_meaningless_ratios(df: pd.DataFrame) -> pd.DataFrame:
    """Blank Sharpe and Sortino for liquid funds.

    Args:
        df: Fund metrics with an asset_class column.

    Returns:
        A copy. The stored values are not changed.
    """
    out = df.copy()
    ratios = [c for c in ("sharpe_ratio", "sortino_ratio") if c in out.columns]
    out.loc[out["asset_class"].isin(NO_SHARPE_CLASSES), ratios] = np.nan
    return out


def fund_table(df: pd.DataFrame, columns: list[str]) -> None:
    """Show fund metrics with readable headings and units.

    Args:
        df: Fund metrics, including an asset_class column.
        columns: Keys of TABLE_COLUMNS, in display order.
    """
    config = {}
    for name in columns:
        heading, number_format, help_text = TABLE_COLUMNS[name]
        config[name] = (
            st.column_config.TextColumn(
                heading, help=help_text, width=FUND_COLUMN_PX if name == "fund_name" else None
            )
            if number_format is None
            else st.column_config.NumberColumn(heading, format=number_format, help=help_text)
        )
    table = without_meaningless_ratios(df)[columns]
    for name in columns:
        if TABLE_COLUMNS[name][1]:
            decimals = 1 if TABLE_COLUMNS[name][1] == _PERCENT else 2
            table[name] = table[name].astype(float).round(decimals) + 0.0  # No "-0.0".
    st.dataframe(
        table, column_config=config, width="stretch",
        hide_index=True, placeholder=NO_VALUE,
    )


def number(value: float | None, suffix: str = "", decimals: int = 2) -> str:
    """Format a metric, or say it is not available.

    Args:
        value: The metric.
        suffix: Unit, such as '%'.
        decimals: Decimal places.

    Returns:
        Text for a card.
    """
    return NO_VALUE if value is None or pd.isna(value) else f"{value:.{decimals}f}{suffix}"


def rupees(amount: float) -> str:
    """Format an amount with Indian digit grouping, such as ₹50,45,760.

    Args:
        amount: Amount in rupees.

    Returns:
        Text with no paise.
    """
    digits = f"{abs(round(amount)):d}"
    head, tail = digits[:-3], digits[-3:]
    groups = re.sub(r"(?<=\d)(?=(\d{2})+$)", ",", head)
    return ("-" if round(amount) < 0 else "") + "₹" + (f"{groups},{tail}" if head else tail)


def short_fund_name(name: str) -> str:
    """Drop the plan and option from a scheme name, and calm all-capital names.

    Args:
        name: AMFI scheme name.

    Returns:
        A shorter name for display.
    """
    short = re.sub(r"[\s-]+(direct|growth)\b.*$", "", name, flags=re.IGNORECASE).strip()
    short = re.sub(r"\s+fund$", "", short, flags=re.IGNORECASE)
    if short.isupper():
        short = " ".join(w if len(w) <= 3 else w.capitalize() for w in short.split())
    return short


def shortlist_table(shortlist: pd.DataFrame, appearance: dict[str, float] | None = None) -> None:
    """Show the five shortlisted funds.

    Args:
        shortlist: Contents of shortlist.csv, stored as decimals.
        appearance: Share of weight tests each fund survived. Left out when None.
    """
    table = pd.DataFrame({
        "Fund": shortlist["scheme_name"].map(short_fund_name),
        "Category": shortlist["category"],
        "Role": shortlist["category"].map(ROLES),
        "3Y return": shortlist["cagr"] * 100,
        "Volatility": shortlist["volatility"] * 100,
        "Worst fall": shortlist["max_drawdown"] * 100,
        "Beta": shortlist["beta"],
    })
    config = {
        "Fund": st.column_config.TextColumn("Fund", help="Direct plan, Growth option.",
                                            width=FUND_COLUMN_PX),
        "3Y return": st.column_config.NumberColumn(format=_PERCENT, help="Per year, over 3 years."),
        "Volatility": st.column_config.NumberColumn(format=_PERCENT),
        "Worst fall": st.column_config.NumberColumn(format=_PERCENT,
                                                    help="Largest fall from a peak in 3 years."),
        "Beta": st.column_config.NumberColumn(format="%.2f"),
    }
    if appearance is not None:
        table["Kept in tests"] = [appearance[str(c)] * 100 for c in shortlist["scheme_code"]]
        config["Kept in tests"] = st.column_config.NumberColumn(
            format="%.0f%%", help="How often the fund stayed when the score weights changed."
        )
    st.dataframe(table, column_config=config, width="stretch", hide_index=True)


def download(label: str, df: pd.DataFrame, file_name: str) -> None:
    """Show a CSV download button.

    Args:
        label: What the file contains.
        df: Data to download.
        file_name: Name of the file.
    """
    st.download_button(
        f"Download {label} (CSV)", df.to_csv(index=False).encode("utf-8"),
        file_name=file_name, mime="text/csv", icon=":material/download:",
    )
