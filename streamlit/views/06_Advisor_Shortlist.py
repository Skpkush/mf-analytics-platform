"""
Advisor Shortlist — which 5 funds should an advisor consider for a
moderate-risk client?

Reads the outputs of scripts/analytics/moderate_risk_shortlist.py, so it needs
no database. Past data only. Not investment advice.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

import streamlit as st

APP_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_DIR.parent
for p in (str(PROJECT_ROOT), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from utils import snapshot, ui  # noqa: E402


def _backtest_table(test: dict[str, float]) -> None:
    """Compare the shortlist with three simpler ways to pick five funds.

    Args:
        test: The walk_forward section of the shortlist summary.
    """
    kinds = {"shortlist": "This shortlist", "peer": "Similar funds",
             "chaser": "Top 5 by last year's return", "random": "Random valid baskets"}
    percent = st.column_config.NumberColumn(format="%.1f%%")
    st.dataframe(
        pd.DataFrame({
            "Approach": list(kinds.values()),
            "Average 1Y return": [test[f"{kind}_return_pct"] for kind in kinds],
            "Average worst fall": [test[f"{kind}_drawdown_pct"] for kind in kinds],
        }),
        column_config={"Average 1Y return": percent, "Average worst fall": percent},
        width="stretch", hide_index=True,
    )


def main() -> None:
    """Render the page."""
    shortlist, summary = snapshot.shortlist(), snapshot.shortlist_summary()
    funnel, test = summary["funnel"], summary["walk_forward"]
    weights = summary["weight_sensitivity"]

    ui.page_header(
        "Advisor Shortlist",
        "Which five funds should an advisor consider for a moderate-risk client? "
        "**These five fell less than similar funds, but did not earn clearly more.**",
        summary["as_of"],
    )
    ui.shortlist_table(shortlist, weights["appearance_rate"])

    st.header("How the list was narrowed", anchor=False)
    ui.kpi_row([
        ui.Kpi("In suitable categories", f"{funnel['direct_growth_schemes']:,}",
               f"Direct-Growth schemes in {funnel['categories']} categories."),
        ui.Kpi("With 3 clean years", f"{funnel['full_3y_history']:,}"),
        ui.Kpi("Passed the risk limits", f"{funnel['passed_risk_gate']:,}"),
        ui.Kpi("Shortlisted", f"{funnel['shortlisted']:,}",
               f"The best of {funnel['valid_baskets']:,} valid five-fund baskets."),
    ])
    with st.expander("See the exact rules"):
        st.markdown(
            "- **Risk limits:** volatility and worst fall at most 60% of the Nifty 50, and beta "
            "at most 0.60.\n"
            "- **Score:** consistency 30%, Sortino 30%, worst fall 20%, downside capture 20%.\n"
            "- **Basket:** 5 AMCs, at most 2 funds per category, pair correlation at most 0.85, "
            "and average beta between 0.30 and 0.50."
        )

    st.header("Would this method have worked?", anchor=False)
    st.markdown(
        f"Tested from {test['windows']} monthly start dates, each held for one year. The windows "
        "overlap, so treat this as about two years of evidence, not eleven."
    )
    _backtest_table(test)

    st.header("What an advisor must still check", anchor=False)
    st.markdown(
        f"- **The list is not fixed.** Across {weights['trials']} random score weightings, "
        f"{weights['mean_overlap_of_5']:.1f} of 5 funds stayed on average.\n"
        "- **Two funds are multi-asset**, and gold helped that category in this window.\n"
        "- **The Nifty's worst fall here was mild** "
        f"({summary['nifty']['max_drawdown_pct']}%), so these funds have not faced a 2020-style "
        "crash.\n"
        "- **Not in this data:** expense ratio, AUM, holdings, credit quality, manager tenure, "
        "exit load and tax. The client's goals and horizon also come first.\n"
        "- **Verify each fund's current SEBI riskometer** and scheme documents."
    )
    st.caption(f"{ui.DISCLAIMER} Past performance does not indicate future results.")


if __name__ == "__main__":
    main()
