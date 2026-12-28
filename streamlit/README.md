# MF Analytics — Streamlit App (multi-page)

Client-facing front-end for the Mutual Fund Analytics Platform. A multi-page
Streamlit app that reads a data snapshot stored in this repo, with a plain report-style theme.
No database is needed.

## Pages

| Page | What it does | Data scope |
|---|---|---|
| **Overview** (`app.py`) | the main question, the five funds, how the method held up, links | shortlist results + `docs/metrics.json` |
| **Fund Explorer** | search any fund, return and risk cards, 5Y NAV, peer ranking | **all 14k+ funds** (graceful degrade for AMFI snapshots) |
| **Trend Explorer** | fitted trend, direction, gap to trend, backtest results | 11 ETFs + 5 indices |
| **Risk Dashboard** | risk-return scatter, Sharpe heatmap, drawdown, beta | 16 funds with metrics |
| **SIP Calculator** | maturity, XIRR, 3-scenario compare, fund picks | pure math + 16-fund picks |
| **Portfolio Analyzer** | weighted metrics, efficient frontier, diversification | 16 funds with history |
| **Advisor Shortlist** | 5 funds for a moderate-risk client, with evidence and limits | 186 Direct-Growth schemes |

> **Data scope:** in the app, 11 ETFs and 5 indices carry a NAV time series and
> computed metrics, and other schemes show one NAV. The app reads `data/marts/` and `data/app/`
> (rebuild the first with dbt, as the main README shows, and the second with `scripts/etl/build_app_snapshot.py`). Data coverage figures come from `docs/metrics.json`.

## Architecture

```
streamlit/
├── app.py                  # menu + Overview page
├── views/                  # 01_Fund_Explorer … 06_Advisor_Shortlist
├── utils/
│   ├── db.py               # SQLAlchemy engine + @st.cache_data queries
│   ├── metrics.py          # SIP/XIRR/portfolio math (pure, testable)
│   ├── snapshot.py         # reads the data files stored in the repo
│   ├── ui.py               # shared header, cards and table formats
│   └── charts.py           # Plotly builders, one colour per asset class
└── .streamlit/
    ├── config.toml         # theme + server
    └── secrets.toml.example # DB creds template
```

`views/02_Trend_Explorer.py` reuses
[`scripts/ml/nav_trend.explore_trend`](../scripts/ml/nav_trend.py).

**Optional database:** set `USE_DATABASE=true` in `.env` or Streamlit secrets to read
from PostgreSQL. Credentials come from Streamlit secrets first, then `.env`
(`LOCAL_DB_*`). If the database can't be reached, the app uses the snapshot.

---

## Run locally

```bash
# from the repo root, with the venv active
streamlit run streamlit/app.py        # → http://localhost:8501
```

### Trend CLI (no UI)

```bash
python scripts/ml/nav_trend.py --list
python scripts/ml/nav_trend.py --fund-code NIFTYBEES.NS
```

---

## Deploy on Hostinger VPS

### Optional database: Supabase (free PostgreSQL)

Skip this section to run from the snapshot.

The app uses `psycopg2`, so it needs a network-reachable **PostgreSQL** (your
local Postgres isn't reachable from the VPS, and Azure SQL is SQL Server — a
different driver). Use a free **Supabase** Postgres project:

1. Create a project at supabase.com and note the **Session pooler** connection
   (host `aws-0-<region>.pooler.supabase.com`, port `5432`, user
   `postgres.<ref>`, db `postgres`). The pooler gives IPv4, which the VPS needs.
2. Migrate the local DB (only ~48 MB) — dumps the whole `dbo` schema:
   ```bash
   pg_dump -h localhost -U postgres -d mf_analytics --schema=dbo \
           --no-owner --no-privileges -f mf_dump.sql
   psql "postgresql://postgres.<ref>:<pwd>@aws-0-<region>.pooler.supabase.com:5432/postgres" \
        -f mf_dump.sql
   ```
3. On the VPS, point the `.env` `LOCAL_DB_*` vars at Supabase (host/port/name/
   user/password) and set `USE_DATABASE=true`.

### Run (current mode: direct port, quick test)

```bash
ssh root@srv973497.hstgr.cloud
cd ~/mf-analytics-platform && git pull origin main
touch .env                                             # must exist, may be empty
docker compose -f streamlit/docker-compose.yml up -d --build
```

Reachable at `http://<VPS-IP>:8501` (or `http://srv973497.hstgr.cloud:8501`).
Ensure port **8501** is open in the VPS / Hostinger firewall. Health check:
`curl http://localhost:8501/_stcore/health` → `ok`.

### Later: own domain + HTTPS via Traefik

To serve at e.g. `https://nav.finonuscapital.com`, add a DNS A-record to your
VPS IP, then in `docker-compose.yml` remove the `ports:` block and uncomment the
`networks:` + Traefik `labels:` blocks (the VPS already runs Traefik). Compose
restarts the container on failure (`restart: unless-stopped`).

---

## Notes

- Trend scenarios are statistical descriptions of historical NAV — **not investment
  advice**.
- Prophet fits are cached per fund for 1 hour
  (`st.cache_data`), so repeat views are instant.
