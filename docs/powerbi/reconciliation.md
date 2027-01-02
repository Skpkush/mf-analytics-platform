# Proving the numbers

Every card in the Power BI report is compared with a separate SQL calculation. The SQL reads
`data/marts/` directly and does not use the Power BI formulas.

| File | What it holds |
|---|---|
| `tests/reconciliation/powerbi_checks.sql` | The calculation for all 24 cards |
| `docs/powerbi/reconciliation.csv` | 72 rows: the SQL value and the value read from the report |
| `scripts/analysis/powerbi_reconciliation.py` | Builds the CSV and compares the two columns |

## Result

**The report has to be read again.** The data moved forward to 24 December 2026, so the SQL column is new and
the `powerbi_value` column is empty until the report is refreshed.

On the earlier data, up to 27 May 2026, 72 of 72 values matched. The check was done on 24 December 2026. Claude Code operated the report in Power BI Desktop, set
each choice, and typed the values from screenshots of the cards, not from the SQL or the model.
The screenshots are joined in one picture, so anyone can check the sheet against them:

![Every card reading, with its filter](../screenshots/powerbi_reconciliation.png)

## How to fill it in again

Open `reconciliation.csv` and type what each card shows into `powerbi_value`. Type it as you see it,
with the % sign. If a card shows `--` or nothing, type `blank`. In Excel, keep the CSV UTF-8 format when
you save.

| Page | How to set each choice |
|---|---|
| Summary, Investor Demo | Nothing to set |
| Market Overview, Risk | Click **Direct** or **Regular** at the top. For all three plans, press Reset, then Ctrl+click **Regular** |
| Cost | Open **Asset group**, untick the old choice and tick the new one. For all groups, untick everything |
| Fund Detail | On Fund Finder, set the filters below, right-click the fund, then **Drill through > Fund Detail** |

Filters on Fund Finder for the four funds:

| Fund | Asset group | Fund house |
|---|---|---|
| Parag Parikh Conservative Hybrid | Not needed: it is the fund shown when Fund Detail is opened from the menu | |
| HDFC Mid Cap | Equity | HDFC |
| Aditya Birla Sun Life BSE Sensex ETF | Index funds and ETFs | Aditya Birla Sun Life |
| Samco Active Momentum | Equity | Samco |

In Power BI Desktop, buttons such as Reset and Back need Ctrl+click.

Then compare the two columns:

```powershell
python scripts/analysis/powerbi_reconciliation.py --check
```

## What this does and does not prove

- It proves that the cards show what the data files say, for the opening view and three other choices.
- It does not prove that the data files are right. The checks in `docs/analysis/data_quality/` cover that.
- Charts and tables are not in the CSV. Sector Analysis, Fund Finder and Advisor Shortlist have no cards.
