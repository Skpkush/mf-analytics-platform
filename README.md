# Mutual Fund Analytics Platform

## 💼 Business Question

**Which 5 funds should an advisor suggest to a moderate-risk client?**

Starting from 179 Direct-Growth schemes in seven suitable categories, the screen applies a risk gate relative to the Nifty 50, then picks the best-scoring basket under diversification limits. A walk-forward test shows what the method does and does not deliver:

| Approach | Avg 1Y return | Avg worst fall |
|---|---:|---:|
| **This shortlist** | **9.47%** | **−3.60%** |
| Same-category peers | 9.45% | −4.70% |
| Top 5 by last year's return | 7.96% | −6.16% |

**The finding:** the edge is smaller falls, not higher returns. Its return was almost the same as peers, 0.02 percentage points higher, while the worst fall was shallower in all 11 overlapping test windows. The full answer, method and limits are in [`docs/analysis/moderate_risk/`](docs/analysis/moderate_risk/README.md), and in the app's Advisor Shortlist page. This is a historical analysis, not investment advice.

---

## 📌 About the Project

A portfolio project on Indian mutual fund data: Python ingestion, a star schema, risk and return metrics, a Power BI report and a Streamlit app.

**Built by:** Sumit Kumar Prajapat | [GitHub: Skpkush](https://github.com/Skpkush)

**Status:** Data was loaded to Azure SQL with Python during a 15-day trial, and one parameterised ADF copy pipeline was run successfully. The daily orchestrator and trigger were designed but not deployed. The app runs from a data snapshot in this repo and needs no database.

**🔴 Live Demo:** [mf-analytics-platform.streamlit.app](https://mf-analytics-platform-nmndaxxuzmzhckvswpue3h.streamlit.app/)

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B?logo=streamlit&logoColor=white)](https://mf-analytics-platform-nmndaxxuzmzhckvswpue3h.streamlit.app/)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Pandas](https://img.shields.io/badge/pandas-3.x-150458?logo=pandas&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15+-4169E1?logo=postgresql&logoColor=white)
![Azure](https://img.shields.io/badge/Azure-SQL%20%7C%20ADF%20%7C%20Blob-0078D4?logo=microsoftazure&logoColor=white)
![Power BI](https://img.shields.io/badge/Power%20BI-Desktop-F2C811?logo=powerbi&logoColor=black)
![Prophet](https://img.shields.io/badge/Prophet-Trend%20Exploration-005571)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

---

## 📊 Key Metrics

<!-- metrics:start -->
| Metric | Value | Basis |
|---|---|---|
| **Live schemes** | 8,620 across 50 AMCs | NAV dated in the snapshot's final month (2026-05) |
| **Schemes listed by AMFI** | 14,368 across 51 AMCs | Includes closed and matured schemes |
| **Daily NAV rows** | 9,706,307 | 12,810 schemes, 2021-06-02 to 2026-05-31 |
| **ETFs + benchmark indices** | 11 + 5 | The series behind the app's risk and trend pages |
| **Star schema** | 5 dimension + 4 fact tables | `Dim_Fund` holds 14,384 rows: listed schemes + ETFs + indices |
| **Power BI** | 4 pages, 37 DAX measures | Screenshots show 4,961 funds / 52 AMCs, the set with metrics when it was built |
| **Streamlit app** | 7 pages | Runs from a repo snapshot, no database needed |
| **Moderate-risk shortlist** | 179 → 49 → 5 funds | Average drawdown -3.6% vs -4.7% for peers, 11 test windows |
| **Trend model check** | 7.77% vs 5.8% error at 90 days | Prophet vs a no-change baseline; 33.7% coverage from its 80% band |
| **Investor data** | 500 investors, 35,280 transactions | **Synthetic**, used for the Investor Analytics demo page only |
<!-- metrics:end -->

The numbers above come from [`docs/metrics.json`](docs/metrics.json), which a script builds from the data. The exception is the fund and AMC count in the Power BI screenshots, which is entered by hand. A test fails if this table drifts from it. Quote project numbers from that file only.

---

## 🎯 Business Problem

Mutual fund data comes from several sources, and raw returns alone don't show how much risk a fund took. This project brings the sources together, calculates risk-adjusted metrics, and uses them to answer the business question above. Investor reporting is shown with synthetic data only.

---

## 🏗️ Architecture

```
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  Data Sources    │     │  Python          │     │  Star Schema     │
│  AMFI India      │────▶│  Ingest, clean,  │────▶│  PostgreSQL and  │
│  Yahoo Finance   │     │  calculate       │     │  Azure SQL*      │
│  Synthetic       │     │  metrics         │     │  5 Dim + 4 Fact  │
│  investor data   │     └──────────────────┘     └──────────────────┘
│  (generated)     │              │                        │
└──────────────────┘              ▼                        ▼
                         ┌──────────────────┐     ┌──────────────────┐
                         │  Streamlit App   │     │  Power BI        │
                         │  (repo snapshot) │     │  4-page report   │
                         │                  │     │                  │
                         └──────────────────┘     └──────────────────┘
```

\* Azure SQL was used during the 2026 trial only.

**Data flow:** Python fetches AMFI and Yahoo Finance data → cleans it → loads a **star schema** (5 dimension + 4 fact tables) → calculates the metrics → Power BI and Streamlit present the results. Prophet is used separately to explore NAV trends.

**What ran on Azure, and what didn't:**

| Part | Status |
|---|---|
| Azure SQL Database, Blob Storage | Used during the trial. Azure SQL was loaded with Python |
| ADF copy pipeline (`pl_raw_to_sql`) | One manual test run succeeded ([screenshot](docs/screenshots/Pipeline%20success.png)) |
| ADF orchestrator, daily trigger, failure alert | Designed, not deployed |
| Azure Function for daily metrics | Tested locally, not deployed |

The files and a known design problem are in [`archive/azure_trial_2026/`](archive/azure_trial_2026/README.md).

Full diagram: [`docs/architecture/architecture.md`](docs/architecture/architecture.md)

### Star Schema (5 Dim + 4 Fact)

- **Dimensions:** `Dim_Date`, `Dim_AMC`, `Dim_Category`, `Dim_Fund`, `Dim_Investor`
- **Facts:** `Fact_NAV`, `Fact_Transactions`, `Fact_SIP`, `Fact_Returns`

DDL: [`scripts/sql/ddl/`](scripts/sql/ddl/) · Views: [`scripts/sql/views/`](scripts/sql/views/) · Procs: [`scripts/sql/procs/`](scripts/sql/procs/)

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Cloud** | Azure Blob Storage, SQL Database, Data Factory (2026 trial only) |
| **Database** | PostgreSQL (local) + Azure SQL Database (2026 trial only) |
| **ETL** | Python (pandas) + one tested Azure Data Factory copy pipeline |
| **Analytics** | Python (pandas, numpy, scipy) |
| **ML** | Prophet (NAV trend exploration) |
| **BI** | Power BI Desktop — 4 pages, 37 DAX measures |
| **App** | Streamlit (deployed on Streamlit Community Cloud) |
| **Version Control** | Git + GitHub |

---

## 📊 Dashboard Pages (Power BI)

📥 **Download:** [Power BI Dashboard (.pbix)](powerbi/mf_analytics_dashboard.pbix) (Git LFS) ·
🖼️ **Screenshots:** [docs/screenshots/](docs/screenshots/)

> The download is the rebuilt 9-page report. The page list and screenshots below still show the earlier 4-page version.

1. **Executive Overview** — fund counts, top funds, fund mix, risk vs return
2. **Fund Performance Analytics** — CAGR by asset class, benchmark comparison, Sharpe heatmap
3. **Investor Analytics** — SIP trends, segmentation, redemption rate (synthetic demo data: 500 investors)
4. **Risk & Volatility** — volatility heatmap, drawdown, beta by asset class

---

## 🖼️ Dashboard Screenshots

**Page 1 — Executive Overview**
![Executive Overview](docs/screenshots/page1_executive.png)

**Page 2 — Fund Performance Analytics**
![Fund Performance](docs/screenshots/page2_performance.png)

**Page 3 — Investor Analytics (synthetic data)**
![Investor Analytics](docs/screenshots/page3_investor.png)

**Page 4 — Risk & Volatility**
![Risk & Volatility](docs/screenshots/page4_risk.png)

**Azure Data Factory — one test run of the copy pipeline**
![Azure Data Factory copy pipeline test run](docs/screenshots/Pipeline%20success.png)

---

## 📈 Financial Metrics Implemented

- CAGR (Compound Annual Growth Rate)
- Rolling Returns (1Y, 3Y, 5Y)
- Alpha, Beta (vs Nifty 50 benchmark)
- Sharpe Ratio, Sortino Ratio, Treynor Ratio
- Standard Deviation, Volatility
- Maximum Drawdown

---

## 🤖 ML Module

**NAV Trend Exploration (Prophet)** separates a fund's trend from noise and shows its direction and how far the NAV sits from it. It is not a forecast: in a [walk-forward backtest](docs/analysis/trend_backtest/README.md) across 11 ETFs, Prophet lost to a no-change baseline at 30, 60 and 90 days, and its 80% band held only about a third of the time.

```bash
python scripts/ml/nav_trend.py --fund-code NIFTYBEES.NS   # trend scenario for one fund
python scripts/ml/backtest_nav_trend.py                   # walk-forward backtest
streamlit run streamlit/app.py                            # interactive app
```

---

## ▶️ How to Run

### 1. Setup

```bash
# Clone repo
git clone https://github.com/Skpkush/mf-analytics-platform.git
cd mf-analytics-platform

# Create virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env            # Windows: copy .env.example .env
# Edit .env with your PostgreSQL credentials (not needed for the app)
```

### 2. Ingest data

```bash
python scripts/ingestion/fetch_yahoo_finance.py
python scripts/ingestion/fetch_amfi_nav.py
```

### 3. Transform & load (build the star schema)

```bash
# Clean and validate NAV / transaction history
python scripts/transformation/clean_nav.py
python scripts/transformation/clean_transactions.py

# Create the schema (DDL), then load dimensions and facts
python scripts/etl/run_ddl.py
python scripts/etl/load_dimensions.py
python scripts/etl/load_facts.py
```

### 4. Compute analytics

```bash
python scripts/analytics/metrics_returns.py        # CAGR, rolling returns
python scripts/analytics/metrics_risk.py           # volatility, drawdown
python scripts/analytics/metrics_market.py         # beta, alpha
python scripts/analytics/metrics_risk_adjusted.py  # Sharpe, Sortino, Treynor (Treynor needs beta)
```

### 5. Explore trends and run the advisor analysis

```bash
python scripts/ml/nav_trend.py --list                       # funds with enough history
python scripts/ml/nav_trend.py --fund-code NIFTYBEES.NS     # trend plus 30/60/90-day scenario
python scripts/transformation/adjust_nav.py                 # fix unit splits and bad prices
python scripts/etl/build_app_snapshot.py                    # daily prices for the app's charts
python scripts/ml/backtest_nav_trend.py                     # is the trend a usable prediction?
python scripts/analytics/moderate_risk_shortlist.py         # the 5-fund business question
python scripts/etl/build_marts.py                           # final tables in data/marts/
python scripts/analytics/build_metrics_manifest.py          # refresh docs/metrics.json + README table
```

### 6. Explore the dashboard & app

- **Power BI:** open `powerbi/mf_analytics_dashboard.pbix`. The data is inside the file, so it opens without a database. To refresh it, first set the `DataFolder` parameter to your own `data/marts` folder.
- **Streamlit:** `streamlit run streamlit/app.py` → open `http://localhost:8501` (no database needed, it reads the repo snapshot; deploy notes in [`streamlit/README.md`](streamlit/README.md)).

> The Azure scripts (`scripts/etl/run_azure_etl.py`, `scripts/etl/trigger_adf_pipeline.py`) are kept for reference. The trial has ended, so they won't run without a new Azure account.

---

## 📁 Project Structure

```
mf-analytics-platform/
├── archive/
│   └── azure_trial_2026/     # Azure trial files: what ran, what didn't, and why it was retired
├── data/
│   ├── raw/                  # AMFI + Yahoo source parquet
│   ├── processed/            # Cleaned, transformed data
│   └── app/                  # Snapshot the Streamlit app runs from
├── docs/
│   ├── analysis/             # Moderate-risk shortlist + trend backtest
│   ├── architecture/         # Architecture diagrams + Mermaid
│   ├── case_study/           # Case study PDF (planned)
│   ├── screenshots/          # Dashboard + pipeline screenshots
│   ├── daily_log.md          # Day-by-day build log
│   ├── data_dictionary.md    # Schema + field definitions
│   └── metrics.json          # Numbers of record
├── notebooks/
│   └── 01_data_exploration.ipynb  # EDA notebook
├── powerbi/
│   ├── mf_analytics_dashboard.pbix     # 9-page report (Git LFS)
│   └── theme_mf_analytics.json         # Navy theme file
├── scripts/
│   ├── ingestion/            # AMFI + Yahoo Finance data acquisition
│   ├── transformation/       # Cleaning, validation, feature engineering
│   ├── etl/                  # DDL run, dimension/fact load, Azure ETL
│   ├── analytics/            # Metrics, advisor shortlist, numbers of record
│   ├── ml/                   # Prophet NAV trend + walk-forward backtest
│   └── sql/
│       ├── ddl/              # CREATE TABLE scripts (star schema)
│       ├── views/            # Analytical views (vw_fund_performance)
│       └── procs/            # Stored procedures
├── streamlit/
│   ├── .streamlit/           # Theme + secrets template
│   ├── views/                # 6 app pages (Explorer, Trend, Risk, SIP, Portfolio, Advisor)
│   ├── utils/                # DB, metrics, charts utilities
│   ├── app.py                # Home page + KPI cards
│   ├── Dockerfile            # Container definition
│   ├── docker-compose.yml    # VPS deployment config (alternative)
│   ├── requirements.txt      # App-only dependencies
│   └── README.md             # Deploy instructions
├── tests/
│   ├── conftest.py           # Pytest fixtures
│   ├── test_data_quality.py  # Data quality unit tests
│   ├── test_streamlit_pages.py  # Opens all 7 app pages without a database
│   └── test_analysis_and_numbers.py  # Shortlist logic + number checks
├── .env.example              # Environment variable template
├── .gitignore                # Secrets + venv excluded
├── CLAUDE.md                 # Claude Code project context
├── PROJECT_PLAN.md           # Week-by-week execution plan
├── requirements.txt          # Full Python dependencies
└── README.md
```

---

## 📄 Documentation

- [Architecture](docs/architecture/architecture.md)
- [Project Plan](PROJECT_PLAN.md)
- [Data Dictionary](docs/data_dictionary.md)
- [KPI Definitions](docs/kpi_definitions.md)
- [Numbers of record](docs/metrics.json)
- [Moderate-risk shortlist](docs/analysis/moderate_risk/README.md)
- [Trend backtest](docs/analysis/trend_backtest/README.md)

---

## 📜 License

MIT License — see [LICENSE](LICENSE).

---

## 👤 Author

**Sumit Kumar Prajapat**
Data Analyst | Analytics Engineer | 
📧 sumitkprajapat29@gmail.com
🔗 [GitHub](https://github.com/Skpkush)

---

_Last updated: December 2026_
