# Azure trial, 2026 (archived)

These files come from a 15-day Azure free trial that started on 2026-05-30. They are kept as a
record of the work. Nothing here is running, and the current project does not use it.

## What ran and what didn't

| Part | File | Status | Evidence |
|---|---|---|---|
| Star schema in Azure SQL, loaded with Python | `scripts/etl/run_azure_etl.py` | Ran | [Daily log](../../docs/daily_log.md), Day 8 |
| Copy pipeline | `pipelines/pl_raw_to_sql.json` | One manual test run succeeded in 15 seconds | [Screenshot](../../docs/screenshots/Pipeline%20success.png) |
| Daily orchestrator | `pipelines/pl_transform_facts.json` | Designed, not deployed | Daily log, Day 10: "ready to import" |
| Daily trigger | `triggers/tr_daily_6am_ist.json` | Designed, not deployed | Daily log, Day 10 |
| Failure alert | `alerts/alert_adf_failure.json` | Designed, not deployed | Daily log, Day 10: "ready to deploy" |
| Daily metrics function | `functions/fn_compute_daily_metrics/` | Tested locally, not deployed | Daily log, Day 11 |

## Known problem: the orchestrator maps files to the wrong tables

`pl_transform_facts.json` copies cleaned files straight into star schema tables, but the columns
do not match. It could not have loaded the star schema as written.

| Target table | Source file | Problem |
|---|---|---|
| `Dim_Date`, `Dim_AMC`, `Dim_Category`, `Dim_Fund` | `nav_amfi_clean` | One NAV file feeds four different tables. It has columns such as `ticker`, `date` and `amc`, not the columns these tables need |
| `Dim_Investor` | `transactions_clean` | The file has one row per transaction, not one row per investor |
| `Fact_NAV` | `nav_yahoo_clean`, `nav_amfi_clean` | The table needs `fund_key` and `date_key`. The files have `ticker` and `date` |
| `Fact_Transactions` | `transactions_clean` | The table needs `fund_key`, `date_key` and `investor_key`. The file has none of them |

The missing step is a transformation: removing duplicates for the dimensions, and looking up keys
for the facts. The Python loader did this work, which is why the Azure SQL load succeeded
without the orchestrator.

The one successful copy run was a test that sent `nav_amfi_clean` to `Dim_AMC`. It shows that the
connection and copy activity worked. It does not show that the loaded data was correct.

## Why it was retired

- The free trial ended, and the Azure SQL database no longer exists.
- The app does not need a cloud database. It can run from the snapshot in `data/app/`.
- The replacement is a dbt and GitHub Actions pipeline, planned in
  [`docs/UPGRADE_PLAN.md`](../../docs/UPGRADE_PLAN.md), Phase 5.

## The old local test

`functions/fn_compute_daily_metrics/test_local.py` is not part of the default `pytest` run. It
needs `pyodbc` and a local PostgreSQL `mf_analytics` database loaded with data. To run it:

```bash
pip install pyodbc
python archive/azure_trial_2026/functions/fn_compute_daily_metrics/test_local.py
```
