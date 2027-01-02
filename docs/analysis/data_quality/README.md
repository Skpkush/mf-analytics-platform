# Large one-day NAV moves: splits, or something else?

**Finding:** unit splits caused the odd gold ETF return, but not the 221.92% top fund. The suspicion that splits explain both (Q1 in the [upgrade plan](../../UPGRADE_PLAN.md)) is half true.

This step only investigates. No NAV or published metric has been changed.

## What was checked

Every one-day NAV move above 20%, up or down, in the AMFI history from 2 June 2021 to 31 May 2026: 9,846,600 rows and 12,986 funds.

| Type of move | Moves | What it usually means |
|---|---:|---|
| Split-like | 75 | Ratio within 5% of a common split factor, and the new level lasted 5 NAV dates |
| IDCW option | 286 | Mostly payouts, often when a fund closed |
| Segregated portfolio | 194 | Recoveries and payouts from bad debt. 8 also have a split-like ratio of about 2 |
| Other | 62 | Mostly silver funds, plus debt recoveries |
| **Total** | **617** | 562 funds: 432 falls and 185 rises |

- **Type is a hint based on the fund's name and the ratio.** The decision for each move is made in task 2.2.
- **353 moves came within 5 NAV dates of the fund's last NAV.** That fits closing payouts, not splits.
- **Zero NAVs:** 140,293 rows in 311 funds. They are left out, because a move from zero has no ratio.

## Gold ETF 5Y return of -4.58%

The figure on the old dashboard is an average, and it can be reproduced exactly. It covers 9 AMFI gold ETFs plus the Yahoo row for `GOLDBEES.NS`.

| Fund | Split date | NAV before | NAV after | Factor | 5Y CAGR as stored | Allowing for the split |
|---|---|---:|---:|---|---:|---:|
| SBI Gold ETF | 2022-01-10 | 4,227.26 | 42.38 | 1/100 | -50.40% | 24.58% |
| Aditya Birla Sun Life Gold ETF | 2021-11-29 | 4,406.25 | 43.94 | 1/100 | -50.34% | 24.73% |
| Invesco India Gold ETF | 2026-04-30 | 12,786.24 | 129.84 | 1/100 | -50.33% | 24.77% |
| Quantum Gold Fund | 2021-12-20 | 2,107.29 | 41.84 | 1/50 | -42.98% | 24.68% |
| Kotak Gold ETF | 2021-07-23 | 414.73 | 41.62 | 1/10 | -21.32% | 24.69% |

- **After allowing for splits, all 10 AMFI gold ETFs agree:** 24.5% to 24.8% a year, 24.69% on average. The five that never split already showed this.
- **Kotak was missing from the old average.** The old outlier rule removed its pre-split NAVs, which left no 5Y starting point. That rule hid the problem and did not fix it.
- **1Y returns are wrong too.** Ten funds had a split-like break in the last year, including the LIC, Groww and Invesco gold ETFs.

## The 221.92% fund

It is **Nippon India Taiwan Equity Fund, Direct Plan**. Its NAV went from 12.2925 on 29 May 2025 to 39.5724 on 29 May 2026.

- It had no one-day move above 20% in that year. The largest was -6.74%, on 9 March 2026.
- The Regular Plan shows a similar rise, 217.52%.
- So the data shows a steady rise, not a split. **The return has not been checked against a source outside AMFI**, so do that in task 2.2.

## Top 50 one-year returns

45 of the top 50 have a move above 20% inside the year, but none is split-like. All 45 are silver funds that fell on 1 or 2 February 2026. Many AMCs' funds fell together, which points to a market move, not a data error.

## Moves by AMC and category

| AMC | Moves | | Category | Moves |
|---|---:|---|---|---:|
| UTI | 142 | | Unknown (not in the current AMFI file) | 144 |
| HDFC | 95 | | Closed-ended income | 140 |
| Aditya Birla Sun Life | 89 | | Domestic fund of funds | 57 |
| Franklin Templeton | 65 | | Other ETFs | 55 |
| Nippon India | 50 | | Credit risk | 41 |

All counts are in [`summary.json`](summary.json).

## Returns above 50%

115 funds that can be compared had a 1Y return above 50% on 27 May 2026. On 24 December 2026, none did. [`high_returns.csv`](high_returns.csv) lists each one for a decision.

| Group | Funds | 1Y return | Look closer |
|---|---:|---|---:|
| Silver | 37 | 154% to 167% | 0 |
| Gold and silver | 2 | 110% to 111% | 0 |
| Gold | 52 | 59% to 63% | 0 |
| Nasdaq and US | 14 | 56% to 85% | 2 |
| Other overseas and thematic | 10 | 55% to 106% | 10 |

