# Mutual Fund Analytics Platform

## 💼 Business Question

**Which 5 funds should an advisor suggest to a moderate-risk client?**

Starting from 186 Direct-Growth schemes in seven suitable categories, the screen applies a risk gate relative to the Nifty 50, then picks the best-scoring basket under diversification limits. A walk-forward test shows what the method does and does not deliver:

| Approach | Avg 1Y return | Avg worst fall |
|---|---:|---:|
| **This shortlist** | **7.92%** | **−4.15%** |
| Same-category peers | 8.35% | −5.35% |
| Top 5 by last year's return | 6.93% | −6.06% |

**The finding:** the edge is smaller falls, not higher returns. It earned 0.43 percentage points a year less than peers, while the worst fall was shallower in all 18 overlapping test windows.

**How far to trust it:** I then tried to break the result with weekly start dates and fairer comparisons. Against random baskets with the same category mix, the average gap in worst fall was 0.78 points. Without the funds that behaved like they held at least 10% gold, it was 0.13 points. So most of the benefit came from funds holding gold. [See the stress test](docs/analysis/moderate_risk/stress_test.md).

The full answer, method and limits are in [`docs/analysis/moderate_risk/`](docs/analysis/moderate_risk/README.md), and in the app's Advisor Shortlist page. This is a historical analysis, not investment advice.

---

## 📌 About the Project

A portfolio project on Indian mutual fund data: Python ingestion, a star schema, risk and return metrics, a Power BI report and a Streamlit app.

