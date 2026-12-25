# 🏗️ Architecture — Mutual Fund Analytics Platform

> **What is live:** the Streamlit app and the files in this repo. Azure was used in a 15-day trial in 2026 and is no longer running. Parts marked "designed, not deployed" were written but never ran in Azure.

## High-Level Architecture (Mermaid)

```mermaid
graph TB
    subgraph "Data Sources"
        YF[Yahoo Finance API]
        AMFI[AMFI India NAV]
        SYN[Synthetic investor data<br/>generated]
        NSE[Nifty 50 Benchmark]
    end

    subgraph "Ingestion Layer"
        PY1[Python Ingestion Scripts]
    end

    subgraph "Azure trial, 2026 (not running)"
        BLOB[Azure Blob Storage<br/>Raw Layer]
        ADF[Azure Data Factory<br/>Copy pipeline, one test run]
        SQL[(Azure SQL Database<br/>Star Schema)]
        FN[Azure Function<br/>Designed, not deployed]
    end

    subgraph "Analytics Layer"
        PY2[Python Analytics<br/>Financial Metrics]
        ML[Prophet ML<br/>NAV Trend Exploration]
    end

    subgraph "Presentation Layer"
        PBI[Power BI Report<br/>9 Pages]
        ST[Streamlit App<br/>Client-Facing]
    end

    subgraph "Deployment"
        VPS[Streamlit Community Cloud<br/>Reads the repo snapshot]
    end

    YF --> PY1
    AMFI --> PY1
    SYN --> PY1
    NSE --> PY1
    PY1 --> BLOB
    BLOB --> ADF
    ADF --> SQL
    PY1 --> SQL
    SQL -.-> FN
    FN -.-> SQL
    SQL --> PY2
    PY2 --> SQL
    SQL --> ML
    SQL --> PBI
    SQL --> ST
    ST --> VPS

    classDef azure fill:#0078D4,stroke:#005A9E,color:#fff
    classDef source fill:#28A745,stroke:#1E7E34,color:#fff
    classDef python fill:#FFD43B,stroke:#306998,color:#000
    classDef presentation fill:#F7B500,stroke:#C28C00,color:#000

    class BLOB,ADF,SQL,FN azure
    class YF,AMFI,SYN,NSE source
    class PY1,PY2,ML python
    class PBI,ST,VPS presentation
```

---

## Component Detail

### 1. Data Sources
| Source | Data | Format |
|---|---|---|
| Yahoo Finance API | ETF prices and benchmark indices, including Nifty 50 | API |
| AMFI India | Official Indian mutual fund NAV | Text file |
| Synthetic investor data (generated) | Investors, transactions, SIPs | Created by `clean_transactions.py` |

All fetches were run by hand. Nothing refreshes daily.

### 2. Ingestion Layer
- **Tech:** Python (requests, yfinance, pandas)
- **Output:** dated Parquet files in `data/raw/`

### 3. Storage Layer (Azure Blob, trial only)
- **Containers:** `raw/` and `processed/`, holding the cleaned Parquet files

### 4. Orchestration (Azure Data Factory, trial only)
- **`pl_raw_to_sql`:** Blob → Azure SQL copy pipeline. One manual test run succeeded on 2026-05-30.
- **`pl_transform_facts`:** daily orchestrator. Designed, not deployed.
- **`tr_daily_6am_ist`:** daily trigger. Designed, not deployed.
- **`alert_adf_failure`:** failure email alert. Designed, not deployed.

### 5. Data Warehouse (PostgreSQL locally, Azure SQL during the trial)
- **Schema:** Star schema (Kimball-style)
- **Fact Tables:** `Fact_NAV`, `Fact_Transactions`, `Fact_SIP`, `Fact_Returns`
- **Dimension Tables:** `Dim_Fund`, `Dim_Date`, `Dim_Investor`, `Dim_AMC`, `Dim_Category`
- **Azure tier:** Basic
- **Indexes:** documented in `scripts/sql/ddl/`

### 6. Compute (Azure Function)
- **Status:** `fn_compute_daily_metrics` was designed and tested locally, not deployed.
- **Purpose:** recalculate the `Fact_Returns` metrics each day

### 7. Secrets
- Credentials are kept in a local `.env` file, which Git ignores

### 8. Analytics Layer (Python)
- **Modules:** `metrics_returns.py`, `metrics_risk.py`, `metrics_risk_adjusted.py`, `metrics_market.py`
- **Libraries:** numpy, pandas, scipy

### 9. ML Layer (Prophet)
- **Model:** Facebook Prophet (additive, with yearly seasonality)
- **Use:** trend exploration with a 30/60/90 day scenario. Not a forecast: see `docs/analysis/trend_backtest/`
- **Band:** 80%

### 10. BI Layer (Power BI)
- **Mode:** Import mode, from the parquet files in `data/marts/`. To refresh, set the `DataFolder` parameter to that folder.
- **Pages:** 9 (Summary, Market Overview, Sector Analysis, Fund Finder, Risk, Cost, Advisor Shortlist, Fund Detail, Investor Demo), plus a hover card
- **Measures:** 67 DAX measures
- **Security:** the `AMC_HDFC` role limits a fund house to its own funds
- **Distribution:** PBIX file and PBIP text files in this repo

### 11. Application Layer (Streamlit)
- **Framework:** Streamlit 1.58
- **Data source:** `data/marts/`, plus daily prices in `data/app/`. No database is contacted by default.
- **Pages:** 6 (Fund Explorer, Trend Explorer, Risk Dashboard, SIP Calculator, Portfolio Analyzer, Advisor Shortlist)
- **Optional database:** set `USE_DATABASE=true` to read from PostgreSQL. If it can't be reached, the app uses these files.
- **Deployment:** Streamlit Community Cloud

---

## Data Flow

**What actually ran:**

1. Python scripts fetched AMFI and Yahoo Finance data into `data/raw/`.
2. Python cleaned it and loaded the star schema, first in PostgreSQL and then in Azure SQL.
3. Python calculated the metrics.
4. Power BI and the Streamlit app both read the final tables in `data/marts/`.

**Intended daily schedule (designed, never ran):** ingestion at 05:00 IST, Blob upload at 05:30, ADF copy at 06:00, fact loads at 06:15, metrics at 07:00 and report refresh at 07:30.

---

## Decisions & Trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| Azure SQL DB Basic tier | Free trial budget | Slow on large queries; mitigated by indexes |
| Prophet over LSTM | Lower compute, interpretable | Less accurate for nonlinear shocks |
| Import mode in Power BI (not DirectQuery) | Faster dashboards | Data goes stale without a refresh |
| Streamlit over Dash | Faster dev, simpler | Less customizable |
| PostgreSQL fallback | Azure trial expires in 15 days | Duplicate data layer to maintain |
| Streamlit Community Cloud over self-hosted VPS | Free, no server to maintain, public URL | Less control; cold starts on idle |

---

## Scalability Notes

- **Current scale:** see the NAV row counts in [`docs/metrics.json`](../metrics.json)
- **Likely bottlenecks with more data:**
  - Power BI Import mode → switch to DirectQuery or aggregations
  - Full reload on every run → switch to incremental refresh
  - SQL Basic tier → upgrade to Standard or Premium
  - Prophet training → batch with Azure Batch or Databricks

---

## Future Enhancements (Out of MVP Scope)

- Monte Carlo simulation for portfolio risk
- Efficient Frontier optimization
- Investor churn ML model
- Real-time NAV streaming via Event Hubs
- Mobile app (React Native + same SQL backend)
