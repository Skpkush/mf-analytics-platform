"""
Advisor Shortlist — which 5 funds should an advisor consider for a
moderate-risk client?

Reads the outputs of scripts/analytics/moderate_risk_shortlist.py, so it needs
no database. Past data only. Not investment advice.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_DIR.parent
for p in (str(PROJECT_ROOT), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from utils.metrics import NAVY  # noqa: E402

st.set_page_config(page_title="Advisor Shortlist", page_icon="🎯", layout="wide")

RESULT_DIR = PROJECT_ROOT / "docs" / "analysis" / "moderate_risk"
ROLES = {
    "Conservative Hybrid": "Stabiliser",
    "Multi Asset": "Diversifier",
    "Balanced Advantage": "Equity flex",
    "Equity Savings": "Stabiliser",
    "Corporate Bond": "Debt anchor",
    "Banking & PSU": "Debt anchor",
    "Short Duration": "Debt anchor",
}


def _display_table(shortlist: pd.DataFrame, appearance: dict[str, float]) -> pd.DataFrame:
    """Format the shortlist for display.

    Args:
        shortlist: Shortlist CSV contents.
        appearance: Share of weight trials each fund survived.

    Returns:
        Display frame.
    """
    return pd.DataFrame({
        "#": shortlist["rank"],
        "Fund (Direct Growth)": shortlist["scheme_name"],
        "Category": shortlist["category"],
        "Role": shortlist["category"].map(ROLES),
        "3Y CAGR %": (shortlist["cagr"] * 100).round(1),
        "Volatility %": (shortlist["volatility"] * 100).round(1),
        "Worst fall %": (shortlist["max_drawdown"] * 100).round(1),
        "Beta": shortlist["beta"].round(2),
        "Kept in weight tests %": [
            round(appearance[str(c)] * 100) for c in shortlist["scheme_code"]
        ],
    })


def main() -> None:
    """Render the page."""
    st.markdown(f"<h1 style='color:{NAVY}'>🎯 Advisor Shortlist</h1>", unsafe_allow_html=True)
    st.markdown("**Business question:** which 5 funds should an advisor consider for a "
                "moderate-risk client?")

    shortlist = pd.read_csv(RESULT_DIR / "shortlist.csv", dtype={"scheme_code": str})
    summary = json.loads((RESULT_DIR / "summary.json").read_text(encoding="utf-8"))
    funnel, wf, basket = summary["funnel"], summary["walk_forward"], summary["basket_3y"]
    weights = summary["weight_sensitivity"]

    st.success(
        f"Rule-based shortlist from {funnel['direct_growth_schemes']} Direct-Growth schemes, "
        f"using NAV data to {summary['as_of']}. Its edge is smaller falls, not higher returns."
    )
    st.dataframe(
        _display_table(shortlist, weights["appearance_rate"]),
        width="stretch", hide_index=True,
    )

    st.subheader("How the list was narrowed")
    row = st.container(horizontal=True, gap="medium")  # Wraps on small screens.
    row.metric("In 7 suitable categories", funnel["direct_growth_schemes"], width="content")
    row.metric("With 3Y clean history", funnel["full_3y_history"], width="content")
    row.metric("Passed moderate-risk gate", funnel["passed_risk_gate"], width="content")
    row.metric("Valid five-fund baskets", f"{funnel['valid_baskets']:,}", width="content")
    st.caption(
        "Gate: volatility and worst fall at most 60% of the Nifty 50, beta at most 0.60. "
        "Score: consistency 30%, Sortino 30%, worst fall 20%, downside capture 20%. "
        "Basket: 5 AMCs, at most 2 funds per category, pair correlation at most 0.85, "
        "average beta between 0.30 and 0.50."
    )

    st.subheader("Would this method have worked?")
    st.write(
        f"Monthly test across {wf['windows']} start dates, each held for one year. Windows "
        "overlap, so treat this as about two years of evidence, not eleven."
    )
    st.dataframe(pd.DataFrame({
        "Approach": ["This shortlist", "Same-category peers", "Top 5 by last year's return",
                     "Random valid baskets"],
        "Avg 1Y return %": [wf["shortlist_return_pct"], wf["peer_return_pct"],
                            wf["chaser_return_pct"], wf["random_return_pct"]],
        "Avg worst fall %": [wf["shortlist_drawdown_pct"], wf["peer_drawdown_pct"],
                             wf["chaser_drawdown_pct"], wf["random_drawdown_pct"]],
    }), width="stretch", hide_index=True)

    st.subheader("What an advisor must still check")
    st.markdown(
        f"- **The list is not fixed.** Across {weights['trials']} random score weightings, "
        f"{weights['mean_overlap_of_5']:.1f} of 5 funds stayed on average.\n"
        "- **Two funds are multi-asset**, and gold helped that category in this window.\n"
        "- **The Nifty's worst fall here was mild** "
        f"({summary['nifty']['max_drawdown_pct']}%), so these funds have not faced a 2020-style crash.\n"
        "- **Not in this data:** expense ratio, AUM, holdings, credit quality, manager tenure, "
        "exit load and tax. The client's goals and horizon also come first.\n"
        "- **Verify each fund's current SEBI riskometer** and scheme documents."
    )
    st.caption("Historical screen for a portfolio project. Not investment advice. "
               "Past performance does not indicate future results.")


if __name__ == "__main__":
    main()
