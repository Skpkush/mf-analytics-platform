# Daily Log — Mutual Fund Analytics Platform

> Paths starting with `azure/` in older entries now live in `archive/azure_trial_2026/`.

---

## Day 1 — 2026-05-29

**Completed:**
- Virtual environment verified (Python 3.14.3, all deps importable)
- AMFI ingestion working: 14,368 schemes, 51 AMCs, 0 null NAVs, date range 2008-10-02 → 2026-05-28 (544 KB parquet)
- Yahoo Finance ingestion working: 11/16 ETF tickers (12,489 rows) + 5/5 benchmarks (6,165 rows), date range 2021-05-31 → 2026-05-28
- Fixed Windows cp1252 UnicodeEncodeError in logging setup for both ingestion scripts (UTF-8 reconfigure on StreamHandler)
- All 3 parquet files saved to `data/raw/`

**Known issues / Day 2 action items:**
- 5 ETF tickers returned empty (possibly delisted): ICICINIFTY.NS, KOTAKNV20.NS, UTINIFTETF.NS, ICICIPRAMC.NS, ICICIBANKN.NS — verify replacement tickers during Day 2 cleaning
- 1 null close value in ETF data, 5 null close values in benchmark data — handle in `clean_nav.py`

**Applications submitted:** 0/10 — pending (evening session)

**Blockers:** None

**Tomorrow (Day 2):**
- Build `scripts/transformation/clean_nav.py` — handle missing dates, outliers, null NAVs
- Build `scripts/transformation/clean_transactions.py` — investor data cleanup
- Build `scripts/transformation/data_quality.py` — schema enforcement, anomaly detection
- Write unit tests for data quality checks
- Fix the 5 failed Yahoo Finance ETF tickers
- Commit: `feat: data cleaning + quality framework`

---

## Day 2 — 2026-05-29

**Completed:**
- Built `scripts/transformation/data_quality.py` — reusable quality checks: completeness, schema, freshness, duplicates, anomaly detection, quality report
- Built `scripts/transformation/clean_nav.py` — cleans Yahoo ETF + benchmark + AMFI parquets into unified schema; drops 6 trailing null rows (2026-05-28 unsettled market data); flagged 1 outlier in ETF data
- Built `scripts/transformation/clean_transactions.py` — generates reproducible synthetic SIP dataset (35,280 transactions, 500 investors, 30 real AMFI scheme codes, 36 months); framework ready for real Kaggle data via --input flag
- Built `tests/test_data_quality.py` — 28 unit tests, all passing
- Fixed pandas 3.x `str` vs `object` dtype issue in `check_schema`
- Fixed `.str.title()` corrupting "SIP" → "Sip" in transaction type normalisation
- Added `tests/conftest.py` for sys.path resolution in pytest
- Installed pytest into venv

**Processed outputs saved:**
- `data/processed/nav_yahoo_clean_20260529.parquet` — 18,648 rows (ETFs + benchmarks), 593 KB
- `data/processed/nav_amfi_clean_20260529.parquet` — 14,368 rows, 400 KB
- `data/processed/transactions_clean_20260529.parquet` — 35,280 rows, 599 KB

**Applications submitted:** 0/10 — pending (evening session)

**Blockers:** None

**Tomorrow (Day 3):**
- Design star schema: Dim_Fund, Dim_Date, Dim_Investor, Dim_AMC, Dim_Category
- Write DDL scripts in `sql/ddl/`
- Set up local PostgreSQL, create database `mf_analytics`
- Run DDL, verify schema
- Commit: `feat: star schema DDL`

---

## Day 3 — 2026-05-29

**Completed:**
- Designed full star schema from real data (inspected processed parquets before designing)
- Wrote 10 DDL files in `sql/ddl/` (PostgreSQL 18, dbo schema)
  - 5 dimension tables: Dim_Date (17 cols), Dim_AMC (3), Dim_Category (5), Dim_Fund (14), Dim_Investor (8)
  - 4 fact tables: Fact_NAV (11), Fact_Transactions (9), Fact_SIP (9), Fact_Returns (17)
  - 26 total indexes/constraints: 9 PKs, 8 UNIQUEs, 9 non-unique indexes, business-logic CHECKs
