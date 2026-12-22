"""Open every Streamlit page without a database, and test the database switch."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy
from sqlalchemy.engine import Engine
from streamlit.testing.v1 import AppTest

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "streamlit"
PAGES = [APP_DIR / "app.py", *sorted((APP_DIR / "pages").glob("*.py"))]
PAGE_TIMEOUT_SECONDS = 60
EXPECTED_PAGES = 7

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from utils import db  # noqa: E402


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Start each test with no secrets, no switch and empty caches."""
    monkeypatch.delenv(db.USE_DATABASE_KEY, raising=False)
    monkeypatch.setattr(db, "_secrets_top_level_keys", lambda: None)
    st.cache_data.clear()
    st.cache_resource.clear()
    yield
    st.cache_data.clear()
    st.cache_resource.clear()


@pytest.fixture
def connections(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record every database connection attempt, and refuse it."""
    attempts: list[str] = []

    def refuse(self: Engine, *args: object, **kwargs: object) -> None:
        attempts.append(str(self.url))
        raise sqlalchemy.exc.OperationalError("SELECT 1", {}, Exception("refused by test"))

    monkeypatch.setattr(Engine, "connect", refuse)
    return attempts


def test_all_pages_are_covered() -> None:
    assert len(PAGES) == EXPECTED_PAGES


@pytest.mark.parametrize("page", PAGES, ids=lambda path: path.stem)
def test_page_loads_without_database(page: Path, connections: list[str]) -> None:
    app = AppTest.from_file(str(page), default_timeout=PAGE_TIMEOUT_SECONDS).run()
    assert not app.exception
    assert not app.error
    assert app.markdown, "the page rendered no content"
    assert connections == []


def test_home_falls_back_when_database_is_down(
    monkeypatch: pytest.MonkeyPatch, connections: list[str]
) -> None:
    monkeypatch.setenv(db.USE_DATABASE_KEY, "true")
    app = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=PAGE_TIMEOUT_SECONDS).run()
    assert not app.exception
    assert not app.error
    assert app.metric
    assert connections, "the switch is on, so the app should have tried the database"


@pytest.mark.parametrize(
    ("value", "enabled"),
    [(None, False), ("", False), ("false", False), ("true", True), ("TRUE", True), ("1", True)],
)
def test_environment_switch(
    monkeypatch: pytest.MonkeyPatch, value: str | None, enabled: bool
) -> None:
    if value is not None:
        monkeypatch.setenv(db.USE_DATABASE_KEY, value)
    assert db.database_enabled() is enabled


def test_secrets_win_over_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(db.USE_DATABASE_KEY, "true")
    monkeypatch.setattr(db, "_secrets_top_level_keys", lambda: [db.USE_DATABASE_KEY])
    monkeypatch.setattr(db.st, "secrets", {db.USE_DATABASE_KEY: False})
    assert db.database_enabled() is False


def test_database_secrets_alone_do_not_enable_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "_secrets_top_level_keys", lambda: ["database"])
    assert db.database_enabled() is False
    assert db.using_snapshot() is True


def test_charts_do_not_load_trend_or_database_code() -> None:
    code = (
        "import sys; sys.path[:0] = [r'%s', r'%s']; import utils.charts; "
        "print([m for m in ('scripts.ml.nav_trend', 'psycopg2', 'prophet') if m in sys.modules])"
    ) % (PROJECT_ROOT, APP_DIR)
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"