- **Decisions so far:** the 103 funds that match their group are recorded as `real`, approved in bulk. The 12 marked "look closer" are still open.
- **"Look closer"** means the fund is more than 10 points from its group's median, or its group holds unrelated funds.
- **Motilal Oswal Nasdaq 100 Fund of Fund** returned 85%, against 57% for the NAV of the Nasdaq 100 ETF from the same AMC. That ETF's market price rose 86% on Yahoo. A likely reason is that the fund values its ETF units at market price, but this has not been checked with the AMC.
- **23 more growth funds** passed 50% but had a NAV on fewer than 95% of Nifty trading days, so they are not compared. Most hold overseas shares, including Nippon India Taiwan Equity.

## How to review the files

- [`nav_breaks.csv`](nav_breaks.csv): one row per move. Start with `looks_like_split`, then sort by `same_amc_breaks_that_day`.
- [`top_returns.csv`](top_returns.csv): the 50 highest 1Y returns among funds with a NAV in the last 10 days of the file.
- [`gold_5y.csv`](gold_5y.csv): the gold calculation, fund by fund.

Good to know:

- `ratio`, `return_1y` and the CAGR columns are decimals, so 0.25 means 25%.
- `returns_to_earlier_level` is meant to catch bad prices. It also marks funds that are simply volatile, such as silver.
- `category` comes from the current AMFI file, so it is unknown for funds that have closed.
- A split on the same day as a large market move could fall outside the 5% tolerance.

## Task 2.2: make the decisions

[`nav_break_review.csv`](nav_break_review.csv) has every move, plus the 5 top returns that no large move explains. Each row has a **suggested** decision and a reason. The suggestions come from rules, not from a person or an outside source.

| Suggested | Confidence | Rows | Groups | Why |
|---|---|---:|---:|---|
| `split` | high | 72 | 21 | Within 2% of a split factor, and the new level lasted |
| `split` | medium | 3 | 3 | Within 5%, so check these more carefully |
| `real` | high | 73 | 24 | Silver funds of at least 5 AMCs moved the same way |
| `real` | low | 10 | 5 | Needs research: no rule explains it |
| `exclude` | high | 194 | 8 | Segregated portfolios |
| `exclude` | medium | 270 | 95 | Closing payouts, IDCW payouts and long gaps between NAVs |

No move fits `bad_tick`, a jump that goes back.

1. Open the file in Excel and save a copy as `data/reference/nav_break_decisions.csv`.
2. Fill in `decision` for each row. Rows with the same `group` share an AMC, a date and a suggestion, so they can usually be decided together.
3. Research the 10 low-confidence rows.
4. Check at least 5 splits against the AMC's own notice, and paste each link in `source_url`.

Possible sources for the hard rows and five splits are in [`source_notes.md`](source_notes.md).

`row_id` identifies each row even if Excel changes the date format. `split_factor` is a decimal, because Excel reads `1/10` as a date.

## Reproduce

```bash
python scripts/analysis/profile_nav_breaks.py
python scripts/analysis/suggest_nav_decisions.py
```

## Moves from June to December 2026

The new data has 43 more moves above 20%. The rule for unit splits explains 27 of them: 21 UTI Liquid Fund plans and 6 ETFs. The other 16 are in [`nav_moves_to_review_202612.csv`](nav_moves_to_review_202612.csv), and the owner accepted the suggestions on 28 December 2026.

| Decision | Moves | Why |
|---|---:|---|
| `real` | 2 | Mirae S&P 500 Top 50 fund of funds. Its ETF's own NAV barely moved, so the ETF's market price probably rose above it |
| `exclude` | 10 | Payouts, closing funds, and one fund with no NAV for 126 days |
| `exclude` | 4 | HSBC Brazil plans fell 20% on 26 October 2026 and stayed down. **No explanation has been found** |

## AMFI's new file layout (checked 27 December 2026)

Between June and December 2026, AMFI moved the plan and option out of the scheme name into their own columns, and renamed its categories. `scripts/ingestion/amfi_format.py` reads both layouts and stops if a column is missing or unknown.

- **NAVs are the same.** All 11,777 NAVs from 28 to 31 May 2026 match between the old and new files.
- **Some new columns are wrong or empty.** For example, an unclaimed dividend pool is marked "Growth". A scheme code always belongs to one plan and option, so the earlier name is kept when the new columns contradict it.
- **ETFs ignore the plan and option columns.** SBI marks its ETFs as IDCW, which would drop them from the comparisons.
- **57 categories are new names.** [`new_amfi_categories.csv`](new_amfi_categories.csv) lists each one, where its funds were in May, and the suggested group. Eight needed a person's judgement, and the owner accepted them on 28 December 2026.
- **Two more new names came on 2 January 2027,** and they stopped the first daily run on GitHub. 20 Sundaram close-ended ELSS funds got a new label and stay in Equity. 4 schemes of a new Nippon India fund are the first with a 25-year life cycle label, and they join the other life cycle funds in Solution oriented.
- **AMFI files Aditya Birla Sun Life Gold ETF under Equity ETF,** so it moves from Gold to Index funds and ETFs when the new list is used.
- **Fixed on 1 January 2027:** 7 unclaimed-money pools counted as comparable funds, because their names say "Growth". They are now left out, so the count went from 3,521 to 3,514.
