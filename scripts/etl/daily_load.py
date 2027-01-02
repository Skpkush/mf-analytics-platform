"""Add the newest NAVs and rebuild every table, in a copy of the project's data.

The job never touches data/raw or data/marts. It copies the files it needs to
data/daily/work, adds the new days there and runs dbt on that folder. The result goes to
data/daily/saved, which the next run starts from. On GitHub, that folder is kept in the
`data-latest` release. See .github/workflows/daily_nav.yml.

A run can be repeated, and a missed day is caught up: each run asks for everything since
the last stored NAV, plus a week. If anything fails, data/daily/saved stays as it was.

Usage:
    python -m scripts.etl.daily_load
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd

from scripts.ingestion import fetch_amfi_nav, fetch_yahoo_finance
from scripts.ingestion.raw_files import keep_dropped_prices, load_nav_history

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA = PROJECT_ROOT / "data"
DBT_FOLDER = PROJECT_ROOT / "dbt"
DAILY_FOLDER = DATA / "daily"
INDIA = ZoneInfo("Asia/Kolkata")

HISTORY, CURRENT = "amfi_nav_history", "amfi_nav_current"
FUNDS, BENCHMARK = "yahoo_funds", "yahoo_benchmark"
SNAPSHOT = "snap_fund_category.parquet"
RUN_FILE = "last_run.json"
REVIEW_FILE = "review.md"  # The text of a GitHub issue. Only made when there is a question.
DECISIONS_FILE = "data/reference/nav_break_decisions.csv"
NIFTY_50 = "^NSEI"
YAHOO_YEARS = 5

MIN_SCHEME_SHARE = 0.95  # Of the schemes in the previous list.
MIN_NAV_SHARE = 0.90  # Of the NAVs on a normal trading day.
NORMAL_DAYS = 10  # Trading days that show how many NAVs are normal.
RECENT = pd.Timedelta(days=45)  # Holds NORMAL_DAYS trading days, even with many holidays.
MAX_NIFTY_AGE = pd.Timedelta(days=6)  # Weekends and holidays pass. The same limit as in dbt.

logger = logging.getLogger("daily_load")


class DataCheckError(ValueError):
    """The downloaded data looks wrong, so nothing may be saved."""


@dataclass(frozen=True)
class Sources:
    """The downloads, so that tests can replace them."""

    current: Callable[[dict[str, str]], pd.DataFrame | None]
    history: Callable[[datetime, datetime, dict[str, str]], pd.DataFrame]
    yahoo: Callable[[str, datetime], pd.DataFrame]


def _yahoo(name: str, today: datetime) -> pd.DataFrame:
    """Download five years of prices, up to yesterday, because today's market may be open."""
    tickers = {
        FUNDS: fetch_yahoo_finance.FUND_TICKERS,
        BENCHMARK: fetch_yahoo_finance.BENCHMARK_TICKERS,
    }[name]
    start = pd.Timestamp(today) - pd.DateOffset(years=YAHOO_YEARS)
    return fetch_yahoo_finance.fetch_batch(
        tickers, f"{start:%Y-%m-%d}", f"{today:%Y-%m-%d}", name
    )


INTERNET = Sources(
    current=lambda names: fetch_amfi_nav.fetch_amfi_current(earlier=names),
    history=lambda start, end, names: fetch_amfi_nav.fetch_amfi_historical(
        start, end, earlier=names
    ),
    yahoo=_yahoo,
)


def newest(folder: Path, name: str) -> Path:
    """Return the newest file of one kind. Names end in a date, so it is the last one.

    Raises:
        FileNotFoundError: If there is none.
    """
    files = sorted(folder.glob(f"{name}_*.parquet"), key=lambda path: path.name)
    if not files:
        raise FileNotFoundError(f"No {name} file in {folder}.")
    return files[-1]