- Wrote `scripts/etl/run_ddl.py` — creates DB if absent, runs all DDL files in order, idempotent
- Created `mf_analytics` database on local PostgreSQL 18
- Verified: 9 tables, 95 constraints, 26 indexes — all in `dbo` schema
- Fixed `COMMENT ON INDEX` to require `dbo.` schema prefix (PostgreSQL indexes inherit table schema)
- Fixed all `CREATE INDEX` to `IF NOT EXISTS` for idempotent re-runs

**Schema state:** All 9 tables empty, ready for Day 4 ETL load.

**Applications submitted:** 0/10 — pending (evening session)

**Blockers:** None

**Tomorrow (Day 4):**
- Build `scripts/etl/load_dimensions.py` — populate all 5 Dim tables from processed parquets
- Build `scripts/etl/load_facts.py` — populate Fact_NAV, Fact_Transactions, Fact_SIP
- Build `scripts/etl/generate_dim_date.py` — generate 2015–2026 date spine
- Verify row counts and referential integrity
- Commit: `feat: ETL pipeline to star schema`

---

## Day 4 — 2026-05-29

**Completed:**
- Built `scripts/etl/load_dimensions.py` — loads all 5 Dim tables with UPSERT, bulk execute_values
  - Dim_Date: 4,383-row Indian FY date spine (2015–2026), vectorised pandas, no loops
  - Dim_AMC: 51 rows, amc_short_name derived from name
  - Dim_Category: 50 rows, dual-regex parser (42 primary + 8 secondary pattern)
  - Dim_Fund: 14,368 AMFI + 16 Yahoo = 14,384 rows; plan/option/base_name parsed from scheme names; ISINs joined from raw parquet
  - Dim_Investor: 500 synthetic investors, seed=42, realistic Indian city/state/age/risk distribution
- Built `scripts/etl/load_facts.py` — loads 3 fact tables with UPSERT + referential integrity check
  - Fact_NAV: 32,607 rows (409 dropped: 29 pre-2015 dates + 380 zero-NAV newly-registered schemes)
  - Fact_Transactions: 35,280 rows, 0 dropped; SHA-256 dedup hash (transaction_hash CHAR(64))
  - Fact_SIP: 28,224 monthly records derived in-memory from txn data (no DB round-trip)
- Added `transaction_hash` column via idempotent migration in load_facts.py (ADD COLUMN IF NOT EXISTS + CREATE UNIQUE INDEX IF NOT EXISTS)
- Fixed: ADD CONSTRAINT IF NOT EXISTS not supported in PostgreSQL — switched to CREATE UNIQUE INDEX IF NOT EXISTS
- Fixed: 380 zero-NAV AMFI rows (newly-registered schemes) filtered at ETL boundary before CHECK constraint
- **Referential integrity: PASSED** — 0 orphan rows in Fact_NAV, 0 orphan rows in Fact_Transactions

**Schema state:** All 8 tables loaded (Fact_Returns remains empty — populated Day 5-6).

**Applications submitted:** 0/10 — pending

**Blockers:** None

**Tomorrow (Day 5):**
- Build `scripts/analytics/metrics_returns.py` — CAGR, rolling returns (1Y/3Y/5Y)
- Build `scripts/analytics/metrics_risk.py` — std dev, volatility, max drawdown
- Validate against known benchmark values (e.g. Nifty 50 published CAGR)
- Commit: `feat: returns + risk metrics`

---

## Day 5 — 2026-05-29

**Completed:**
- Built `scripts/analytics/metrics_returns.py` — return_1y/3y/5y, cagr_1y/3y/5y for 16 Yahoo funds
- Built `scripts/analytics/metrics_risk.py` — std_dev_1y, max_drawdown for 16 Yahoo funds
- Both scripts write to Fact_Returns via column-targeted UPSERT (each script only touches its own columns; Day 6 Sharpe/alpha/beta will safely merge into same rows)
- Fixed bidirectional date gap: data starts 2021-05-31, 5Y target is 2021-05-28 — forward-gap lookup resolved this; NIFTYBEES.NS cagr_5y = 10.19%
- **Validation PASSED**: NIFTYBEES.NS cagr_5y = 10.19% (expected 8–14%), std_dev_1y = 12.09% (expected 8–20%), max_drawdown = -16.11% (non-positive)
- Key metric results: NIFTYBEES.NS CAGR5Y 10.19% | Gold ETF CAGR5Y 24.82% | Nifty IT index CAGR5Y 1.29% (tech correction) | Nifty 50 CAGR5Y 8.94%
- Note: AMFI schemes have only one NAV snapshot — time-series metrics only apply to 16 Yahoo ETF/benchmark funds. Historical AMFI data (fetch_amfi_nav.py --historical) needed for AMFI scheme metrics.
- Note: MON100.NS max_drawdown = -90.13% — data artifact from Yahoo Finance unadjusted corporate action (the is_outlier flag was set for this fund in Day 2 cleaning). Formula is correct.

