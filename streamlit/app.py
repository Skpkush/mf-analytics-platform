"""
================================================================
Mutual Fund Analytics Platform — Streamlit (Home)
================================================================
Multi-page app entrypoint. Streamlit auto-discovers pages/ ;
this file is the landing dashboard: headline KPIs, today's top
performer, data-freshness indicator, and navigation.

Run:   streamlit run streamlit/app.py
Pages: pages/01_Fund_Explorer … 06_Advisor_Shortlist
================================================================
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Make repo + utils importable regardless of launch CWD.
APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
for p in (str(PROJECT_ROOT), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from utils import db, snapshot  # noqa: E402
from utils.metrics import NAVY, rag_emoji  # noqa: E402

st.set_page_config(
    page_title="MF Analytics Platform",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _kpi_card(row, label: str, value: str, help_text: str = "") -> None:
    row.metric(label, value, help=help_text or None, width="content")


def main() -> None:
    st.markdown(
        f"<h1 style='color:{NAVY};margin-bottom:0'>📊 Mutual Fund Analytics Platform</h1>"
        "<p style='color:#5a6473;margin-top:4px'>End-to-end fund intelligence — "
        "performance, trend exploration, risk, SIP planning and portfolio construction.</p>",
        unsafe_allow_html=True,
    )

    if not db.check_connection():
        st.error("⚠️ No data source is available.")
        with st.expander("Connection error detail"):
            st.code(db.last_connection_error())
        st.stop()

    try:
        kpis = db.get_kpis()
        top = db.get_top_performer()
        numbers = snapshot.manifest()
    except Exception as exc:  # pragma: no cover - defensive UI guard
        st.error(f"Failed to load dashboard data: {exc}")
        st.stop()

    if db.using_snapshot():
        as_of = numbers["universe"]["as_of"]
        st.caption(f"Data as of {as_of}, from a snapshot stored in the repo.")

    # ---- KPI row (numbers of record, from docs/metrics.json) ----
    uni, nav = numbers["universe"], numbers["nav"]
    st.subheader("Platform at a glance")
    row = st.container(horizontal=True, gap="medium")  # Wraps on small screens.
    _kpi_card(row, "Live schemes", f"{uni['schemes_live']:,}",
              f"NAV dated in {uni['as_of'][:7]}. AMFI lists {uni['schemes_listed']:,} in total, "
              "including closed schemes.")
    _kpi_card(row, "AMCs", f"{uni['amcs_live']:,}", "AMCs with at least one live scheme.")
    _kpi_card(row, "Daily NAV rows", f"{nav['history_rows_usable'] / 1_000_000:.1f}M",
              f"{nav['history_schemes']:,} schemes, {nav['history_start']} to {nav['history_end']}.")
    _kpi_card(row, "ETFs + indices in app", f"{uni['etfs']} + {uni['benchmark_indices']}",
              "These power the risk, trend and portfolio pages.")
    _kpi_card(row, "Funds screened for advisors",
              f"{numbers['moderate_risk_shortlist']['funnel']['direct_growth_schemes']}",
              "Direct-Growth schemes behind the Advisor Shortlist page.")

    st.divider()

    # ---- Top performer + freshness ----
    left, right = st.columns([2, 1])
    with left:
        st.subheader("🏆 Top performer (1Y CAGR)")
        if top:
            badge = rag_emoji(top.get("cagr_1y"), "cagr")
            st.markdown(
                f"### {badge} {top['fund_name']}\n"
                f"**{top['cagr_1y']:.2f}%** 1Y CAGR · {top['asset_class']} · "
                f"`{top['scheme_code']}`"
            )
        else:
            st.info("No computed performance metrics available yet.")
    with right:
        st.subheader("🕒 Data freshness")
        latest = kpis.get("latest_nav_date")
        st.metric("Latest NAV date", str(latest) if latest else "—")
        st.caption("Metrics cached for 1 hour (`st.cache_data`).")

    st.divider()

    # ---- Navigation guide ----
    st.subheader("Explore")
    n1, n2, n3 = st.columns(3)
    n1.markdown(
        "**🔎 Fund Explorer**\nSearch any of the 14k+ funds, metric cards, "
        "5Y NAV, peer ranking.\n\n"
        "**📈 Trend Explorer**\nFitted trend and direction, with a backtest showing why "
        "it is not a forecast."
    )
    n2.markdown(
        "**⚠️ Risk Dashboard**\nRisk-return scatter, Sharpe heatmap, drawdown & beta.\n\n"
        "**🧮 SIP Calculator**\nMaturity, XIRR, scenario compare, fund picks."
    )
    n3.markdown(
        "**📦 Portfolio Analyzer**\nMulti-fund allocation, weighted metrics, "
        "efficient frontier, diversification score.\n\n"
        "**🎯 Advisor Shortlist**\nWhich 5 funds suit a moderate-risk client, and how far "
        "to trust that list."
    )
    st.caption("👈 Use the sidebar to switch pages.")

    st.info(
        "ℹ️ **Data scope:** the risk, trend and portfolio pages cover 11 ETFs and 5 indices. "
        "Advisor Shortlist uses 5 years of daily AMFI NAVs. Fund Explorer searches every "
        "listed scheme.",
        icon="ℹ️",
    )


if __name__ == "__main__":
    main()
