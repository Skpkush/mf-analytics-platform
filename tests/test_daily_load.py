"""Check the daily load with made-up downloads: reruns, corrections, bad data and failures."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from scripts.etl import daily_load
from scripts.etl.daily_load import INDIA, DataCheckError, Sources
from scripts.ingestion.raw_files import load_nav_history

COLUMNS = ["scheme_code", "date", "nav"]
CODES = [str(100_000 + n) for n in range(20)]
PROJECT_DAYS = pd.bdate_range("2026-12-01", "2026-12-24")
MONDAY = pd.Timestamp("2026-12-28")
TUESDAY = pd.Timestamp("2026-12-29")
TUESDAY_MORNING = datetime(2026, 12, 29, 9, 15, tzinfo=INDIA)
WEDNESDAY_MORNING = datetime(2026, 12, 30, 9, 15, tzinfo=INDIA)


def _navs(days: pd.DatetimeIndex, codes: list[str] = CODES, nav: float = 10.0) -> pd.DataFrame:
    rows = pd.MultiIndex.from_product([codes, days], names=["scheme_code", "date"])
    return rows.to_frame(index=False).assign(nav=nav)


def _list(codes: list[str] = CODES) -> pd.DataFrame:
    return pd.DataFrame({"scheme_code": codes, "scheme_name": [f"Fund {c}" for c in codes]})


def _prices(ticker: str, days: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame({"ticker": ticker, "date": days.tz_localize(INDIA), "close": 100.0})


class Web:
    """Stands in for AMFI and Yahoo."""

    def __init__(self) -> None:
        self.days = PROJECT_DAYS.append(pd.DatetimeIndex([MONDAY]))
        self.navs = _navs(self.days)
        self.schemes: pd.DataFrame | None = _list()

    def add_day(self, day: pd.Timestamp) -> None:
        """Publish one more normal day."""
        days = pd.DatetimeIndex([day])
        self.days = self.days.append(days)
        self.navs = pd.concat([self.navs, _navs(days)], ignore_index=True)

    def sources(self) -> Sources:
        def history(start: datetime, end: datetime, names: dict[str, str]) -> pd.DataFrame:
            return self.navs[self.navs["date"].between(start, end)]

        def yahoo(name: str, today: datetime) -> pd.DataFrame:
            return _prices("^NSEI" if name == daily_load.BENCHMARK else "ETF.NS", self.days)

        return Sources(lambda names: self.schemes, history, yahoo)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """Make a small copy of the project's data folder."""
    folder = tmp_path / "data"
    for name in ("raw", "processed", "snapshots"):
        (folder / name).mkdir(parents=True)
    raw = folder / "raw"
    _navs(PROJECT_DAYS).to_parquet(raw / "amfi_nav_history_20261228.parquet", index=False)
    _list().to_parquet(raw / "amfi_nav_current_20261228.parquet", index=False)
    _prices("ETF.NS", PROJECT_DAYS).to_parquet(raw / "yahoo_funds_20261228.parquet")
    _prices("^NSEI", PROJECT_DAYS).to_parquet(raw / "yahoo_benchmark_20261228.parquet")
    pd.DataFrame({"scheme_code": CODES}).to_parquet(folder / "snapshots" / daily_load.SNAPSHOT)
    return folder


def _fake_build(work: Path, result: Path) -> None:
    """Make the files that dbt would make."""
    for name in ("marts", "processed", "snapshots"):
        (result / name).mkdir(parents=True)
    pd.DataFrame({"scheme_code": [*CODES, "new"]}).to_parquet(
        result / "snapshots" / daily_load.SNAPSHOT
    )
    with duckdb.connect(str(work / "mf_analytics.duckdb")) as connection:
        connection.execute("CREATE SCHEMA intermediate")
        connection.execute(
            "CREATE TABLE intermediate.int_nav_breaks AS SELECT * FROM (VALUES "
            "('1', 'Old jump', DATE '2026-12-10', 10e0, 5e0, 'needs_review', 'yes'), "
            "('2', 'Fresh jump', DATE '2026-12-24', 10e0, 1e0, 'needs_review', 'too early'), "
            "('3', 'Clear split', DATE '2026-12-10', 10e0, 1e0, 'split_auto', 'yes')"
            ") AS rows (scheme_code, scheme_name, nav_date, nav_before, nav_after, action, "
            "held_new_level)"
        )


def _run(data: Path, web: Web, now: datetime = TUESDAY_MORNING) -> dict[str, object]:
    return daily_load.run(data.parent / "daily", data, web.sources(), now, _fake_build)


def _stored(data: Path) -> pd.DataFrame:
    return load_nav_history(data.parent / "daily" / "work" / "raw", COLUMNS)


def _contents(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*") if path.is_file()
    }


def test_a_new_day_is_added_once(data: Path) -> None:
    """A second run on the same day adds nothing, and leaves the same NAVs."""
    before = _contents(data)
    web = Web()
    first = _run(data, web)
    assert first["rows_added"] == len(CODES)
    assert first["as_of"] == "2026-12-28"
    stored = _stored(data)
    assert not stored.duplicated(["scheme_code", "date"]).any()

    again = _run(data, web)
    assert again["rows_added"] == 0
    assert again["rows_added_since_project_files"] == len(CODES)
    order = ["scheme_code", "date"]
    pd.testing.assert_frame_equal(
        _stored(data).sort_values(order, ignore_index=True),
        stored.sort_values(order, ignore_index=True),
    )
    assert _contents(data) == before, "the project's own files must not change"