**Fact_Returns state:** 16 rows (return/CAGR + risk columns populated; Sharpe/Sortino/alpha/beta NULL until Day 6)

**Applications submitted:** 0/10 — pending

**Blockers:** None

**Tomorrow (Day 6):**
- Build `scripts/analytics/metrics_risk_adjusted.py` — Sharpe, Sortino, Treynor (risk-free rate = 6.5% RBI repo)
- Build `scripts/analytics/metrics_market.py` — Alpha, Beta vs Nifty 50 (^NSEI)
- Write SQL views: `vw_fund_performance`, `vw_investor_segmentation`, `vw_risk_summary`
- Write stored procs: `sp_compute_aum`, `sp_top_funds_by_category`
- Commit: `feat: risk-adjusted metrics + SQL analytical layer`

---

## Day 6 — 2026-05-29

**Completed:**
- Built `scripts/analytics/metrics_market.py` — Beta (OLS regression vs ^NSEI, 1,232 common days) + Jensen's Alpha (CAPM-based, longest available CAGR window)
  - Validation PASSED: NIFTYBEES.NS beta=0.8938 (expected 0.85–1.05); ^NSEI self-check beta=1.0, alpha=0.0 ✓
  - LIQUIDBEES.NS beta=-0.0001 (warning fired but economically correct: essentially zero correlation with equity market)
  - Notable: GOLDBEES.NS alpha=18.12% (gold significantly outperformed CAPM prediction); ^CNXIT alpha=-7.53% (IT underperformed)
- Built `scripts/analytics/metrics_risk_adjusted.py` — Sharpe, Sortino, Treynor (Rf=6.5% RBI repo)
  - Validation PASSED: GOLDBEES.NS sharpe=1.50 (positive, cagr_1y=61% >> Rf); NIFTYBEES.NS sharpe=-0.68 (negative, cagr_1y=-2.43% < Rf) ✓
  - Fixed: numpy.float64 passed raw to psycopg2 — added explicit float() cast in upsert
  - LIQUIDBEES.NS extreme values (sharpe=-578, treynor=65,000) are mathematically correct for near-zero-vol cash-equivalent fund
- All SQL objects created via `run_sql_layer.py`:
  - `vw_fund_performance` — 16 rows, all 13 metrics populated, Power BI primary source
  - `vw_investor_segmentation` — 500 investors with invested/redeemed/net/fund-count aggregates
  - `vw_risk_summary` — 16 rows with SEBI riskometer tier (Very Low → Very High) classification
  - `dbo.sp_compute_aum()` — live AUM: units × latest NAV, top fund ~INR 35.9L (synthetic data)
  - `dbo.sp_top_funds_by_category()` — returns 0 rows for AMFI categories (expected: Yahoo ETFs have NULL category; will work once historical AMFI time-series loaded)

**Fact_Returns state:** 16 rows, all 13 metric columns populated (NULL only for HDFCNIFTY/MONIFTY500 cagr_5y due to <3Y history, and LIQUIDBEES extreme ratio values are populated)

**Applications submitted:** 0/10 — pending

**Blockers:** None

**Tomorrow (Day 7):**
- Run end-to-end local pipeline (ingest → clean → ETL → metrics)
- Generate exploratory notebook with key visualizations
- Document data dictionary (`docs/data_dictionary.md`)
- Streamlit fallback test: ensure local Postgres + metrics work standalone
- Commit: `docs: data dictionary + week 1 wrap-up`

---

## Day 7 — 2026-05-29

