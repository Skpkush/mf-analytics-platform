"""
================================================================
Numbers of record: build docs/metrics.json
================================================================
The one place project numbers are decided. Every figure comes from
the committed data, repo files or the analysis outputs. The script
also rewrites the Key Metrics block in README.md, and
tests/test_metrics_manifest.py fails if the two drift apart.

The app home page reads the same file. Quote numbers elsewhere (the
portfolio, profile README and resume) from this file only.

Usage:
    python scripts/analytics/build_metrics_manifest.py
================================================================
"""

from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analytics.fund_metrics import LISTED_LIVE_WITHIN, latest_file  # noqa: E402
from scripts.ingestion.raw_files import load_nav_history  # noqa: E402

DATA_RAW = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
ANALYSIS_DIR = PROJECT_ROOT / "docs" / "analysis"
MANIFEST_FILE = PROJECT_ROOT / "docs" / "metrics.json"
README_FILE = PROJECT_ROOT / "README.md"

SNAPSHOT_FILE = latest_file(DATA_RAW, "amfi_nav_current_*.parquet")
YAHOO_FILE = PROJECT_ROOT / "data" / "app" / "nav_series.parquet"
TRANSACTIONS_FILE = latest_file(DATA_PROCESSED, "transactions_clean_*.parquet")
REPORT_DIR = PROJECT_ROOT / "powerbi" / "report"
REPORT_PAGES_DIR = REPORT_DIR / "mf_analytics.Report" / "definition" / "pages"
MEASURES_FILE = (
    REPORT_DIR / "mf_analytics.SemanticModel" / "definition" / "tables" / "_Measures.tmdl"
)
MARTS_DIR = PROJECT_ROOT / "data" / "marts"
DDL_DIR = PROJECT_ROOT / "scripts" / "sql" / "ddl"
PAGES_DIR = PROJECT_ROOT / "streamlit" / "views"

ETF_SOURCE = "yahoo_etf"
BENCHMARK_SOURCE = "yahoo_benchmark"
HIDDEN_PAGE = "HiddenInViewMode"

README_START = "<!-- metrics:start -->"
README_END = "<!-- metrics:end -->"

logger = logging.getLogger("build_metrics_manifest")


def universe_counts() -> dict[str, object]:
    """Count listed and live schemes from the AMFI snapshot.

    A scheme is live when its latest NAV is from the snapshot's last 15 days. A calendar
    month would not work: on a holiday that starts a month, few schemes have a NAV yet.

    Returns:
        Scheme, AMC and ticker counts.
    """
    snap = pd.read_parquet(SNAPSHOT_FILE, columns=["scheme_code", "amc", "date"])
    latest = snap["date"].max()
    live = snap[snap["date"] >= latest - LISTED_LIVE_WITHIN]
    yahoo = pd.read_parquet(YAHOO_FILE, columns=["ticker", "source"]).drop_duplicates("ticker")
    etfs = int((yahoo["source"] == ETF_SOURCE).sum())
    indices = int((yahoo["source"] == BENCHMARK_SOURCE).sum())
    return {
        "as_of": latest.date().isoformat(),
        "schemes_listed": int(snap["scheme_code"].nunique()),
        "schemes_live": int(live["scheme_code"].nunique()),
        "amcs_listed": int(snap["amc"].nunique()),
        "amcs_live": int(live["amc"].nunique()),
        "etfs": etfs,
        "benchmark_indices": indices,
        "dim_fund_rows": int(snap["scheme_code"].nunique()) + etfs + indices,
    }


def nav_counts() -> dict[str, object]:
    """Count NAV rows in the history files and the Yahoo series.

    Returns:
        Raw and usable row counts, scheme coverage and date span.
    """
    hist = load_nav_history(DATA_RAW, ["scheme_code", "nav", "date"])
    usable = hist[hist["nav"] > 0]
    return {
        "history_rows_raw": int(len(hist)),
        "history_rows_usable": int(len(usable)),
        "history_schemes": int(usable["scheme_code"].nunique()),
        "history_start": usable["date"].min().date().isoformat(),
        "history_end": usable["date"].max().date().isoformat(),
        "yahoo_rows": int(len(pd.read_parquet(YAHOO_FILE, columns=["nav"]))),
    }


def powerbi_pages() -> int:
    """Count the pages a reader can open, leaving out the hidden hover card."""
    pages = [json.loads(p.read_text("utf-8")) for p in REPORT_PAGES_DIR.glob("*/page.json")]
    return sum(page.get("visibility") != HIDDEN_PAGE for page in pages)


def powerbi_fund_counts() -> dict[str, int]:
    """Count the funds the Power BI report covers, across Direct, Regular and ETF.

    Returns:
        Funds that pass the data checks, and their fund houses.
    """
    labels = pd.read_parquet(
        MARTS_DIR / "dim_fund.parquet", columns=["fund_key", "amc_short_name", "is_benchmark"]
    )
    metrics = pd.read_parquet(
        MARTS_DIR / "fct_fund_metrics.parquet", columns=["fund_key", "is_metric_eligible"]
    )
    funds = metrics.merge(labels, on="fund_key")
    funds = funds[funds["is_metric_eligible"] & ~funds["is_benchmark"]]
    return {"funds": int(len(funds)), "amcs": int(funds["amc_short_name"].nunique())}