def prepare(data: Path, saved: Path, work: Path) -> None:
    """Fill the work folder with the project's files and the last saved run.

    Args:
        data: The project's data folder. Only read.
        saved: Result of the last run. May not exist yet.
        work: Emptied and filled again.
    """
    if work.exists():
        shutil.rmtree(work)
    for name in ("raw", "processed", "snapshots"):
        (work / name).mkdir(parents=True)
    for path in (data / "raw").glob("*.parquet"):
        shutil.copy2(path, work / "raw")
    for path in (data / "processed").glob("transactions_clean_*.parquet"):
        shutil.copy2(path, work / "processed")
    shutil.copy2(data / "snapshots" / SNAPSHOT, work / "snapshots")
    if not (saved / "raw").exists():
        logger.info("No earlier run was found, so this one starts from the project's own files")
        return
    shutil.copy2(saved / "snapshots" / SNAPSHOT, work / "snapshots")
    for path in (saved / "raw").glob("*.parquet"):
        name = path.name.split("_2")[0]
        # A newer file in the project already covers the days this one added.
        if newest(data / "raw", name).name < path.name:
            shutil.copy2(path, work / "raw")


def check_schemes(new: pd.DataFrame | None, earlier: pd.DataFrame) -> pd.DataFrame:
    """Return AMFI's current list if it is complete.

    Raises:
        DataCheckError: If it is missing, has repeated codes, or is much shorter than before.
    """
    if new is None or new.empty:
        raise DataCheckError("AMFI's current list could not be downloaded.")
    if new["scheme_code"].duplicated().any():
        raise DataCheckError("AMFI's current list has the same scheme twice.")
    if len(new) < MIN_SCHEME_SHARE * len(earlier):
        raise DataCheckError(
            f"AMFI's list has {len(new):,} schemes, but the last one had {len(earlier):,}."
        )
    return new


def last_trading_day(benchmark: pd.DataFrame, today: datetime) -> pd.Timestamp:
    """Return the Nifty 50's last day with a price.

    Raises:
        DataCheckError: If there is no price, or the last one is old.
    """
    nifty = benchmark[(benchmark["ticker"] == NIFTY_50) & benchmark["close"].notna()]
    if nifty.empty:
        raise DataCheckError("Yahoo sent no Nifty 50 prices.")
    last = _days(nifty["date"]).max()
    if pd.Timestamp(today.date()) - last > MAX_NIFTY_AGE:
        raise DataCheckError(f"The last Nifty 50 price is old: {last.date()}.")
    return last


def _days(dates: pd.Series) -> pd.Series:
    """Turn Yahoo's times into plain Indian dates."""
    if dates.dt.tz is not None:
        dates = dates.dt.tz_convert(INDIA).dt.tz_localize(None)
    return dates.dt.normalize()


def check_navs(history: pd.DataFrame, benchmark: pd.DataFrame, last: pd.Timestamp) -> int:
    """Return the number of NAVs on the last trading day, if it is normal.

    Days are compared with other Nifty 50 days, so weekends and holidays don't matter.

    Args:
        history: Every NAV, with scheme_code and date.
        benchmark: Index prices.
        last: The Nifty 50's last day.

    Raises:
        DataCheckError: If that day has far fewer NAVs than the days before it.
    """
    nifty = benchmark[(benchmark["ticker"] == NIFTY_50) & benchmark["close"].notna()]
    days = _days(nifty["date"]).drop_duplicates().sort_values()
    days = days[days <= last].tail(NORMAL_DAYS + 1)
    counts = history.loc[history["date"].isin(days), "date"].value_counts()
    counts = counts.reindex(days, fill_value=0)
    normal = counts.iloc[:-1].median()
    if counts.iloc[-1] < MIN_NAV_SHARE * normal or counts.iloc[-1] == 0:
        raise DataCheckError(
            f"{last.date()} has {counts.iloc[-1]:,} NAVs, but a normal day has {normal:,.0f}."
        )
    return int(counts.iloc[-1])