**Completed:**
- Full end-to-end pipeline run (12 scripts, all passed):
  - Ingestion: AMFI 14,368 schemes ✓ | Yahoo 11/16 ETFs + 5/5 benchmarks ✓
  - Cleaning: 3/3 quality reports PASSED (nav_yahoo, nav_amfi, transactions) ✓
  - ETL: Fact_NAV 32,607 | Fact_Transactions 35,280 | Fact_SIP 28,224 — referential integrity PASSED ✓
  - Metrics: 5/5 validations PASSED (NIFTYBEES cagr_5y=10.19%, beta=0.8938, vol=12.09%, drawdown<0, GOLDBEES sharpe>0) ✓
  - SQL layer: 3 views + 2 stored functions recreated ✓
- Streamlit fallback verification: **8/8 checks PASSED — READY** (all views, sp_compute_aum, date spine, .env, referential integrity)
- Created `notebooks/01_data_exploration.ipynb` — 8 cells: fund metrics table, NAV time series, risk-return scatter, Sharpe ranking, investor segmentation, SIP volume, AUM top 10, schema summary
- Created `docs/data_dictionary.md` — all 9 tables documented (columns, types, PKs/FKs, row counts, examples, known limitations)
- Fixed: Arrow character in verify_streamlit_fallback.py causing cp1252 Windows console error

**Week 1 milestone (Day 7): LOCAL POSTGRESQL + ALL METRICS WORKING — STREAMLIT FALLBACK READY ✓**

**Applications submitted:** 0/10 — pending

**Blockers:** None

**Tomorrow (Day 8 — AZURE STARTS):**
- Activate Azure free trial (set budget alert at INR 500 FIRST)
- Create Resource Group: rg-mf-analytics
- Provision: Storage Account (Blob), Azure SQL Database (Basic tier), Key Vault
- Store credentials in Key Vault
- Commit: `feat: Azure infra provisioned`
- NOTE: Azure 15-day clock starts TODAY — screenshots + Loom video must be done by Day 14

---

## Day 8 — 2026-05-30

**Completed:**
- Azure free trial activated — 15-day cloud window started (expires ~2026-06-13)
- Provisioned in `rg-mf-analytics`: Storage Account (`mfanalyticsstorage29`), Azure SQL Database Basic tier (`mf-analytics-db` on `mf-analytics-server`), containers `raw/` + `processed/` created
- Installed ODBC Driver 18 for SQL Server on Windows 11
- Configured `.env` with all Azure credentials (SQL + Blob); both connections tested and verified
- Deployed full star schema to Azure SQL via `scripts/sql/push_ddl_to_azure.py`:
  - 9 tables (5 dim + 4 fact), 10 indexes, 3 views, 2 stored procedures — 33/33 checks PASSED
  - T-SQL conversions: BOOLEAN→BIT, SERIAL→IDENTITY(1,1), TIMESTAMPTZ→DATETIMEOFFSET, CREATE OR ALTER VIEW/PROCEDURE
- Ran full ETL pipeline to Azure SQL via `scripts/etl/run_azure_etl.py` (pyodbc + fast_executemany):
  - Dim_Date 4,383 | Dim_AMC 51 | Dim_Category 50 | Dim_Fund 14,384 | Dim_Investor 500
  - Fact_NAV 32,607 | Fact_Transactions 35,280 | Fact_SIP 28,224 | Fact_Returns 16
  - All 5 metric validations PASSED (NIFTYBEES cagr_5y=10.19%, beta=0.8938, vol=12.09%, GOLDBEES sharpe=1.50)
- All 3 views return correct data on Azure SQL
- SQL files moved from `sql/` → `scripts/sql/` to follow project structure convention

**Azure SQL state:** Fully loaded — identical to local PostgreSQL. Cloud baseline established.

**Applications submitted:** 0/10 — pending

**Blockers:** None

**Tomorrow (Day 9):**
- Upload processed parquets to Azure Blob Storage (`processed/` container)
- Create ADF instance, import linked services + datasets + pipeline JSON
- Build and test `pl_raw_to_sql` Copy Activity (parameterized)
- Commit: `feat: ADF raw-to-SQL pipeline`

---

## Day 9 — 2026-05-30

**Completed:**
- Uploaded all 3 processed Parquet files to Azure Blob Storage:
  - `raw/` container: nav_amfi_clean (399.7 KB), nav_yahoo_clean (593.7 KB), transactions_clean (599.2 KB)
  - `processed/` container: same 3 files — matches `ds_blob_parquet` dataset path
