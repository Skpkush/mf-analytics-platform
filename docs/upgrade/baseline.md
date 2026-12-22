# Test baseline before the upgrade

Starting point for the work in `docs/UPGRADE_PLAN.md` (task 0.3).

| Item | Value |
|---|---|
| Date | 2026-12-22 |
| Commit | `4c13aea`, plus the `requirements.txt` change below |
| System | Windows 11, Python 3.11.9 |
| Environment | New `venv/`, installed only from `requirements.txt` |

## Commands

```bash
python -m venv venv
venv/Scripts/python -m pip install -r requirements.txt
venv/Scripts/python -m pip check
venv/Scripts/python -m pytest -q
```

## Result

`pip check`: no broken requirements found.

`pytest -q`: **47 passed, 1 failed, 0 skipped.**

| File | Passed | Failed |
|---|---:|---:|
| `tests/test_analysis_and_numbers.py` | 19 | 0 |
| `tests/test_data_quality.py` | 28 | 0 |
| `azure/functions/fn_compute_daily_metrics/test_local.py` | 0 | 1 |

### The failure

```text
test_metric_computations
azure\functions\fn_compute_daily_metrics\compute.py:16: ModuleNotFoundError: No module named 'pyodbc'
```

This is a smoke test for the Azure Function from the 2026 trial. With no pytest configuration,
a plain `pytest` also collects it. `pytest tests` does not, and passes 47 of 47.
The test also needs a local PostgreSQL `mf_analytics` database loaded with data, so installing
`pyodbc` alone would not be enough. It has not been fixed here.

One warning comes from the `anyio` package (`PytestRemovedIn10Warning`), not from this project.

## Blocker fixed

`pytest` was missing from `requirements.txt`, so a fresh clone could not run any test
(`No module named pytest`). Added `pytest==9.2.0` and its dependencies `iniconfig==2.3.1`
and `pluggy==1.7.0`. No other version changed.

## What these tests do not cover

- Streamlit pages: none are opened.
- Raw NAV data: no check for unit splits or bad prices in the real files.
- Power BI: no value is compared with the source data.
- README numbers: checked only against `docs/metrics.json`, not recalculated from the data.

Passing tests therefore do not show that the published numbers are correct.
