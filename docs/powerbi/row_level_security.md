# Row-level security (demonstration)

The model has one role, `AMC_HDFC`. A reader in this role sees HDFC funds and the market indices, and no
other fund house. The role is saved in
`powerbi/report/mf_analytics.SemanticModel/definition/roles/AMC_HDFC.tmdl`.

## The rule

It filters the `dim_fund` table:

```dax
[amc_short_name] = "HDFC" || [is_benchmark] = TRUE ()
```

- The first part keeps HDFC funds. Every table linked to `dim_fund` is filtered with it.
- The second part keeps the indices. Without it, every Nifty 50 comparison would be blank for this role.

## What the role sees

| Item | Full report | `AMC_HDFC` |
|---|---|---|
| Funds with usable figures | 3,287 | 170 |
| Indices | 5 | 5 |
| Funds in the Advisor Shortlist table | 5 | 0 |
| Investors on the Investor Demo page (synthetic) | 500 | 65 |

These are correct results, not errors:

- **Advisor Shortlist:** the table is empty, because none of the five funds is an HDFC fund. The funnel and
  the past-test charts still show, because they hold totals and no fund names.
- **Summary:** the Healthcare card is blank, because no HDFC healthcare fund has a 3-year history.
- **Fund Detail:** it first asks the reader to choose a fund, because the default fund is from another house.
- **Category rank and "Middle of its category":** left blank on purpose. The role hides other fund houses, so
  a rank would compare HDFC only with itself. The measure `[Fund Houses Visible]` controls this.

## How it was tested

The open model was queried as `AMC_HDFC` on 24 December 2026, and the results were compared with the same
figures worked out in Python. All 101 figures matched, and HDFC and the index provider were the only
houses returned.

It was also checked with **View as** in Power BI Desktop on the same day. The Nifty 50 figures still showed on
Market Overview, Fund Finder listed only HDFC funds, and the category rank on Fund Detail was blank.

![Market Overview seen as AMC_HDFC](../screenshots/rls_amc_hdfc.png)

To see it in Power BI Desktop:

1. Go to **Modeling > View as**, tick `AMC_HDFC` and select **OK**.
2. Open Market Overview. The Nifty 50 figures should still show.
3. Open Fund Finder, right-click a fund and drill through to Fund Detail. The category rank should be blank.
4. Select **Stop viewing**.

## Limits

- **It is a demonstration.** There is one fixed role. It does not work out who is signed in.
- **It protects data only after publishing.** People must be assigned to the role in the Power BI Service and
  have view-only access. Anyone with the project files, or with edit rights, can see everything.
- **It hides funds, not investors.** The investor list itself is not filtered. That is safe here only because
  every investor is made up. Real client data would need its own rule.
- **Fixed titles describe the whole market.** They do not change for one fund house.
  For example, Market Overview says equity funds lagged in 2022, but HDFC's middle equity fund did not.
