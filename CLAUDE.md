# CLAUDE.md — Project Context for Claude Code

> This file is automatically read by Claude Code at the start of every session.
> It contains everything Claude Code needs to work effectively in this repo.

---

## 🎯 Project Identity

**Name:** Mutual Fund Analytics Platform
**Owner:** Sumit Kumar Prajapat ([Skpkush on GitHub](https://github.com/Skpkush))
**Type:** Production-grade portfolio project for Senior Data Analyst role (₹9-11 LPA target)

---

## Current work
Follow docs/UPGRADE_PLAN.md, one task at a time.

## Stack
- Python 3.11+, pandas, DuckDB, dbt-duckdb (Phase 5), pytest, ruff
- Power BI Desktop, saved as PBIP
- Streamlit Community Cloud, served from repo snapshots (target: until task 1.4 is done, the app tries the database first)
- GitHub Actions
- Azure was used in a 2026 trial. Its files are history, not live infrastructure.

## Rules
- Never claim something ran unless a log, screenshot or CI run proves it.
- Never hardcode a business number. Project numbers come from docs/metrics.json.
- Returns and alpha are stored as decimals (0.1489), and formatted only at display.
- Investor data is synthetic and must be labelled so wherever it appears.
- Never overwrite files in data/raw.
- Do not push. The owner reviews and pushes.
- No new dependencies without justification. If you need a new package, explain why and update `requirements.txt`.

---

## 📁 Project Structure Convention

```
mf-analytics-platform/
├── scripts/
│   ├── ingestion/      # Data acquisition (Yahoo, AMFI)
│   ├── transformation/ # Cleaning, validation, feature engineering
│   ├── analytics/      # Financial metric calculations
│   └── ml/             # Prophet trend exploration + backtest
├── sql/
│   ├── ddl/            # CREATE TABLE
│   ├── dml/            # INSERT, UPDATE, MERGE
│   ├── views/          # Analytical views
│   └── procs/          # Stored procedures
├── azure/              # Azure trial files (history, not live)
├── powerbi/            # PBIX + DAX docs
├── streamlit/          # Streamlit app
├── docs/               # Architecture, case study, screenshots
├── notebooks/          # Jupyter notebooks (exploratory only)
├── tests/              # pytest
└── data/{raw,processed,external}/
```

**Rule:** New files MUST go into the correct folder. Do not put scripts in root.

---

## 🎨 Code Style Standards

### Python
- **Type hints everywhere.** No `def foo(x):` — always `def foo(x: int) -> str:`
- **Docstrings** on every function — Google style.
- **Logging, not print().** Use the standard `logging` module.
- **Pathlib, not os.path.** Use `Path` objects for all file operations.
- **Error handling.** Every external call (API, DB, file) wrapped in try/except with retry logic.
- **Black formatting.** Line length 100.
- **No magic numbers.** Use named constants at the top of the file.

### SQL
- **Uppercase keywords.** `SELECT`, `FROM`, `JOIN` — not lowercase.
- **CTEs over subqueries.** Readability over cleverness.
- **Indexes documented.** Every index should have a comment explaining why.
- **Schema prefixes.** Always `dbo.Dim_Fund`, not `Dim_Fund`.

### Git
- **Conventional commits.** `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `perf:`
- **Atomic commits.** One logical change per commit.
- **No "WIP" or "stuff" commits.** Squash before pushing if needed.

---

## ⚠️ KNOWN PATTERN TO WATCH (FROM USER MEMORY)

The user has a documented pattern of using **planning, documentation, and exploration as avoidance of execution.**

If during a session the user:
- Asks to "create another PDF document" instead of writing code
- Asks to "research more options" before executing what's already decided
- Wants to "explore a new approach" mid-task
- Suggests adding work that is not in `docs/UPGRADE_PLAN.md`

**Response protocol:**
1. Acknowledge the request once.
2. Flag the pattern *briefly and only once* — do not lecture.
3. Connect to the current task in `docs/UPGRADE_PLAN.md`.
4. Ask: "Do you want to do this now, or finish [the current task] first?"
5. Respect the user's decision and move on.

Do not bring up this pattern more than once per session. The user has acknowledged it; nagging is counterproductive.

---

## 🗣️ Communication Style

- **Hinglish for casual back-and-forth.** Match the user's register.
- **English for technical code explanations.** Comments in English.
- **No excessive agreement.** If the user's request creates a problem (timeline, scope, architecture), say so directly. The user has explicitly asked for honest pushback in their preferences.
- **Honorifics for deities.** "Bhagwan Krishna," "Shri Hanuman ji" — never just "Krishna" or "Hanuman."
- **Surname:** Prajapat. Not Pushkar.

---

## 🔌 Environment

- **OS:** Windows 11
- **Python:** 3.11+ in venv at `./venv/`
- **DB:** Not required for the app, which can run from `data/app/`. Older ETL scripts expect PostgreSQL (`mf_analytics`).
- **Secrets:** `.env` file (gitignored). Template in `.env.example`.

---

## 📞 When in Doubt

- Architecture decision? → `docs/architecture/architecture.md`
- Scope question? → `docs/UPGRADE_PLAN.md`
- Style question? → This file, "Code Style Standards" section
- "Should I add this feature?" → Default to NO unless it's in `docs/UPGRADE_PLAN.md`