def test_next_day_continues_from_the_saved_run(data: Path) -> None:
    """Days add up in one file of each kind, and a corrected NAV replaces the old one."""
    web = Web()
    _run(data, web)
    web.add_day(TUESDAY)
    corrected = (web.navs["scheme_code"] == CODES[0]) & (web.navs["date"] == MONDAY)
    web.navs.loc[corrected, "nav"] = 12.5

    facts = _run(data, web, WEDNESDAY_MORNING)
    assert facts["rows_added"] == len(CODES) + 1
    stored = _stored(data).set_index(["scheme_code", "date"])["nav"]
    assert stored.index.is_unique
    assert stored[CODES[0], MONDAY] == 12.5
    assert len(stored) == len(CODES) * (len(PROJECT_DAYS) + 2)
    saved = sorted(path.name for path in (data.parent / "daily/saved/raw").iterdir())
    assert saved == [
        "amfi_nav_current_20261230_daily.parquet", "amfi_nav_history_20261230_daily.parquet",
        "yahoo_benchmark_20261230_daily.parquet", "yahoo_funds_20261230_daily.parquet",
    ]


def test_the_category_history_is_carried_on(data: Path) -> None:
    """The next run starts from the saved category history, not from the project's."""
    _run(data, Web())
    daily_load.prepare(data, data.parent / "daily/saved", data.parent / "daily/work")
    snapshot = pd.read_parquet(data.parent / "daily/work/snapshots" / daily_load.SNAPSHOT)
    assert "new" in set(snapshot["scheme_code"])


def test_a_newer_project_file_replaces_the_saved_days(data: Path) -> None:
    """After a manual refresh, an old daily file must not win over the newer NAVs."""
    _run(data, Web())
    days = pd.DatetimeIndex([MONDAY])
    _navs(days, nav=11.0).to_parquet(data / "raw/amfi_nav_history_20270102.parquet", index=False)
    daily_load.prepare(data, data.parent / "daily/saved", data.parent / "daily/work")
    stored = _stored(data)
    assert set(stored.loc[stored["date"] == MONDAY, "nav"]) == {11.0}


def test_only_settled_jumps_ask_for_a_decision(data: Path) -> None:
    """Clear splits are handled by rule, and a fresh jump may still become one."""
    names = [move["scheme_name"] for move in _run(data, Web())["undecided_moves"]]
    assert names == ["Old jump"]
    text = (data.parent / "daily/saved" / daily_load.REVIEW_FILE).read_text("utf-8")
    assert "| `1_20261210` | Old jump | 2026-12-10 | 10.0 | 5.0 |" in text
    assert "Fresh jump" not in text
    assert (daily_load.PROJECT_ROOT / daily_load.DECISIONS_FILE).exists()


def _half_the_navs(web: Web) -> None:
    web.navs = web.navs[(web.navs["date"] < TUESDAY) | web.navs["scheme_code"].isin(CODES[:10])]


def _no_new_navs(web: Web) -> None:
    web.navs = web.navs[web.navs["date"] < TUESDAY]


def _short_list(web: Web) -> None:
    web.schemes = _list(CODES[:15])


def _repeated_scheme(web: Web) -> None:
    web.schemes = _list([*CODES, CODES[0]])


def _no_list(web: Web) -> None:
    web.schemes = None


def _old_index(web: Web) -> None:
    web.days = web.days[web.days < "2026-12-21"]


@pytest.mark.parametrize(("spoil", "message"), [
    (_half_the_navs, "a normal day has 20"),
    (_no_new_navs, "has 0 NAVs"),
    (_short_list, "the last one had 20"),
    (_repeated_scheme, "same scheme twice"),
    (_no_list, "could not be downloaded"),
    (_old_index, "price is old"),
])
def test_bad_data_changes_nothing(data: Path, spoil: object, message: str) -> None:
    """The last good result stays, byte for byte."""
    _run(data, Web())
    saved = data.parent / "daily" / "saved"
    before = _contents(saved)
    web = Web()
    web.add_day(TUESDAY)
    spoil(web)
    with pytest.raises(DataCheckError, match=message):
        _run(data, web, WEDNESDAY_MORNING)
    assert _contents(saved) == before


def test_a_failed_build_changes_nothing(data: Path) -> None:
    """Nothing is saved when a dbt test fails."""
    _run(data, Web())
    saved = data.parent / "daily" / "saved"
    before = _contents(saved)

    def fail(work: Path, result: Path) -> None:
        raise RuntimeError("a dbt test failed")

    with pytest.raises(RuntimeError):
        daily_load.run(data.parent / "daily", data, Web().sources(), WEDNESDAY_MORNING, fail)
    assert _contents(saved) == before


def test_a_missing_ticker_is_reported(data: Path) -> None:
    """Its old prices stay, and the run names it."""
    both = pd.concat([_prices("ETF.NS", PROJECT_DAYS), _prices("GONE.NS", PROJECT_DAYS)])
    both.to_parquet(data / "raw/yahoo_funds_20261228.parquet")
    assert _run(data, Web())["tickers_yahoo_did_not_send"] == ["GONE.NS"]
    saved = pd.read_parquet(data.parent / "daily/saved/raw/yahoo_funds_20261229_daily.parquet")
    assert (saved["ticker"] == "GONE.NS").sum() == len(PROJECT_DAYS)


def test_a_market_holiday_is_not_an_error(data: Path) -> None:
    """On a holiday a few liquid funds have NAVs, but the Nifty 50 has no price."""
    web = Web()
    web.days = PROJECT_DAYS
    web.navs = pd.concat([_navs(PROJECT_DAYS), _navs(pd.DatetimeIndex([MONDAY]), CODES[:2])])
    facts = _run(data, web)
    assert (facts["as_of"], facts["rows_added"]) == ("2026-12-24", 2)