def add_new_days(work: Path, sources: Sources, now: datetime) -> dict[str, object]:
    """Download, check and add the newest data to the work folder.

    Args:
        work: Folder made by `prepare`.
        sources: Where to download from.
        now: Time of the run, in India.

    Returns:
        Facts about the run.

    Raises:
        DataCheckError: If the new data looks wrong.
    """
    raw = work / "raw"
    today = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    stamp = f"{today:%Y%m%d}_daily.parquet"  # Sorts after a project file of the same day.

    benchmark = sources.yahoo(BENCHMARK, today)
    if benchmark.empty:
        raise DataCheckError("Yahoo sent no index prices.")
    last = last_trading_day(benchmark, today)
    funds = sources.yahoo(FUNDS, today)
    if funds.empty:
        raise DataCheckError("Yahoo sent no ETF prices.")

    names = fetch_amfi_nav.earlier_names(raw)
    earlier = pd.read_parquet(newest(raw, CURRENT), columns=["scheme_code"])
    current = check_schemes(sources.current(names), earlier)
    names |= dict(zip(current["scheme_code"], current["scheme_name"], strict=True))

    stored = load_nav_history(raw, ["scheme_code", "date", "nav"])
    start = min(stored["date"].max(), pd.Timestamp(today))
    start -= pd.Timedelta(days=fetch_amfi_nav.OVERLAP_DAYS)
    fetched = sources.history(start.to_pydatetime(), today, names)
    added = fetch_amfi_nav.only_new_rows(fetched, stored)
    keys = ["scheme_code", "date"]
    recent = stored.loc[stored["date"] >= last - RECENT, keys]
    navs = check_navs(pd.concat([recent, added[keys]]).drop_duplicates(), benchmark, last)

    # All daily rows stay in one file, so the saved result doesn't grow into many files.
    before = sorted(raw.glob(f"{HISTORY}_*_daily.parquet"))
    rows = pd.concat([*(pd.read_parquet(path) for path in before), added], ignore_index=True)
    rows = rows.drop_duplicates(["scheme_code", "date"], keep="last")
    for path in before:
        path.unlink()
    if not rows.empty:
        rows.to_parquet(raw / f"{HISTORY}_{stamp}", index=False)
    not_sent: list[str] = []  # Their old prices are kept, so the run says which they are.
    for name, table in ((FUNDS, funds), (BENCHMARK, benchmark)):
        old = pd.read_parquet(newest(raw, name))
        not_sent += sorted(set(old["ticker"]) - set(table["ticker"]))
        keep_dropped_prices(table, old).to_parquet(raw / f"{name}_{stamp}", index=False)
    current.to_parquet(raw / f"{CURRENT}_{stamp}", index=False)
    return {
        "run_at": now.isoformat(timespec="seconds"),
        "as_of": last.date().isoformat(),
        "navs_on_last_day": navs,
        "rows_added": len(added),
        "rows_added_since_project_files": len(rows),
        "schemes_listed": len(current),
        "tickers_yahoo_did_not_send": not_sent,
    }


def find_dbt() -> str:
    """Find dbt in its own environment, or on the path.

    Raises:
        FileNotFoundError: If dbt is not installed.
    """
    for path in ("venv-dbt/Scripts/dbt.exe", "venv-dbt/bin/dbt"):
        if (PROJECT_ROOT / path).exists():
            return str(PROJECT_ROOT / path)
    found = shutil.which("dbt")
    if found is None:
        raise FileNotFoundError("dbt is not installed. See requirements-dbt.txt.")
    return found


def run_dbt(work: Path, result: Path, dbt_folder: Path = DBT_FOLDER) -> None:
    """Build and test every table on the work folder, then write the tables to `result`.

    Args:
        work: Folder with the raw files.
        result: Gets marts/, processed/ and snapshots/.
        dbt_folder: The dbt project.

    Raises:
        subprocess.CalledProcessError: If a table, a test or the data age check fails.
    """
    environment = os.environ | {"MF_DBT_DATABASE": (work / "mf_analytics.duckdb").as_posix()}
    variables = json.dumps({"data_dir": work.as_posix()})
    for name in ("marts", "processed", "snapshots"):
        (result / name).mkdir(parents=True, exist_ok=True)
    for command in (
        ["build"],
        ["source", "freshness"],
        ["run-operation", "publish", "--args", json.dumps({"folder": result.as_posix()})],
    ):
        subprocess.run(
            [find_dbt(), *command, "--profiles-dir", ".", "--vars", variables],
            cwd=dbt_folder, env=environment, check=True,
        )


