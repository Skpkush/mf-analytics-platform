# Power BI measures (new report)

These are the measures in `powerbi/report/`, in the `_Measures` table. `dax_measures.md` describes the old
dashboard, which stays in the README until the new report replaces it.

**Good to know**

- **Medians, not averages.** A few extreme funds would pull an average up or down.
- **One fund selected:** the median is that fund's own value, so the same measures work on the detail page.
- **Which funds count:** only rows with `is_metric_eligible`, and never the five indices.
- **Direct and Regular plans** are separate rows. Filter `plan_type` to Direct to see each fund once.
- **Nifty 50 leaves out dividends,** so the comparison slightly flatters the funds.
- **Demo measures use made-up investors.** Keep "(Demo)" in every title.

**The one to be able to explain: `[Nifty 50 CAGR 1Y]`**

If a reader picks "Debt" in a slicer, every measure sees only debt funds, and Nifty 50 isn't one. So the
measure first clears the filters with `REMOVEFILTERS ( fct_fund_metrics )`. That also clears filters on
`dim_fund`, because each metrics row belongs to one fund row. Then it asks for `^NSEI` only. The answer
is the same whatever is selected.

## Returns

### Fund Count

Funds with usable metrics: live growth plans and AMFI ETFs with enough NAVs. Direct and Regular plans count separately.

