# New Power BI report: setup (task 3.1)

This is the first step of the Phase 3 rebuild. The new report reads the 13 files in `data/marts/`.
Ignore `dashboard_build_guide.md` here: it describes the old report.

**The project already exists:** open `powerbi/report/mf_analytics.pbip`, set `DataFolder` to your own
`data/marts` folder if it differs, and click **Refresh**. Then check the row counts in section 4.
Sections 1 to 3 show how to build the same thing by hand.

The queries were run in Power BI Desktop 2.153 on 2026-12-23. The row counts matched the files.

## 1. Create the project

1. Close the old dashboard. Open Power BI Desktop and choose **Blank report**.
2. Go to **File > Options and settings > Options > Current file > Data load**. Untick these three:
   - **Auto date/time**
   - **Import relationships from data sources on first load**
   - **Autodetect new relationships after data is loaded**
3. Go to **File > Save as**. Choose the type **Power BI project files (*.pbip)** and save it as
   `mf_analytics` in `powerbi/report/`. If the type is missing, turn on the Power BI Project option under
   **Options > Preview features** and restart.

## 2. Create the folder parameter

1. Click **Home > Transform data**.
2. Click **Manage parameters > New parameter**.
3. Set the name to `DataFolder`, the type to **Text**, and the current value to your `data/marts` folder.
   It must end with a backslash:

```text
C:\portfolioprojects\MutualFund\data\marts\
```

The path is saved in the project, so it will be visible in the public repo.

## 3. Add the 13 queries

For each query below:

1. Click **New source > Blank query**, then **Advanced editor**.
2. Replace everything with the query, and click **Done**.
3. Rename the query to the heading above it, exactly as written.

### dim_date

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "dim_date.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"date_key", Int64.Type},
        {"full_date", type date},
        {"month_start", type date},
        {"month_label", type text},
        {"year", Int64.Type},
        {"financial_year", type text},
        {"financial_quarter", type text}
    })
in
    Typed
```

### dim_fund

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "dim_fund.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"fund_key", Int64.Type},
        {"scheme_code", type text},
        {"fund_name", type text},
        {"base_fund_name", type text},
        {"fund_label", type text},
        {"amc_name", type text},
        {"amc_short_name", type text},
        {"asset_group", type text},
        {"asset_class", type text},
        {"sub_category", type text},
        {"sector", type text},
        {"plan_type", type text},
        {"plan_group", type text},
        {"option_type", type text},
        {"source", type text},
        {"is_benchmark", type logical},
        {"is_live", type logical}
    })
in
    Typed
```

### dim_investor_demo

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "dim_investor_demo.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"investor_key", Int64.Type},
        {"investor_id", type text},
        {"segment", type text},
        {"age_group", type text},
        {"state", type text},
        {"risk_profile", type text},
        {"is_synthetic", type logical}
    })
in
    Typed
```

### fct_fund_metrics

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_fund_metrics.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"fund_key", Int64.Type},
        {"as_of_date_key", Int64.Type},
        {"return_1y", type number},
        {"cagr_1y", type number},
        {"return_3y", type number},
        {"cagr_3y", type number},
        {"return_5y", type number},
        {"cagr_5y", type number},
        {"volatility_1y", type number},
        {"sharpe", type number},
        {"sortino", type number},
        {"beta", type number},
        {"alpha", type number},
        {"max_drawdown_1y", type number},
        {"max_drawdown_3y", type number},
        {"ineligible_reason", type text},
        {"is_metric_eligible", type logical},
        {"treynor", type number},
        {"risk_tier", type text},
        {"latest_nav", type number},
        {"latest_nav_date", type date}
    })
in
    Typed
```

### fct_fund_year

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_fund_year.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"fund_key", Int64.Type},
        {"year", Int64.Type},
        {"year_label", type text},
        {"year_return", type number}
    })
in
    Typed