- Created ADF pipeline JSON definitions under `azure/`:
  - `ls_blob_mfanalytics.json` — AzureBlobStorage linked service (mfanalyticsstorage29)
  - `ls_sql_mfanalytics.json` — AzureSqlDatabase linked service (mf-analytics-db)
  - `ds_blob_parquet.json` — parameterized Parquet source dataset (processed/ container)
  - `ds_sql_table.json` — parameterized AzureSqlTable sink dataset
  - `pl_raw_to_sql.json` — Copy Activity pipeline (p_table_name, p_blob_path, p_pre_copy_script params; retry 2×, timeout 1h, parallelCopies 4)
- Imported all 5 JSON definitions into ADF Studio via portal
- Published ADF artifacts (linked services → datasets → pipeline)
- **Triggered `pl_raw_to_sql` manually — Copy Activity SUCCEEDED ✓**
  - Test run: Dim_AMC table, nav_amfi_clean_20260529.parquet, pre-script: TRUNCATE TABLE dbo.Dim_AMC
- Screenshots captured from ADF Studio Monitor (pipeline run + activity output)
- Added `trigger_adf_pipeline.py` — Python SDK trigger script with browser auth + run polling
- Gitignored `azure/linked_services/ls_*.json` (contain real credentials after placeholder replacement)

**ADF state:** Pipeline `pl_raw_to_sql` live and tested. Ready for Day 10 transformation pipeline + schedule trigger.

**Applications submitted:** 0/10 — pending

**Blockers:** None

**Tomorrow (Day 10):**
- Build `pl_transform_facts` — orchestrates fact table loads via ForEach over all tables
- Add daily schedule trigger (6 AM IST)
- Add monitoring + email alert on pipeline failure
- Commit: `feat: ADF transformation pipeline`

---

## Day 11 — 2026-05-31

**Completed:**
- Fixed Power BI "Total AUM Formatted" measure — root cause: `SUM(Fact_NAV[nav])` was summing 32,607 NAV price rows (meaningless). Correct AUM = `current_units_held` (Fact_SIP latest month) × latest `nav` (Fact_NAV)
  - Created `scripts/sql/views/vw_aum_summary.sql` — mirrors `sp_compute_aum` logic as a plain view (no date param); verified on local PostgreSQL: 30 funds, **₹7.42 Cr** total AUM
  - Correct DAX: `"₹" & FORMAT(SUM(vw_aum_summary[aum_inr]) / 10000000, "0.00") & " Cr"` — import view in Power BI then use this measure
  - Pure-DAX alternative (no new table) also documented using `SUMX(VALUES(Dim_Fund[fund_key]), ...)`
  - Azure SQL push script: `scripts/sql/push_aum_view_to_azure.py` (Azure SQL timed out — likely IP firewall; run once firewall allows)
- Built Azure Function `fn_compute_daily_metrics` (v2 Python programming model):
  - `azure/functions/fn_compute_daily_metrics/compute.py` — self-contained metric computation (no project imports); all 4 metric functions + Fact_SIP refresh + Fact_Returns refresh
  - `azure/functions/fn_compute_daily_metrics/function_app.py` — Timer trigger (01:30 UTC = 7 AM IST) + HTTP trigger (POST /api/compute-metrics, returns JSON summary)
  - `azure/functions/fn_compute_daily_metrics/host.json` — 10-min timeout, 2-retry with 30s delay
  - `azure/functions/fn_compute_daily_metrics/requirements.txt` — 6 deps (azure-functions, numpy, pandas, pyodbc, python-dotenv, scipy)
  - `azure/functions/fn_compute_daily_metrics/test_local.py` — local smoke test against PostgreSQL (no Azure required)
  - All 4 smoke tests PASSED: NIFTYBEES cagr_5y=10.19%, max_drawdown≤0, beta computed, GOLDBEES sharpe=1.55 > 0
- Fact_SIP refresh logic: loads Fact_Transactions from Azure SQL → derives monthly aggregates + cumulative_invested + current_units_held → TRUNCATE + re-INSERT (idempotent)
- Fact_Returns refresh: DELETE + 4-pass recompute (returns/CAGR → risk → market → risk-adjusted) — identical algorithm to `run_azure_etl.py`