```dax
Fund Count =
CALCULATE (
    DISTINCTCOUNT ( fct_fund_metrics[fund_key] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Median CAGR 1Y

Middle fund's 1-year return per year. For one fund, it is that fund's return.

```dax
Median CAGR 1Y =
CALCULATE (
    MEDIAN ( fct_fund_metrics[cagr_1y] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Median CAGR 3Y

Middle fund's 3-year return per year. For one fund, it is that fund's return.

```dax
Median CAGR 3Y =
CALCULATE (
    MEDIAN ( fct_fund_metrics[cagr_3y] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Median CAGR 5Y

Middle fund's 5-year return per year. For one fund, it is that fund's return.

```dax
Median CAGR 5Y =
CALCULATE (
    MEDIAN ( fct_fund_metrics[cagr_5y] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Nifty 50 CAGR 1Y

Nifty 50 1-year return per year, whatever is selected. It is the price index, so it leaves out dividends.

```dax
Nifty 50 CAGR 1Y =
CALCULATE (
    MAX ( fct_fund_metrics[cagr_1y] ),
    REMOVEFILTERS ( fct_fund_metrics ),
    dim_fund[scheme_code] = "^NSEI"
)
```

### Nifty 50 CAGR 3Y

Nifty 50 3-year return per year, whatever is selected. It is the price index, so it leaves out dividends.

```dax
Nifty 50 CAGR 3Y =
CALCULATE (
    MAX ( fct_fund_metrics[cagr_3y] ),
    REMOVEFILTERS ( fct_fund_metrics ),
    dim_fund[scheme_code] = "^NSEI"
)
```

### Nifty 50 CAGR 5Y

Nifty 50 5-year return per year, whatever is selected. It is the price index, so it leaves out dividends.

```dax
Nifty 50 CAGR 5Y =
CALCULATE (
    MAX ( fct_fund_metrics[cagr_5y] ),
    REMOVEFILTERS ( fct_fund_metrics ),
    dim_fund[scheme_code] = "^NSEI"
)
```

### Excess vs Nifty 1Y

Median 1-year return minus Nifty 50, in percentage points. Slightly flatters funds, because the index leaves out dividends.

```dax
Excess vs Nifty 1Y =
VAR FundReturn = [Median CAGR 1Y]
VAR Benchmark = [Nifty 50 CAGR 1Y]
RETURN
    IF ( NOT ISBLANK ( FundReturn ) && NOT ISBLANK ( Benchmark ), FundReturn - Benchmark )
```

### Excess vs Nifty 3Y

Median 3-year return minus Nifty 50, in percentage points. Slightly flatters funds, because the index leaves out dividends.

```dax
Excess vs Nifty 3Y =
VAR FundReturn = [Median CAGR 3Y]
VAR Benchmark = [Nifty 50 CAGR 3Y]
RETURN
    IF ( NOT ISBLANK ( FundReturn ) && NOT ISBLANK ( Benchmark ), FundReturn - Benchmark )
```

### Excess vs Nifty 5Y

Median 5-year return minus Nifty 50, in percentage points. Slightly flatters funds, because the index leaves out dividends.

```dax
Excess vs Nifty 5Y =
VAR FundReturn = [Median CAGR 5Y]
VAR Benchmark = [Nifty 50 CAGR 5Y]
RETURN
    IF ( NOT ISBLANK ( FundReturn ) && NOT ISBLANK ( Benchmark ), FundReturn - Benchmark )
```

### Funds Beating Nifty 1Y %

Share of funds with a 1-year return above the Nifty 50, among funds that have one. Slightly flatters funds, because the index leaves out dividends.

```dax
Funds Beating Nifty 1Y % =
VAR Benchmark = [Nifty 50 CAGR 1Y]
VAR WithReturn =
    CALCULATE ( [Fund Count], KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[cagr_1y] ) ) )
VAR Beat =
    CALCULATE ( [Fund Count], KEEPFILTERS ( fct_fund_metrics[cagr_1y] > Benchmark ) )
RETURN
    IF ( NOT ISBLANK ( Benchmark ) && WithReturn > 0, DIVIDE ( Beat + 0, WithReturn ) )
```

### Funds Beating Nifty 3Y %

Share of funds with a 3-year return above the Nifty 50, among funds that have one. Slightly flatters funds, because the index leaves out dividends.

```dax
Funds Beating Nifty 3Y % =
VAR Benchmark = [Nifty 50 CAGR 3Y]
VAR WithReturn =
    CALCULATE ( [Fund Count], KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[cagr_3y] ) ) )
VAR Beat =
    CALCULATE ( [Fund Count], KEEPFILTERS ( fct_fund_metrics[cagr_3y] > Benchmark ) )
RETURN
    IF ( NOT ISBLANK ( Benchmark ) && WithReturn > 0, DIVIDE ( Beat + 0, WithReturn ) )
```

### Funds Beating Nifty 5Y %

Share of funds with a 5-year return above the Nifty 50, among funds that have one. Slightly flatters funds, because the index leaves out dividends.

```dax
Funds Beating Nifty 5Y % =
VAR Benchmark = [Nifty 50 CAGR 5Y]
VAR WithReturn =
    CALCULATE ( [Fund Count], KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[cagr_5y] ) ) )
VAR Beat =
    CALCULATE ( [Fund Count], KEEPFILTERS ( fct_fund_metrics[cagr_5y] > Benchmark ) )
RETURN
    IF ( NOT ISBLANK ( Benchmark ) && WithReturn > 0, DIVIDE ( Beat + 0, WithReturn ) )
```

### Funds Beating Nifty 500 5Y %

Share of funds with a 5-year return above the wider Nifty 500, among funds that have one. The index leaves out dividends.

```dax
Funds Beating Nifty 500 5Y % =
VAR Benchmark =
    CALCULATE (
        MAX ( fct_fund_metrics[cagr_5y] ),
        REMOVEFILTERS ( fct_fund_metrics ),
        dim_fund[scheme_code] = "^CRSLDX"
    )
VAR WithReturn =
    CALCULATE ( [Fund Count], KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[cagr_5y] ) ) )
VAR Beat =
    CALCULATE ( [Fund Count], KEEPFILTERS ( fct_fund_metrics[cagr_5y] > Benchmark ) )
RETURN
    IF ( NOT ISBLANK ( Benchmark ) && WithReturn > 0, DIVIDE ( Beat + 0, WithReturn ) )
```

### Funds With 5Y History

Funds old enough to have a 5-year return.

```dax
Funds With 5Y History =
CALCULATE (
    [Fund Count],
    KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[cagr_5y] ) )
)
```

### Funds With 3Y History

Funds old enough to have a 3-year return.

```dax
Funds With 3Y History =
CALCULATE (
    [Fund Count],
    KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[cagr_3y] ) )
)
```

### Chosen Metric

The metric picked in the Metric list, or the 3-year return when nothing is picked. Sharpe and Sortino show as numbers, the rest as percentages.

```dax
Chosen Metric =
SWITCH (
    SELECTEDVALUE ( 'Metric'[Metric Order], 1 ),
    0, [Median CAGR 1Y],
    1, [Median CAGR 3Y],
    2, [Median CAGR 5Y],
    3, [Median Sharpe],
    4, [Median Sortino],
    5, [Median Alpha]
)
```

## Risk

### Median Volatility

Middle fund's volatility over the last year.

```dax
Median Volatility =
CALCULATE (
    MEDIAN ( fct_fund_metrics[volatility_1y] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Nifty 50 Volatility

Nifty 50 volatility over the last year, whatever is selected.

```dax
Nifty 50 Volatility =
CALCULATE (
    MAX ( fct_fund_metrics[volatility_1y] ),
    REMOVEFILTERS ( fct_fund_metrics ),
    dim_fund[scheme_code] = "^NSEI"
)
```

### Median Beta

Middle fund's beta against Nifty 50. Below 1 means it moved less than the index.

```dax
Median Beta =
CALCULATE (
    MEDIAN ( fct_fund_metrics[beta] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Median Worst Fall 1Y

Middle fund's largest fall from a peak in the last year.

```dax
Median Worst Fall 1Y =
CALCULATE (
    MEDIAN ( fct_fund_metrics[max_drawdown_1y] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Median Worst Fall 3Y

Middle fund's largest fall from a peak over 3 years.

```dax
Median Worst Fall 3Y =
CALCULATE (
    MEDIAN ( fct_fund_metrics[max_drawdown_3y] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Nifty 50 Worst Fall 3Y

Nifty 50 largest fall from a peak over 3 years.

```dax
Nifty 50 Worst Fall 3Y =
CALCULATE (
    MAX ( fct_fund_metrics[max_drawdown_3y] ),
    REMOVEFILTERS ( fct_fund_metrics ),
    dim_fund[scheme_code] = "^NSEI"
)
```

### Funds Falling More Than Nifty 3Y %

Share of funds whose worst fall in 3 years was deeper than the Nifty 50's, among funds that have one.

```dax
Funds Falling More Than Nifty 3Y % =
VAR Benchmark = [Nifty 50 Worst Fall 3Y]
VAR WithFall =
    CALCULATE (
        [Fund Count],
        KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[max_drawdown_3y] ) )
    )
VAR FellMore =
    CALCULATE (
        [Fund Count],
        KEEPFILTERS (
            NOT ISBLANK ( fct_fund_metrics[max_drawdown_3y] )
                && fct_fund_metrics[max_drawdown_3y] < Benchmark
        )
    )
RETURN
    IF ( WithFall > 0, DIVIDE ( FellMore + 0, WithFall ) )
```

## Ratios

### Median Sharpe

Middle fund's return above the RBI repo rate for each unit of risk, over the last year.

```dax
Median Sharpe =
CALCULATE (
    MEDIAN ( fct_fund_metrics[sharpe] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Median Sortino

Like Sharpe, but counts only downside moves as risk.

```dax
Median Sortino =
CALCULATE (
    MEDIAN ( fct_fund_metrics[sortino] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Median Alpha

Middle fund's return beyond what its beta explains.

```dax
Median Alpha =
CALCULATE (
    MEDIAN ( fct_fund_metrics[alpha] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
    KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
)
```

### Funds With Positive Alpha %

Share of funds with an alpha above zero, among funds that have one.

```dax
Funds With Positive Alpha % =
VAR WithAlpha =
    CALCULATE ( [Fund Count], KEEPFILTERS ( NOT ISBLANK ( fct_fund_metrics[alpha] ) ) )
VAR Positive =
    CALCULATE ( [Fund Count], KEEPFILTERS ( fct_fund_metrics[alpha] > 0 ) )
RETURN
    DIVIDE ( Positive, WithAlpha )
```

### Sharpe Rank

Rank by Sharpe among the funds left by the slicers. 1 is best.

```dax
Sharpe Rank =
IF (
    [Fund Count] = 1 && NOT ISBLANK ( [Median Sharpe] ),
    VAR ThisFund = [Median Sharpe]
    VAR Rivals =
        CALCULATETABLE (
            SELECTCOLUMNS ( fct_fund_metrics, "@Sharpe", fct_fund_metrics[sharpe] ),
            ALLSELECTED ( dim_fund ),
            KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
            KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
        )
    RETURN
        COUNTROWS ( FILTER ( Rivals, NOT ISBLANK ( [@Sharpe] ) && [@Sharpe] > ThisFund ) ) + 1
)
```

### Sharpe Rank in Category

Rank by Sharpe among funds with the same asset group, sub-category and plan type, ignoring slicers. 1 is best. Blank for older funds that have no sub-category.

```dax
Sharpe Rank in Category =
IF (
    [Fund Count] = 1
        && [Fund Houses Visible] > 1
        && NOT ISBLANK ( SELECTEDVALUE ( dim_fund[sub_category] ) )
        && NOT ISBLANK ( [Median Sharpe] ),
    VAR ThisFund = [Median Sharpe]
    VAR Rivals =
        CALCULATETABLE (
            SELECTCOLUMNS ( fct_fund_metrics, "@Sharpe", fct_fund_metrics[sharpe] ),
            REMOVEFILTERS ( dim_fund ),
            VALUES ( dim_fund[asset_group] ),
            VALUES ( dim_fund[sub_category] ),
            VALUES ( dim_fund[plan_type] ),
            KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
            KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
        )
    RETURN
        COUNTROWS ( FILTER ( Rivals, NOT ISBLANK ( [@Sharpe] ) && [@Sharpe] > ThisFund ) ) + 1
)
```

## Growth

### Growth of 100

What 100 invested in the first month shown is worth now. Needs one fund per line. A newer fund starts at 100 later.

```dax
Growth of 100 =
VAR StartDate =
    CALCULATE ( MIN ( fct_nav_monthly[month_end_date] ), ALLSELECTED ( dim_date ) )
VAR EndDate = MAX ( fct_nav_monthly[month_end_date] )
VAR StartNav =
    CALCULATE (
        MAX ( fct_nav_monthly[nav_adj] ),
        REMOVEFILTERS ( dim_date ),
        fct_nav_monthly[month_end_date] = StartDate
    )
VAR EndNav =
    CALCULATE (
        MAX ( fct_nav_monthly[nav_adj] ),
        REMOVEFILTERS ( dim_date ),
        fct_nav_monthly[month_end_date] = EndDate
    )
RETURN
    IF ( HASONEVALUE ( dim_fund[scheme_code] ), 100 * DIVIDE ( EndNav, StartNav ) )
```

### Growth of 100 (Nifty 50)

What 100 in Nifty 50 is worth, started in the same month as the selected fund.

```dax
Growth of 100 (Nifty 50) =
VAR StartDate =
    CALCULATE ( MIN ( fct_nav_monthly[month_end_date] ), ALLSELECTED ( dim_date ) )
VAR EndDate = MAX ( fct_nav_monthly[month_end_date] )
VAR StartNav =
    CALCULATE (
        MAX ( fct_nav_monthly[nav_adj] ),
        REMOVEFILTERS ( fct_nav_monthly ),
        dim_fund[scheme_code] = "^NSEI",
        fct_nav_monthly[month_end_date] = StartDate
    )
VAR EndNav =
    CALCULATE (
        MAX ( fct_nav_monthly[nav_adj] ),
        REMOVEFILTERS ( fct_nav_monthly ),
        dim_fund[scheme_code] = "^NSEI",
        fct_nav_monthly[month_end_date] = EndDate
    )
RETURN
    IF ( HASONEVALUE ( dim_fund[scheme_code] ), 100 * DIVIDE ( EndNav, StartNav ) )
```

## Years and market phases

### Median Year Return

Middle fund's return in the chosen calendar year. Blank when several years are chosen, and the last year is only part of a year.

```dax
Median Year Return =
IF (
    HASONEVALUE ( fct_fund_year[year_label] ),
    CALCULATE (
        MEDIAN ( fct_fund_year[year_return] ),
        KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () )
    )
)
```

### Nifty 50 Year Return

Nifty 50 return in the chosen calendar year. It leaves out dividends.

```dax
Nifty 50 Year Return =
IF (
    HASONEVALUE ( fct_fund_year[year_label] ),
    CALCULATE (
        MAX ( fct_fund_year[year_return] ),
        REMOVEFILTERS ( dim_fund ),
        dim_fund[scheme_code] = "^NSEI"
    )
)
```

### Best Year Return

Middle fund's return in its best calendar year.

```dax
Best Year Return =
MAXX ( VALUES ( fct_fund_year[year_label] ), [Median Year Return] )
```

### Worst Year Return

Middle fund's return in its worst calendar year.

```dax
Worst Year Return =
MINX ( VALUES ( fct_fund_year[year_label] ), [Median Year Return] )
```

### Return in Rising Months

Middle fund's average monthly return in months when the Nifty 50 rose. Needs 36 months of history.

```dax
Return in Rising Months =
CALCULATE (
    MEDIAN ( fct_market_months[return_rising] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () )
)
```

### Return in Falling Months

Middle fund's average monthly return in months when the Nifty 50 fell. Needs 36 months of history.

```dax
Return in Falling Months =
CALCULATE (
    MEDIAN ( fct_market_months[return_falling] ),
    KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () )
)
```

### Nifty 50 Return in Rising Months

Nifty 50 average monthly return in months when it rose.

```dax
Nifty 50 Return in Rising Months =
CALCULATE (
    MAX ( fct_market_months[return_rising] ),
    REMOVEFILTERS ( dim_fund ),
    dim_fund[scheme_code] = "^NSEI"
)
```

### Nifty 50 Return in Falling Months

Nifty 50 average monthly return in months when it fell.

```dax
Nifty 50 Return in Falling Months =
CALCULATE (
    MAX ( fct_market_months[return_falling] ),
    REMOVEFILTERS ( dim_fund ),
    dim_fund[scheme_code] = "^NSEI"
)
```

## Cost

### Plan Pairs

Funds with both a Direct and a Regular plan that could be matched by name.

```dax
Plan Pairs =
COUNTROWS ( fct_plan_gap )
```

### Median Plan Gap 1Y

How much more a year the middle Direct plan earned than its Regular plan over 1 year. The gap is mostly commission.

```dax
Median Plan Gap 1Y =
MEDIAN ( fct_plan_gap[gap_1y] )
```

### Median Plan Gap 3Y

How much more a year the middle Direct plan earned than its Regular plan over 3 years. The gap is mostly commission.

```dax
Median Plan Gap 3Y =
MEDIAN ( fct_plan_gap[gap_3y] )
```

### Median Plan Gap 5Y

How much more a year the middle Direct plan earned than its Regular plan over 5 years. The gap is mostly commission.

```dax
Median Plan Gap 5Y =
MEDIAN ( fct_plan_gap[gap_5y] )
```

### Extra on 1 Lakh After 5Y

How many more rupees 1 lakh became after 5 years in the middle Direct plan than in its Regular plan.

```dax
Extra on 1 Lakh After 5Y =
MEDIANX (
    FILTER ( fct_plan_gap, NOT ISBLANK ( fct_plan_gap[gap_5y] ) ),
    VAR DirectReturn =
        LOOKUPVALUE (
            fct_fund_metrics[cagr_5y],
            fct_fund_metrics[fund_key], fct_plan_gap[fund_key]
        )
    VAR RegularReturn = DirectReturn - fct_plan_gap[gap_5y]
    RETURN
        100000 * ( ( 1 + DirectReturn ) ^ 5 - ( 1 + RegularReturn ) ^ 5 )
)
```

### Plan Pairs With 3Y

Direct and Regular pairs of the same fund that both have a 3-year return.

```dax
Plan Pairs With 3Y =
COUNT ( fct_plan_gap[gap_3y] )
```

### Middle Fund Growth of 100

What 100 became in the chosen fund. When several funds are chosen, it is the middle fund among those with prices for the full 5 years.

```dax
Middle Fund Growth of 100 =
VAR FirstMonth =
    EOMONTH ( CALCULATE ( MAX ( fct_nav_monthly[month_end_date] ), REMOVEFILTERS () ), -59 )
VAR Eligible =
    CALCULATETABLE (
        VALUES ( fct_fund_metrics[fund_key] ),
        KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () ),
        KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () )
    )
VAR OneFund = COUNTROWS ( Eligible ) = 1
VAR OwnStart =
    CALCULATE (
        MIN ( fct_nav_monthly[month_end_date] ),
        REMOVEFILTERS ( dim_date ),
        TREATAS ( Eligible, dim_fund[fund_key] )
    )
VAR StartDate = IF ( OneFund, MAX ( OwnStart, FirstMonth ), FirstMonth )
VAR EndDate = MAX ( fct_nav_monthly[month_end_date] )
VAR Prices =
    ADDCOLUMNS (
        Eligible,
        "@Start",
            VAR ThisFund = fct_fund_metrics[fund_key]
            RETURN
                CALCULATE (
                    MAX ( fct_nav_monthly[nav_adj] ),
                    REMOVEFILTERS ( dim_date ),
                    dim_fund[fund_key] = ThisFund,
                    fct_nav_monthly[month_end_date] = StartDate
                ),
        "@End",
            VAR ThisFund = fct_fund_metrics[fund_key]
            RETURN
                CALCULATE (
                    MAX ( fct_nav_monthly[nav_adj] ),
                    REMOVEFILTERS ( dim_date ),
                    dim_fund[fund_key] = ThisFund,
                    fct_nav_monthly[month_end_date] = EndDate
                )
    )
RETURN
    IF (
        EndDate >= StartDate,
        MEDIANX (
            FILTER ( Prices, [@Start] > 0 && [@End] > 0 ),
            100 * DIVIDE ( [@End], [@Start] )
        )
    )
```

### Nifty 50 Growth of 100 (Same Start)

What 100 in the Nifty 50 became, started in the same month as Middle Fund Growth of 100.

```dax
Nifty 50 Growth of 100 (Same Start) =
VAR FirstMonth =
    EOMONTH ( CALCULATE ( MAX ( fct_nav_monthly[month_end_date] ), REMOVEFILTERS () ), -59 )
VAR Eligible =
    CALCULATETABLE (
        VALUES ( fct_fund_metrics[fund_key] ),
        KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () ),
        KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () )
    )
VAR OneFund = COUNTROWS ( Eligible ) = 1
VAR OwnStart =
    CALCULATE (
        MIN ( fct_nav_monthly[month_end_date] ),
        REMOVEFILTERS ( dim_date ),
        TREATAS ( Eligible, dim_fund[fund_key] )
    )
VAR StartDate =
    IF ( OneFund, MAX ( OwnStart, FirstMonth ), FirstMonth )
VAR EndDate = MAX ( fct_nav_monthly[month_end_date] )
VAR StartNav =
    CALCULATE (
        MAX ( fct_nav_monthly[nav_adj] ),
        REMOVEFILTERS ( fct_nav_monthly ),
        dim_fund[scheme_code] = "^NSEI",
        fct_nav_monthly[month_end_date] = StartDate
    )
VAR EndNav =
    CALCULATE (
        MAX ( fct_nav_monthly[nav_adj] ),
        REMOVEFILTERS ( fct_nav_monthly ),
        dim_fund[scheme_code] = "^NSEI",
        fct_nav_monthly[month_end_date] = EndDate
    )
RETURN
    IF ( EndDate >= StartDate, 100 * DIVIDE ( EndNav, StartNav ) )
```

### Plan Gap 3Y (5+ Pairs)

Median Plan Gap 3Y, shown only for fund houses with at least 5 pairs in the asset group, so one fund cannot stand for a whole house.

```dax
Plan Gap 3Y (5+ Pairs) =
VAR HousePairs =
    CALCULATE (
        [Plan Pairs With 3Y],
        ALLEXCEPT ( dim_fund, dim_fund[amc_short_name], dim_fund[asset_group] )
    )
RETURN
    IF ( HousePairs >= 5, [Median Plan Gap 3Y] )
```

## Fund detail

### Fund Houses Visible

Number of fund houses the reader is allowed to see, ignoring slicers. With one house, category comparisons are left blank.

```dax
Fund Houses Visible =
CALCULATE (
    DISTINCTCOUNT ( dim_fund[amc_short_name] ),
    REMOVEFILTERS ( dim_fund ),
    dim_fund[is_benchmark] = FALSE ()
)
```

### Category Median Year Return

Middle fund's return in the chosen year among funds of the same asset group, category and plan type.

```dax
Category Median Year Return =
IF (
    [Fund Houses Visible] > 1,
    CALCULATE (
        [Median Year Return],
        REMOVEFILTERS ( dim_fund ),
        VALUES ( dim_fund[asset_group] ),
        VALUES ( dim_fund[sub_category] ),
        VALUES ( dim_fund[plan_type] )
    )
)
```

### Fund Headline

One sentence on how the chosen fund did against the Nifty 50.

```dax
Fund Headline =
VAR FundName = SELECTEDVALUE ( dim_fund[fund_label] )
VAR Gap = [Median CAGR 3Y] - [Nifty 50 CAGR 3Y]
RETURN
    SWITCH (
        TRUE (),
        [Fund Count] <> 1, "Choose one fund to see its full story",
        ISBLANK ( [Median CAGR 3Y] ), FundName & " has no 3-year return yet",
        FundName
            & IF ( Gap >= 0, " beat", " trailed" )
            & " the Nifty 50 by "
            & FORMAT ( ABS ( Gap ) * 100, "0.0" )
            & " points a year over 3 years"
    )
```

### Fund Subtitle

Fund house, category and plan of the chosen fund, with the date of its last price.

```dax
Fund Subtitle =
IF (
    [Fund Count] = 1,
    SELECTEDVALUE ( dim_fund[amc_short_name] )
        & " | "
        & COALESCE ( SELECTEDVALUE ( dim_fund[sub_category] ), "Older scheme" )
        & " | "
        & SELECTEDVALUE ( dim_fund[plan_group] )
        & " | Prices to "
        & FORMAT ( MAX ( fct_fund_metrics[latest_nav_date] ), "d mmm yyyy" )
)
```

### Category Text 3Y Return

The category's middle 3-year return, as text for a card.

```dax
Category Text 3Y Return =
VAR Middle =
    CALCULATE (
        [Median CAGR 3Y],
        REMOVEFILTERS ( dim_fund ),
        VALUES ( dim_fund[asset_group] ),
        VALUES ( dim_fund[sub_category] ),
        VALUES ( dim_fund[plan_type] )
    )
RETURN
    IF (
        [Fund Count] = 1 && [Fund Houses Visible] > 1 && NOT ISBLANK ( Middle ),
        "Middle of its category: " & FORMAT ( Middle, "0.0%" )
    )
```

### Category Text Worst Fall

The category's middle worst fall over 3 years, as text for a card.

```dax
Category Text Worst Fall =
VAR Middle =
    CALCULATE (
        [Median Worst Fall 3Y],
        REMOVEFILTERS ( dim_fund ),
        VALUES ( dim_fund[asset_group] ),
        VALUES ( dim_fund[sub_category] ),
        VALUES ( dim_fund[plan_type] )
    )
RETURN
    IF (
        [Fund Count] = 1 && [Fund Houses Visible] > 1 && NOT ISBLANK ( Middle ),
        "Middle of its category: " & FORMAT ( Middle, "0.0%" )
    )
```

### Category Text Volatility

The category's middle volatility, as text for a card.

```dax
Category Text Volatility =
VAR Middle =
    CALCULATE (
        [Median Volatility],
        REMOVEFILTERS ( dim_fund ),
        VALUES ( dim_fund[asset_group] ),
        VALUES ( dim_fund[sub_category] ),
        VALUES ( dim_fund[plan_type] )
    )
RETURN
    IF (
        [Fund Count] = 1 && [Fund Houses Visible] > 1 && NOT ISBLANK ( Middle ),
        "Middle of its category: " & FORMAT ( Middle, "0.0%" )
    )
```

### Category Rank Text

The fund's Sharpe rank in its category, written as 3 of 20.

```dax
Category Rank Text =
VAR Rivals =
    CALCULATE (
        COUNT ( fct_fund_metrics[sharpe] ),
        REMOVEFILTERS ( dim_fund ),
        VALUES ( dim_fund[asset_group] ),
        VALUES ( dim_fund[sub_category] ),
        VALUES ( dim_fund[plan_type] ),
        KEEPFILTERS ( dim_fund[is_benchmark] = FALSE () ),
        KEEPFILTERS ( fct_fund_metrics[is_metric_eligible] = TRUE () )
    )
RETURN
    IF (
        NOT ISBLANK ( [Sharpe Rank in Category] ),
        [Sharpe Rank in Category] & " of " & Rivals
    )
```

### Hover Title

Name of the fund, category, sector or asset group under the pointer.

```dax
Hover Title =
SWITCH (
    TRUE (),
    ISFILTERED ( dim_fund[fund_label] ) && HASONEVALUE ( dim_fund[fund_label] ), SELECTEDVALUE ( dim_fund[fund_label] ),
    ISFILTERED ( dim_fund[sector] ) && HASONEVALUE ( dim_fund[sector] ), SELECTEDVALUE ( dim_fund[sector] ),
    ISFILTERED ( dim_fund[sub_category] ) && HASONEVALUE ( dim_fund[sub_category] ), SELECTEDVALUE ( dim_fund[sub_category] ),
    ISFILTERED ( dim_fund[asset_group] ) && HASONEVALUE ( dim_fund[asset_group] ), SELECTEDVALUE ( dim_fund[asset_group] ),
    "All funds shown"
)
```

## Shortlist test

### Average 1Y Return (Test)

Average one-year return across the 11 past start dates of the shortlist test.

```dax
Average 1Y Return (Test) =
AVERAGE ( fct_walk_forward[return_1y] )
```

### Average Worst Fall (Test)

Average worst fall across the 11 past start dates of the shortlist test.

```dax
Average Worst Fall (Test) =
AVERAGE ( fct_walk_forward[max_drawdown] )
```

### Funds Left

Funds left after each screening step. Use it with the step column.

```dax
Funds Left =
SUM ( fct_shortlist_steps[funds_left] )
```

### Data As Of

Date of the latest NAV used for the shortlist, as text for subtitles.

```dax
Data As Of =
"Data as of "
    & FORMAT (
        LOOKUPVALUE (
            dim_date[full_date],
            dim_date[date_key], MAX ( fct_shortlist[as_of_date_key] )
        ),
        "d MMM yyyy"
    )
```

## Demo (synthetic)

### SIP Inflow (Demo)

SYNTHETIC. Money invested through SIPs by made-up investors.

```dax
SIP Inflow (Demo) =
CALCULATE (
    SUM ( fct_transactions_demo[amount] ),
    KEEPFILTERS ( fct_transactions_demo[type] = "SIP" )
)
```

### SIP Inflow YoY % (Demo)

SYNTHETIC. SIP inflow against the same days a year earlier. Blank when the earlier period is not fully covered.

```dax
SIP Inflow YoY % (Demo) =
VAR FirstDataDay =
    CALCULATE ( MIN ( fct_transactions_demo[date_key] ), REMOVEFILTERS () )
VAR LastDataDay =
    CALCULATE ( MAX ( fct_transactions_demo[date_key] ), REMOVEFILTERS () )
VAR DaysLastYear =
    CALCULATETABLE (
        SAMEPERIODLASTYEAR ( dim_date[full_date] ),
        KEEPFILTERS ( dim_date[date_key] <= LastDataDay )
    )
VAR PriorStart =
    CALCULATE ( MIN ( dim_date[date_key] ), REMOVEFILTERS ( dim_date ), DaysLastYear )
VAR ThisPeriod = [SIP Inflow (Demo)]
VAR PriorPeriod =
    CALCULATE ( [SIP Inflow (Demo)], REMOVEFILTERS ( dim_date ), DaysLastYear )
RETURN
    IF (
        PriorStart >= FirstDataDay && NOT ISBLANK ( ThisPeriod ),
        DIVIDE ( ThisPeriod - PriorPeriod, PriorPeriod )
    )
```

### AUM (Demo)

SYNTHETIC. Latest value of the made-up investors' holdings.

```dax
AUM (Demo) =
SUM ( fct_holdings_demo[aum_inr] )
```

### Investors (Demo)

SYNTHETIC. Number of made-up investors with a holding.

```dax
Investors (Demo) =
DISTINCTCOUNT ( fct_holdings_demo[investor_key] )
```

### Average Holding (Demo)

SYNTHETIC. Average value held by each made-up investor.

```dax
Average Holding (Demo) =
DIVIDE (
    SUM ( fct_holdings_demo[aum_inr] ),
    DISTINCTCOUNT ( fct_holdings_demo[investor_key] )
)
```