```

### fct_market_months

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_market_months.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"fund_key", Int64.Type},
        {"months_rising", Int64.Type},
        {"months_falling", Int64.Type},
        {"return_rising", type number},
        {"return_falling", type number}
    })
in
    Typed
```

### fct_plan_gap

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_plan_gap.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"fund_key", Int64.Type},
        {"regular_fund_key", Int64.Type},
        {"gap_1y", type number},
        {"gap_3y", type number},
        {"gap_5y", type number}
    })
in
    Typed
```

### fct_nav_monthly

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_nav_monthly.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"fund_key", Int64.Type},
        {"date_key", Int64.Type},
        {"month_end_date", type date},
        {"nav_date", type date},
        {"nav_adj", type number}
    })
in
    Typed
```

### fct_shortlist

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_shortlist.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"fund_key", Int64.Type},
        {"as_of_date_key", Int64.Type},
        {"rank", Int64.Type},
        {"fund_label", type text},
        {"category", type text},
        {"role", type text},
        {"score", type number},
        {"cagr_756d", type number},
        {"volatility_756d", type number},
        {"max_drawdown_756d", type number},
        {"beta_756d", type number},
        {"sortino_756d", type number},
        {"downside_capture", type number},
        {"consistency", type number},
        {"weight_test_rate", type number}
    })
in
    Typed
```

### fct_shortlist_steps

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_shortlist_steps.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"step_order", Int64.Type},
        {"step", type text},
        {"funds_left", Int64.Type}
    })
in
    Typed
```

### fct_walk_forward

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_walk_forward.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"window_start", type date},
        {"date_key", Int64.Type},
        {"approach", type text},
        {"approach_order", Int64.Type},
        {"return_1y", type number},
        {"max_drawdown", type number}
    })
in
    Typed
```

### fct_transactions_demo

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_transactions_demo.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"transaction_key", Int64.Type},
        {"investor_key", Int64.Type},
        {"fund_key", Int64.Type},
        {"date_key", Int64.Type},
        {"type", type text},
        {"amount", type number},
        {"units", type number},
        {"is_synthetic", type logical}
    })
in
    Typed
```

### fct_holdings_demo

```m
let
    Source = Parquet.Document(File.Contents(DataFolder & "fct_holdings_demo.parquet")),
    Typed = Table.TransformColumnTypes(Source, {
        {"investor_key", Int64.Type},
        {"fund_key", Int64.Type},
        {"units_held", type number},
        {"aum_inr", type number},
        {"is_synthetic", type logical}
    })
in
    Typed
```

## 4. Load and check

Click **Close & Apply**, then open the **Table view**. Select each table and compare the row count at the
bottom of the window.

| Table | Rows | Columns |
|---|---:|---:|
| `dim_date` | 5,844 | 7 |
| `dim_fund` | 14,384 | 17 |
| `dim_investor_demo` | 500 | 7 |
| `fct_fund_metrics` | 14,384 | 21 |
| `fct_fund_year` | 13,279 | 4 |
| `fct_market_months` | 2,478 | 5 |
| `fct_plan_gap` | 1,332 | 5 |
| `fct_nav_monthly` | 430,418 | 5 |
| `fct_shortlist` | 5 | 15 |
| `fct_shortlist_steps` | 4 | 3 |
| `fct_walk_forward` | 44 | 6 |
| `fct_transactions_demo` | 35,280 | 8 |
| `fct_holdings_demo` | 980 | 5 |

Then save, close Power BI Desktop, and check `git status`. No `cache.abf` or `localSettings.json` file
should be listed.

## If something goes wrong

| Message | Fix |
|---|---|
| Could not find file | Check that `DataFolder` ends with a backslash |
| The name 'DataFolder' wasn't recognized | The parameter name must match exactly, including capitals |
| An error about Parquet or compression | Update Power BI Desktop. If it stays, note the exact message. The files use ZSTD, and can be rebuilt with Snappy |
