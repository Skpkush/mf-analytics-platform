"""
================================================================
Mutual Fund Analytics Platform — Streamlit entry point
================================================================
Builds the menu and holds the Overview page. Overview opens with the
project's main question and its answer, then links to the other pages.

Run:   streamlit run streamlit/app.py
Pages: views/01_Fund_Explorer … 06_Advisor_Shortlist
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

from utils import charts, db, snapshot, ui  # noqa: E402

SHORTLIST_PAGE = "views/06_Advisor_Shortlist.py"
CARDS_PER_ROW = 3
# The folder must not be called "pages": Streamlit would then show its own menu to the first
# visitor who opens a page link after a restart.
# Page file, title, icon and one-line description, grouped as in the menu.
MENU: dict[str, list[tuple[str, str, str, str]]] = {
    "Decide": [
        (SHORTLIST_PAGE, "Advisor Shortlist", "checklist",
         "How the five funds were chosen, and how far to trust the list."),
    ],
    "Explore": [
        ("views/01_Fund_Explorer.py", "Fund Explorer", "search",
         "Search every listed scheme. ETFs and indices show full history."),
        ("views/03_Risk_Dashboard.py", "Risk Dashboard", "monitoring",
         "Compare return, volatility, worst falls and beta."),
        ("views/02_Trend_Explorer.py", "Trend Explorer", "show_chart",
         "See a fund's past trend, and why it is not a forecast."),
    ],
    "Plan": [
        ("views/04_SIP_Calculator.py", "SIP Calculator", "calculate",
         "Project a monthly investment under different returns."),
        ("views/05_Portfolio_Analyzer.py", "Portfolio Analyzer", "donut_small",
         "Mix funds and see the combined risk and return."),
    ],
}


def _show_links() -> None:
    """Link to every other page, with one line on what it does."""
    pages = [page for group in MENU.values() for page in group if page[0] != SHORTLIST_PAGE]
    for start in range(0, len(pages), CARDS_PER_ROW):
        row = pages[start:start + CARDS_PER_ROW]
        for column, (path, title, _, description) in zip(st.columns(CARDS_PER_ROW), row):
            card = column.container(border=True, height="stretch")
            card.page_link(path, label=f"**{title}**")
            card.caption(description)


def _show_coverage(numbers: dict) -> None:
    """Show how much data sits behind the app, from docs/metrics.json.

    Args:
        numbers: Parsed metrics manifest.
    """
    uni, nav = numbers["universe"], numbers["nav"]
    ui.kpi_row([
        ui.Kpi("Live schemes", f"{uni['schemes_live']:,}",
               f"AMFI lists {uni['schemes_listed']:,} in total, including closed schemes."),
        ui.Kpi("Fund houses", f"{uni['amcs_live']:,}", "AMCs with at least one live scheme."),
        ui.Kpi("Daily NAV rows", f"{nav['history_rows_usable'] / 1_000_000:.1f}M",
               f"{nav['history_schemes']:,} schemes, "
               f"{nav['history_start']} to {nav['history_end']}."),
        ui.Kpi("ETFs and indices", f"{uni['etfs']} + {uni['benchmark_indices']}",
               "These have full history in the app."),
    ])
    st.caption(
        f"Risk, Trend and Portfolio pages cover {uni['etfs']} ETFs and "
        f"{uni['benchmark_indices']} indices. The shortlist uses daily AMFI NAVs. "
        "Fund Explorer searches every listed scheme."
    )


def overview() -> None:
    """Render the Overview page."""
    if not db.check_connection():
        st.error("No data source is available.")
        with st.expander("Connection error detail"):
            st.code(db.last_connection_error())
        st.stop()

    try:
        numbers = snapshot.manifest()
        shortlist = snapshot.shortlist()
        summary = snapshot.shortlist_summary()
        stress = snapshot.stress_test()
    except (OSError, ValueError) as exc:
        st.error(f"Could not load the saved results: {exc}")
        st.stop()

    funnel, test = summary["funnel"], summary["walk_forward"]
    ui.page_header(
        "Which five funds suit a moderate-risk client?",
        f"A rule-based screen of {funnel['direct_growth_schemes']} Indian mutual fund schemes. "
        "**The five fell less than similar funds, but mostly because of gold, and earned a little "
        "less.**",
        summary["as_of"],
    )
    ui.shortlist_table(shortlist)
    st.page_link(SHORTLIST_PAGE, label="See how they were chosen", icon=":material/arrow_forward:")

    st.header("Does the method hold up?", anchor=False)
    left, right = st.columns([3, 2], gap="large")
    with left:
        ui.chart(charts.compare_bar(
            ["This shortlist", "Similar funds", "Last year's top 5"],
            [test["shortlist_drawdown_pct"], test["peer_drawdown_pct"],
             test["chaser_drawdown_pct"]],
            "Average worst fall over the next year",
        ))
    with right:
        st.markdown(
            f"Across {test['windows']} past start dates, the shortlist's average worst fall was "
            f"**{test['shortlist_drawdown_pct']:.1f}%**, against "
            f"{test['peer_drawdown_pct']:.1f}% for similar funds.\n\n"
            f"It also earned a little less: {test['shortlist_return_pct']:.2f}% a year, against "
            f"{test['peer_return_pct']:.2f}%."
        )
        st.markdown(
            "**Main limitation:** without funds that behaved like they held gold, it fell only "
            f"{stress['without_gold_10']['gap_to_fair_pts']:.2f} points less than similar "
            "baskets. The test windows also overlap, so this is about two and a half years of "
            "evidence. It does not include a crash like 2020."
        )

    st.header("Explore the data", anchor=False)
    _show_links()

    st.header("What the data covers", anchor=False)
    _show_coverage(numbers)
    st.caption(ui.DISCLAIMER)


def main() -> None:
    """Set up the menu and run the chosen page."""
    menu = {
        group: [st.Page(path, title=title, icon=f":material/{icon}:")
                for path, title, icon, _ in pages]
        for group, pages in MENU.items()
    }
    menu["Decide"].insert(
        0, st.Page(overview, title="Overview", icon=":material/home:", default=True)
    )
    page = st.navigation(menu)
    st.set_page_config(
        page_title=f"{page.title} · MF Analytics", page_icon=":material/monitoring:", layout="wide"
    )
    page.run()


if __name__ == "__main__":
    main()