def build_counts() -> dict[str, int]:
    """Count what was built, directly from repo files.

    Returns:
        Star-schema, DAX, dashboard and app page counts.
    """
    ddl = [path.name for path in DDL_DIR.glob("*.sql")]
    model_text = MEASURES_FILE.read_text(encoding="utf-8")
    return {
        "dim_tables": sum("_dim_" in name for name in ddl),
        "fact_tables": sum("_fact_" in name for name in ddl),
        "dax_measures": len(re.findall(r"^\tmeasure ", model_text, flags=re.MULTILINE)),
        "powerbi_pages": powerbi_pages(),
        "streamlit_pages": len(list(PAGES_DIR.glob("*.py"))) + 1,
    }


def demo_data_counts() -> dict[str, int]:
    """Count the synthetic investor data, which must always be labelled as such.

    Returns:
        Investor and transaction counts.
    """
    txns = pd.read_parquet(TRANSACTIONS_FILE, columns=["investor_id"])
    return {"investors": int(txns["investor_id"].nunique()), "transactions": int(len(txns))}


def build_manifest() -> dict[str, object]:
    """Assemble every number of record.

    Returns:
        Manifest dictionary.
    """
    shortlist = json.loads((ANALYSIS_DIR / "moderate_risk" / "summary.json").read_text("utf-8"))
    stress = json.loads((ANALYSIS_DIR / "moderate_risk" / "stress_test.json").read_text("utf-8"))
    backtest = json.loads((ANALYSIS_DIR / "trend_backtest" / "summary.json").read_text("utf-8"))
    return {
        "universe": universe_counts(),
        "nav": nav_counts(),
        "app_time_series_tickers": 16,
        "build": build_counts(),
        "synthetic_investor_data": demo_data_counts(),
        "powerbi_report": powerbi_fund_counts(),
        "moderate_risk_shortlist": shortlist,
        "shortlist_stress_test": stress,
        "trend_backtest": backtest,
    }


def render_readme_block(m: dict[str, object]) -> str:
    """Render the README Key Metrics table from the manifest.

    Args:
        m: Manifest dictionary.

    Returns:
        Markdown table without the marker comments.
    """
    uni, nav, build, demo = m["universe"], m["nav"], m["build"], m["synthetic_investor_data"]
    report = m["powerbi_report"]
    bt = m["trend_backtest"]["horizons"]["90d"]
    sl = m["moderate_risk_shortlist"]
    wf = sl["walk_forward"]
    funnel = sl["funnel"]
    rows = [
        ("Live schemes", f"{uni['schemes_live']:,} across {uni['amcs_live']} AMCs",
         f"NAV from the {LISTED_LIVE_WITHIN.days} days before {uni['as_of']}"),
        ("Schemes listed by AMFI", f"{uni['schemes_listed']:,} across {uni['amcs_listed']} AMCs",
         "Includes closed and matured schemes"),
        ("Daily NAV rows", f"{nav['history_rows_usable']:,}",
         f"{nav['history_schemes']:,} schemes, {nav['history_start']} to {nav['history_end']}"),
        ("ETFs + benchmark indices", f"{uni['etfs']} + {uni['benchmark_indices']}",
         "The series behind the app's risk and trend pages"),
        ("Star schema", f"{build['dim_tables']} dimension + {build['fact_tables']} fact tables",
         f"`Dim_Fund` holds {uni['dim_fund_rows']:,} rows: listed schemes + ETFs + indices"),
        ("Power BI", f"{build['powerbi_pages']} pages, {build['dax_measures']} DAX measures",
         f"{report['funds']:,} funds from {report['amcs']} fund houses that pass the data checks"),
        ("Streamlit app", f"{build['streamlit_pages']} pages",
         "Runs from a repo snapshot, no database needed"),
        ("Moderate-risk shortlist",
         f"{funnel['direct_growth_schemes']} → {funnel['passed_risk_gate']} → "
         f"{funnel['shortlisted']} funds",
         f"Average drawdown {wf['shortlist_drawdown_pct']}% vs {wf['peer_drawdown_pct']}% "
         f"for peers, {wf['windows']} test windows"),
        ("Trend model check", f"{bt['mape_prophet']}% vs {bt['mape_no_change']}% error at 90 days",
         f"Prophet vs a no-change baseline; {bt['band_coverage_pct']}% coverage from its 80% band"),
        ("Investor data", f"{demo['investors']} investors, {demo['transactions']:,} transactions",
         "**Synthetic**, used for the Investor Demo page only"),
    ]
    lines = ["| Metric | Value | Basis |", "|---|---|---|"]
    lines += [f"| **{name}** | {value} | {basis} |" for name, value, basis in rows]
    return "\n".join(lines)


def sync_readme(block: str) -> None:
    """Replace the text between the README markers.

    Args:
        block: Rendered Key Metrics table.
    """
    text = README_FILE.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(README_START) + r".*?" + re.escape(README_END), re.DOTALL)
    if not pattern.search(text):
        raise SystemExit(f"Markers not found in {README_FILE}")
    new = f"{README_START}\n{block}\n{README_END}"
    README_FILE.write_text(pattern.sub(lambda _: new, text), encoding="utf-8")


def main() -> None:
    """Write the manifest and refresh the README block."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
    try:
        manifest = build_manifest()
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        logger.error("Could not build the manifest: %s", exc)
        raise SystemExit(1) from exc
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    sync_readme(render_readme_block(manifest))
    logger.info("Wrote %s and synced the README", MANIFEST_FILE.name)


if __name__ == "__main__":
    main()