def undecided_moves(work: Path) -> list[dict[str, object]]:
    """List NAV jumps above 20% that need a person's decision.

    A jump in the last few days is left out, because it can still turn out to be a clear
    split. Its fund stays out of the comparisons in the meantime.
    """
    with duckdb.connect(str(work / "mf_analytics.duckdb"), read_only=True) as connection:
        rows = connection.execute(
            "SELECT scheme_code, scheme_name, CAST(nav_date AS VARCHAR), "
            "ROUND(nav_before, 4), ROUND(nav_after, 4) FROM intermediate.int_nav_breaks "
            "WHERE action = 'needs_review' AND held_new_level <> 'too early' "
            "ORDER BY nav_date, scheme_code"
        ).fetchall()
    keys = ("scheme_code", "scheme_name", "date", "nav_before", "nav_after")
    return [dict(zip(keys, row, strict=True)) for row in rows]


def review_text(moves: list[dict[str, object]]) -> str:
    """Write the request for a person's decisions, as Markdown.

    Args:
        moves: Result of `undecided_moves`, with at least one move.
    """
    rows = "\n".join(
        f"| `{move['scheme_code']}_{str(move['date']).replace('-', '')}` "
        f"| {str(move['scheme_name']).replace('|', '/')} | {move['date']} "
        f"| {move['nav_before']} | {move['nav_after']} |"
        for move in moves
    )
    return (
        "These NAVs moved by more than 20% in one day, and no rule explains them. "
        "The funds stay out of the comparisons until someone decides.\n\n"
        "| row_id | Fund | Date | NAV before | NAV after |\n|---|---|---|---|---|\n"
        f"{rows}\n\n"
        f"Add one row for each to `{DECISIONS_FILE}`. The decision is `split`, `real`, "
        "`bad_tick` or `exclude`. Close this issue after the change is on the main branch.\n"
    )


def save(work: Path, result: Path, facts: dict[str, object], saved: Path) -> None:
    """Replace the saved run with this one, only after everything has worked.

    Args:
        work: Folder with the raw files.
        result: Folder with dbt's tables.
        facts: Facts about the run, saved as JSON.
        saved: Gets the result.
    """
    shutil.rmtree(result / "processed")  # The full NAV table is large, and dbt can rebuild it.
    (result / "raw").mkdir()
    for path in (work / "raw").glob("*_daily.parquet"):
        shutil.copy2(path, result / "raw")
    # Only this run's files count. Yahoo and the current list hold everything they need.
    for name in (CURRENT, FUNDS, BENCHMARK):
        for path in sorted((result / "raw").glob(f"{name}_*.parquet"))[:-1]:
            path.unlink()
    (result / RUN_FILE).write_text(json.dumps(facts, indent=2, ensure_ascii=False), "utf-8")
    if facts.get("undecided_moves"):
        text = review_text(facts["undecided_moves"])
        (result / REVIEW_FILE).write_text(text, "utf-8")
    old = saved.with_name("saved_old")
    if old.exists():
        shutil.rmtree(old)
    if saved.exists():
        saved.rename(old)
    result.rename(saved)


def run(
    folder: Path = DAILY_FOLDER,
    data: Path = DATA,
    sources: Sources = INTERNET,
    now: datetime | None = None,
    build: Callable[[Path, Path], None] = run_dbt,
) -> dict[str, object]:
    """Do one daily load.

    Args:
        folder: Holds `work` and `saved`.
        data: The project's data folder. Only read.
        sources: Where to download from.
        now: Time of the run. Default: now, in India.
        build: Builds the tables from the work folder.

    Returns:
        Facts about the run.
    """
    work, saved, result = folder / "work", folder / "saved", folder / "result"
    prepare(data, saved, work)
    if result.exists():
        shutil.rmtree(result)
    facts = add_new_days(work, sources, now or datetime.now(INDIA))
    build(work, result)
    facts["undecided_moves"] = undecided_moves(work)
    save(work, result, facts, saved)
    return facts


def main() -> int:
    """Run the daily load. Returns 0 only when the result was saved."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
    try:
        facts = run()
    except DataCheckError as error:
        logger.error("Nothing was saved. %s", error)
        return 1
    except subprocess.CalledProcessError as error:
        logger.error("Nothing was saved. This dbt command failed: %s", error.cmd[1])
        return 1
    logger.info("Saved: %s", json.dumps(facts, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