**Built by:** Sumit Kumar Prajapat | [GitHub: Skpkush](https://github.com/Skpkush)

**Status:** Data was loaded to Azure SQL with Python during a 15-day trial, and one parameterised ADF copy pipeline was run successfully. The daily orchestrator and trigger were designed but not deployed. The app runs from a data snapshot in this repo and needs no database.

**🔴 Live Demo:** [mf-analytics-platform.streamlit.app](https://mf-analytics-platform-nmndaxxuzmzhckvswpue3h.streamlit.app/)

[![Checks](https://github.com/Skpkush/mf-analytics-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Skpkush/mf-analytics-platform/actions/workflows/ci.yml)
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
| **Live schemes** | 8,919 across 55 AMCs | NAV from the 15 days before 2026-12-27 |
| **Schemes listed by AMFI** | 14,561 across 56 AMCs | Includes closed and matured schemes |
| **Daily NAV rows** | 10,976,791 | 13,353 schemes, 2021-06-02 to 2026-12-27 |
| **ETFs + benchmark indices** | 11 + 5 | The series behind the app's risk and trend pages |
| **Star schema** | 5 dimension + 4 fact tables | `Dim_Fund` holds 14,577 rows: listed schemes + ETFs + indices |
| **Power BI** | 9 pages, 67 DAX measures | 3,514 funds from 50 fund houses that pass the data checks |
| **Streamlit app** | 7 pages | Runs from a repo snapshot, no database needed |
| **Moderate-risk shortlist** | 186 → 51 → 5 funds | Average drawdown -4.15% vs -5.35% for peers, 18 test windows |
| **Trend model check** | 7.9% vs 5.8% error at 90 days | Prophet vs a no-change baseline; 31.7% coverage from its 80% band |
| **Investor data** | 500 investors, 35,280 transactions | **Synthetic**, used for the Investor Demo page only |
<!-- metrics:end -->

The numbers above come from [`docs/metrics.json`](docs/metrics.json), which a script builds from the data. A test fails if this table drifts from it. Quote project numbers from that file only.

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
                         │  (repo snapshot) │     │  9-page report   │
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
| **BI** | Power BI Desktop: 9 pages, 67 DAX measures, row-level security |
| **App** | Streamlit (deployed on Streamlit Community Cloud) |
| **Version Control** | Git + GitHub |

---

## 📊 Power BI Report

📥 **Download:** [Power BI report (.pbix, 7 MB)](powerbi/mf_analytics_dashboard.pbix) (Git LFS) ·
🗂️ **Source files:** [powerbi/report/](powerbi/report/)

1. **Summary**: the main findings, with a button to each topic
2. **Market Overview**: how often each asset group beat the Nifty 50, and how returns change by year
3. **Sector Analysis**: return, worst fall and yearly results for 11 sectors
4. **Fund Finder**: rank categories and funds by a metric you choose
5. **Risk**: worst falls, and behaviour when the Nifty 50 rose or fell
6. **Cost**: what a Regular plan costs compared with the Direct plan of the same fund
7. **Advisor Shortlist**: the five funds, how they were chosen, and what to check
8. **Fund Detail**: one fund in full, opened by right-clicking it on another page
9. **Investor Demo**: client reporting with **synthetic** data

**What was checked**

- **The numbers:** 72 card values, read from the report under different filters, all matched a separate SQL calculation on the May 2026 data. They need reading again on the December data. [See the check](docs/powerbi/reconciliation.md).
- **The speed:** every visual timed loads in under 1 second. The earlier version had one chart that took about 38 seconds. [See the timings](docs/powerbi/performance.md).
- **Who sees what:** a role limits a fund house to its own funds and keeps the Nifty 50 for comparison. [See the test](docs/powerbi/row_level_security.md).

---

## 🖼️ Report Screenshots

**Summary**
[![Summary](docs/screenshots/powerbi_1_summary.png)](docs/screenshots/powerbi_1_summary.png)

**Sector Analysis**
[![Sector Analysis](docs/screenshots/powerbi_3_sector_analysis.png)](docs/screenshots/powerbi_3_sector_analysis.png)

**Fund Finder**
[![Fund Finder](docs/screenshots/powerbi_4_fund_finder.png)](docs/screenshots/powerbi_4_fund_finder.png)

**Risk**
[![Risk](docs/screenshots/powerbi_5_risk.png)](docs/screenshots/powerbi_5_risk.png)

**The other five pages** (click to enlarge)

| | |
|---|---|
| **Market Overview**<br>[![Market Overview](docs/screenshots/powerbi_2_market_overview.png)](docs/screenshots/powerbi_2_market_overview.png) | **Cost**<br>[![Cost](docs/screenshots/powerbi_6_cost.png)](docs/screenshots/powerbi_6_cost.png) |
| **Advisor Shortlist**<br>[![Advisor Shortlist](docs/screenshots/powerbi_7_advisor_shortlist.png)](docs/screenshots/powerbi_7_advisor_shortlist.png) | **Fund Detail**<br>[![Fund Detail](docs/screenshots/powerbi_8_fund_detail.png)](docs/screenshots/powerbi_8_fund_detail.png) |
| **Investor Demo (synthetic data)**<br>[![Investor Demo](docs/screenshots/powerbi_9_investor_demo.png)](docs/screenshots/powerbi_9_investor_demo.png) | **Data model**<br>[![Data model](docs/screenshots/powerbi_model.png)](docs/screenshots/powerbi_model.png) |

The earlier 4-page version is in [archive/dashboard_4_pages/](archive/dashboard_4_pages/README.md).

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

You need Python 3.11 and Git. No database, account or password is needed: the raw data is in the repo. The Power BI file also needs [Git LFS](https://git-lfs.com), which Git for Windows includes.

### 1. Setup

```bash
git clone https://github.com/Skpkush/mf-analytics-platform.git
cd mf-analytics-platform

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Build everything

```bash
python -m scripts.run_all
```

This one command rebuilds the 13 tables in `data/marts/`, the shortlist and its stress test, the trend backtest, and the numbers in this README. The first run also installs dbt in its own environment, `venv-dbt`, because dbt needs an older `protobuf` than the app. dbt may use up to 8 GB of memory.

On the author's PC it took about 20 minutes, after 6 minutes to install the packages. It rebuilds files that are already in the repo, so you can skip it if you only want to look around. Afterwards, git may list a table or two in `data/marts/` as changed. Without new data, that is only rounding in the last digits.

### 3. Open the app and the report

- **Power BI:** open `powerbi/mf_analytics_dashboard.pbix`. The data is inside the file, so it opens without a database. To refresh it, first set the `DataFolder` parameter to your own `data/marts` folder.
- **Streamlit:** `streamlit run streamlit/app.py` → open `http://localhost:8501` (no database needed, it reads the repo snapshot; deploy notes in [`streamlit/README.md`](streamlit/README.md)).

### 4. Check the results

```bash
python -m pytest                                    # all tests
python -m scripts.analysis.check_dbt_parity         # compare every dbt table with a separate Python version
```

### 5. Work with dbt

```bash
cd dbt                                              # dbt must run from this folder
../venv-dbt/Scripts/dbt build --profiles-dir .      # build and test every table; venv-dbt/bin/dbt on Mac or Linux
../venv-dbt/Scripts/dbt run-operation publish --profiles-dir . --args "{folder: ../data}"   # write data/marts
../venv-dbt/Scripts/dbt source freshness --profiles-dir .    # fails when the NAVs are more than 10 days old
../venv-dbt/Scripts/dbt docs generate --profiles-dir .       # table docs; open them with "dbt docs serve"
```

The [`dbt docs`](.github/workflows/dbt_docs.yml) workflow publishes the table docs with GitHub Pages.

### 6. Get newer data

```bash
python scripts/ingestion/fetch_yahoo_finance.py     # new files in data/raw; old ones are never overwritten
python scripts/ingestion/fetch_amfi_nav.py
python -m scripts.run_all
```

The written conclusions don't update themselves. Many of them have tests, which fail when the new numbers no longer match the text.

To add only the newest NAVs without touching the project's own files:

```bash
python -m scripts.etl.daily_load    # adds new NAVs and rebuilds every table in data/daily/
```

The [`Daily NAV load`](.github/workflows/daily_nav.yml) workflow is scheduled to do the same on GitHub from Tuesday to Saturday morning. It adds only new or corrected NAVs, saves the result to the `data-latest` release after every check has passed, and opens an issue when a run fails or a large NAV move needs a person's decision. The live app and the Power BI report don't update daily. They use the files in `data/marts/`, and Power BI is refreshed by hand.

### 7. Look at one fund's trend

```bash
python scripts/ml/nav_trend.py --list                       # funds with enough history
python scripts/ml/nav_trend.py --fund-code NIFTYBEES.NS     # trend plus 30/60/90-day scenario
```

### 8. Older PostgreSQL version (optional)

The first version of this project loaded a star schema into PostgreSQL. Nothing above needs it. To run it, copy `.env.example` to `.env` and enter your own PostgreSQL details.

```bash
python scripts/etl/run_ddl.py                      # create the tables
python scripts/etl/load_dimensions.py
python scripts/etl/load_facts.py
python scripts/analytics/metrics_returns.py        # CAGR, rolling returns
python scripts/analytics/metrics_risk.py           # volatility, drawdown
python scripts/analytics/metrics_market.py         # beta, alpha
python scripts/analytics/metrics_risk_adjusted.py  # Sharpe, Sortino, Treynor (Treynor needs beta)
```

> The Azure scripts (`scripts/etl/run_azure_etl.py`, `scripts/etl/trigger_adf_pipeline.py`) are kept for reference. The trial has ended, so they won't run without a new Azure account.

---

## 📁 Project Structure

```
mf-analytics-platform/
├── archive/
│   ├── azure_trial_2026/     # Azure trial files: what ran, what didn't, and why it was retired
│   └── dashboard_4_pages/    # Screenshots of the earlier Power BI report
├── data/
│   ├── raw/                  # AMFI + Yahoo source parquet
│   ├── processed/            # Cleaned, transformed data
│   ├── marts/                # 13 final tables, made by dbt
│   ├── snapshots/            # History of fund category changes
│   └── app/                  # Snapshot the Streamlit app runs from
├── dbt/                      # dbt project: staging, intermediate, marts, tests
├── docs/
│   ├── analysis/             # Moderate-risk shortlist + trend backtest
│   ├── architecture/         # Architecture diagrams + Mermaid
│   ├── case_study/           # Case study PDF (planned)
│   ├── screenshots/          # Dashboard + pipeline screenshots
│   ├── daily_log.md          # Day-by-day build log
│   ├── data_dictionary.md    # Schema + field definitions
│   └── metrics.json          # Numbers of record
├── notebooks/
│   └── 01_data_exploration.ipynb  # Data exploration, with saved charts
├── powerbi/
│   ├── mf_analytics_dashboard.pbix     # 9-page report (Git LFS)
│   ├── report/                         # The same report as text files (PBIP)
│   └── theme_mf_analytics.json         # Navy theme file
├── scripts/
│   ├── run_all.py            # One command that builds everything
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
├── requirements-dbt.txt      # dbt only, in its own environment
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