**Azure Function state:**
- `fn_compute_daily_metrics` — code complete, smoke-tested locally ✓
- Deployment: `az functionapp deployment source config-zip` or Azure Portal ZIP deploy
- Azure SQL connection: `AZURE_SQL_CONNECTION_STRING` env var (Key Vault ref) or 5 individual vars

**Applications submitted:** 0/10 — pending

**Blockers:** Azure SQL firewall timed out from current IP (need to whitelist IP in Azure Portal before testing against Azure SQL)

**Tomorrow (Day 12):**
- Connect Power BI Desktop to Azure SQL DB
- Build data model (relationships, hierarchies)
- Page 1: Executive Overview (AUM from vw_aum_summary, top funds, KPIs, market summary)
- Page 2: Fund Performance (CAGR trends, rolling returns, benchmark comparison)
- 20+ DAX measures documented
- Commit: `feat: Power BI pages 1-2 + DAX measures`

---

## Day 10 — 2026-05-30

**Completed:**
- Built `azure/pipelines/pl_transform_facts.json` — orchestrator pipeline for daily full load:
  - 3 parallel Validation activities (AMFI, Yahoo, transactions blobs) — poll every 30s, 10-min timeout; pipeline fails gracefully if source blob is absent instead of cryptic copy error
  - `act_foreach_dims`: sequential ForEach over 5 dimension tables in FK-safe order (Date → AMC → Category → Fund → Investor); calls `pl_raw_to_sql` via ExecutePipeline
  - `act_foreach_facts`: sequential ForEach over 3 fact slices (Fact_NAV×2 from Yahoo+AMFI, Fact_Transactions); depends on dims succeeding
  - Blob filename constructed dynamically: `@concat(item().prefix, '_', formatDateTime(pipeline().parameters.p_run_date, 'yyyyMMdd'), '.parquet')`
  - `pl_raw_to_sql` (Day 9) reused unchanged — clean separation of concerns
- Built `azure/triggers/tr_daily_6am_ist.json` — ScheduleTrigger:
  - Fires daily at 00:30 UTC = 6:00 AM IST
  - Injects `@trigger().scheduledTime` as `p_run_date` → pipeline builds correct blob filename
  - 10-min Validation grace window covers blobs deposited up to 6:10 AM IST
- Built `azure/alerts/alert_adf_failure.json` — ARM template:
  - Action Group: email to sumitkprajapat@gmail.com with Common Alert Schema
  - Metric Alert: `PipelineFailedRuns > 0`, 5-min window, 1-min evaluation frequency, severity 2
  - Deploy via Azure Portal → "Deploy a custom template"
- ADF demo run: `pl_raw_to_sql` triggered manually on Day 9, Copy Activity **SUCCEEDED** ✓

**ADF pipeline state:**
- `pl_raw_to_sql` — live, tested Day 9 ✓
- `pl_transform_facts` — JSON complete, ready to import into ADF Studio
- `tr_daily_6am_ist` — JSON complete, activate after importing pipeline
- `alert_adf_failure.json` — ARM template ready to deploy

**Note:** Fact_SIP and Fact_Returns are NOT in the ForEach (they require Python computation, not direct Blob→SQL copy). These are handled by Azure Function `fn_compute_daily_metrics` on Day 11.

**Applications submitted:** 0/10 — pending

**Blockers:** None

**Tomorrow (Day 11):**
- Build Python Azure Function `fn_compute_daily_metrics`
- Trigger: HTTP + scheduled (daily 7 AM IST)
- Computes Fact_SIP aggregation + Fact_Returns metrics (Sharpe, Alpha, Beta)
- Deploy to Azure Function App
- Commit: `feat: Azure Function for daily metrics`

---

## Portfolio update — 2026-11-04

**Completed:**
- Numbers of record: `scripts/analytics/build_metrics_manifest.py` writes `docs/metrics.json` and the README table; a test blocks drift.
- Forecasting reframed as trend exploration after a walk-forward backtest showed Prophet loses to a no-change baseline.
- Added the moderate-risk advisor shortlist with walk-forward, random-basket and sensitivity tests.
- App now falls back to a repo snapshot in `data/app/`, because the Supabase project is unreachable.
- Removed a two-day MON100.NS bad tick from the app's NAV series.

**Blockers:** Supabase project returns "tenant/user not found". Power BI still shows 4,961 funds and needs a refresh in Desktop to change.

