-- The value of every card in the Power BI report, worked out without Power BI.
--
-- Run it with: python scripts/analysis/powerbi_reconciliation.py
-- It reads data/marts/*.parquet and returns one row per card and slicer choice.
--   card  : the card's title, exactly as in the report
--   shown : how the card displays the value (percent0, percent1, percent2, count, rupees, text)
--   value : the number, with returns as decimals. NULL means the card is blank.
--   label : the text, for the one card that shows text
WITH funds AS (
    SELECT
        fund.fund_label,
        fund.asset_group,
        fund.sub_category,
        fund.plan_type,
        fund.plan_group,
        fund.sector,
        metric.cagr_3y,
        metric.cagr_5y,
        metric.volatility_1y,
        metric.max_drawdown_3y,
        metric.sharpe
    FROM 'data/marts/fct_fund_metrics.parquet' AS metric
    INNER JOIN 'data/marts/dim_fund.parquet' AS fund USING (fund_key)
    WHERE metric.is_metric_eligible AND NOT fund.is_benchmark
),

nifty AS (
    SELECT metric.cagr_5y, metric.max_drawdown_3y
    FROM 'data/marts/fct_fund_metrics.parquet' AS metric
    INNER JOIN 'data/marts/dim_fund.parquet' AS fund USING (fund_key)
    WHERE fund.scheme_code = '^NSEI'
),

pairs AS (
    SELECT
        fund.asset_group,
        gap.gap_3y,
        gap.gap_5y,
        100000 * (
            POWER(1 + metric.cagr_5y, 5) - POWER(1 + metric.cagr_5y - gap.gap_5y, 5)
        ) AS extra_on_1_lakh
    FROM 'data/marts/fct_plan_gap.parquet' AS gap
    INNER JOIN 'data/marts/dim_fund.parquet' AS fund USING (fund_key)
    INNER JOIN 'data/marts/fct_fund_metrics.parquet' AS metric USING (fund_key)
),

-- The slicer choices. A fund counts once for every choice that includes its plan.
plan_choices (choice_order, choice, plan_group) AS (
    VALUES
        (1, 'As opened (Direct and ETF)', 'Direct'),
        (1, 'As opened (Direct and ETF)', 'ETF'),
        (2, 'Direct only', 'Direct'),
        (3, 'Regular only', 'Regular'),
        (4, 'All three plans', 'Direct'),
        (4, 'All three plans', 'ETF'),
        (4, 'All three plans', 'Regular')
),

cost_choices (choice_order, choice, asset_group) AS (
    VALUES
        (1, 'As opened (Equity)', 'Equity'),
        (2, 'Debt', 'Debt'),
        (3, 'Hybrid', 'Hybrid'),
        (4, 'All asset groups', NULL)
),

fund_choices (choice_order, choice) AS (
    VALUES
        (1, 'Parag Parikh Conservative Hybrid'),
        (2, 'HDFC Mid Cap'),
        (3, 'Aditya Birla Sun Life BSE Sensex ETF'),
        (4, 'Samco Active Momentum')
),

summary_page AS (
    SELECT
        AVG(CASE WHEN f.cagr_5y > n.cagr_5y THEN 1.0 ELSE 0.0 END)
            FILTER (WHERE f.asset_group = 'Equity' AND f.cagr_5y IS NOT NULL) AS beat_5y,
        MEDIAN(f.cagr_3y) FILTER (WHERE f.sector = 'Healthcare') AS healthcare,
        MEDIAN(f.cagr_3y) FILTER (WHERE f.sector = 'Technology') AS technology,
        (SELECT MEDIAN(gap_3y) FROM pairs WHERE asset_group = 'Equity') AS equity_gap
    FROM funds AS f
    CROSS JOIN nifty AS n
    WHERE f.plan_group IN ('Direct', 'ETF')
),

by_plan AS (
    SELECT
        c.choice_order,
        c.choice,
        COUNT(*) AS fund_count,
        ANY_VALUE(n.cagr_5y) AS nifty_5y,
        ANY_VALUE(n.max_drawdown_3y) AS nifty_fall,
        MEDIAN(f.cagr_5y) FILTER (WHERE f.asset_group = 'Equity') AS equity_5y,
        AVG(CASE WHEN f.cagr_5y > n.cagr_5y THEN 1.0 ELSE 0.0 END)
            FILTER (WHERE f.asset_group = 'Equity' AND f.cagr_5y IS NOT NULL) AS beat_5y,
        MEDIAN(f.max_drawdown_3y) FILTER (WHERE f.asset_group = 'Equity') AS equity_fall,
        MEDIAN(f.max_drawdown_3y) FILTER (WHERE f.asset_group = 'Hybrid') AS hybrid_fall,
        AVG(CASE WHEN f.max_drawdown_3y < n.max_drawdown_3y THEN 1.0 ELSE 0.0 END)
            FILTER (WHERE f.asset_group = 'Equity' AND f.max_drawdown_3y IS NOT NULL) AS fell_more
    FROM plan_choices AS c
    INNER JOIN funds AS f USING (plan_group)
    CROSS JOIN nifty AS n
    GROUP BY c.choice_order, c.choice
),

by_cost AS (
    SELECT
        c.choice_order,
        c.choice,
        MEDIAN(p.gap_3y) AS gap_3y,
        MEDIAN(p.gap_5y) AS gap_5y,
        MEDIAN(p.extra_on_1_lakh) AS extra_on_1_lakh,
        COUNT(p.gap_3y) AS pairs_3y
    FROM cost_choices AS c
    INNER JOIN pairs AS p ON c.asset_group IS NULL OR p.asset_group = c.asset_group
    GROUP BY c.choice_order, c.choice
),

-- Funds without a Sharpe ratio get no rank, and must not push other funds down.
ranked AS (
    SELECT
        fund_label,
        RANK() OVER category AS sharpe_rank,
        COUNT(*) OVER (PARTITION BY asset_group, sub_category, plan_type) AS ranked_funds
    FROM funds
    WHERE sharpe IS NOT NULL AND sub_category IS NOT NULL
    WINDOW category AS (PARTITION BY asset_group, sub_category, plan_type ORDER BY sharpe DESC)
),

by_fund AS (
    SELECT
        c.choice_order,
        c.choice,
        f.cagr_3y,
        f.max_drawdown_3y,
        f.volatility_1y,
        r.sharpe_rank || ' of ' || r.ranked_funds AS rank_text
    FROM fund_choices AS c
    LEFT JOIN funds AS f ON f.fund_label = c.choice
    LEFT JOIN ranked AS r ON r.fund_label = c.choice
),

-- SYNTHETIC: the investor tables are made up.
demo_holdings AS (
    SELECT COUNT(DISTINCT investor_key) AS investors, SUM(aum_inr) AS money
    FROM 'data/marts/fct_holdings_demo.parquet'
),

demo_sip AS (
    SELECT
        SUM(amount) FILTER (WHERE date_key // 10000 = 2025) AS sip_2025,
        SUM(amount) FILTER (WHERE date_key // 10000 = 2024) AS sip_2024
    FROM 'data/marts/fct_transactions_demo.parquet'
    WHERE type = 'SIP'
),

cards (page_order, page, choice_order, choice, card_order, card, shown, value, label) AS (
    SELECT 1, 'Summary', 1, 'No filter on this page', c.card_order, c.card, c.shown, c.value, NULL
    FROM summary_page AS s,
        LATERAL (VALUES
            (1, 'Equity funds that beat the Nifty, 5Y', 'percent0', s.beat_5y),
            (2, 'Extra return a year, Direct equity, 3Y', 'percent2', s.equity_gap),
            (3, 'Healthcare funds, 3Y return a year', 'percent1', s.healthcare),
            (4, 'Technology funds, 3Y return a year', 'percent1', s.technology)
        ) AS c (card_order, card, shown, value)

    UNION ALL
    SELECT 2, 'Market Overview', p.choice_order, p.choice, c.card_order, c.card, c.shown, c.value, NULL
    FROM by_plan AS p,
        LATERAL (VALUES
            (1, 'Funds counted', 'count', p.fund_count),
            (2, 'Nifty 50, 5Y return a year', 'percent1', p.nifty_5y),
            (3, 'Middle equity fund, 5Y return a year', 'percent1', p.equity_5y),
            (4, 'Equity funds that beat it over 5Y', 'percent0', p.beat_5y)
        ) AS c (card_order, card, shown, value)

    UNION ALL
    SELECT 3, 'Risk', p.choice_order, p.choice, c.card_order, c.card, c.shown, c.value, NULL
    FROM by_plan AS p,
        LATERAL (VALUES
            (1, 'Middle equity fund, worst fall', 'percent1', p.equity_fall),
            (2, 'Middle hybrid fund, worst fall', 'percent1', p.hybrid_fall),
            (3, 'Nifty 50, worst fall', 'percent1', p.nifty_fall),
            (4, 'Equity funds that fell further', 'percent0', p.fell_more)
        ) AS c (card_order, card, shown, value)

    UNION ALL
    SELECT 4, 'Cost', p.choice_order, p.choice, c.card_order, c.card, c.shown, c.value, NULL
    FROM by_cost AS p,
        LATERAL (VALUES
            (1, 'Extra a year from Direct, 3Y', 'percent2', p.gap_3y),
            (2, 'Extra a year from Direct, 5Y', 'percent2', p.gap_5y),
            (3, 'Extra on ₹1 lakh after 5 years', 'rupees', p.extra_on_1_lakh),
            (4, 'Fund pairs compared, 3Y', 'count', p.pairs_3y)
        ) AS c (card_order, card, shown, value)

    UNION ALL
    SELECT 5, 'Fund Detail', p.choice_order, p.choice, c.card_order, c.card, c.shown, c.value, c.label
    FROM by_fund AS p,
        LATERAL (VALUES
            (1, '3Y return a year', 'percent1', p.cagr_3y, NULL),
            (2, 'Worst fall in 3 years', 'percent1', p.max_drawdown_3y, NULL),
            (3, 'Volatility, last year', 'percent1', p.volatility_1y, NULL),
            (4, 'Sharpe rank in its category', 'text', NULL, p.rank_text)
        ) AS c (card_order, card, shown, value, label)

    UNION ALL
    SELECT 6, 'Investor Demo', 1, 'No filter on this page', c.card_order, c.card, c.shown, c.value, NULL
    FROM demo_holdings AS h
    CROSS JOIN demo_sip AS s,
        LATERAL (VALUES
            (1, 'Investors (synthetic)', 'count', h.investors),
            (2, 'Money held (synthetic)', 'rupees', h.money),
            (3, 'Average holding (synthetic)', 'rupees', h.money / h.investors),
            (4, 'SIP growth, 2025 (synthetic)', 'percent1', s.sip_2025 / s.sip_2024 - 1)
        ) AS c (card_order, card, shown, value)
)

SELECT page, choice, card, shown, CAST(value AS DOUBLE) AS value, label
FROM cards
ORDER BY page_order, choice_order, card_order;
