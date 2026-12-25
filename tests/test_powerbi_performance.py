"""Check the Power BI timings, and the document and download that rely on them."""

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from scripts.analysis import powerbi_performance as performance

DOCUMENT = performance.TIMINGS_FILE.parent / "performance.md"
REPORT_FILE = performance.PROJECT_ROOT / "powerbi" / "mf_analytics_dashboard.pbix"


@pytest.fixture(scope="module")
def timings() -> pd.DataFrame:
    return pd.read_csv(performance.TIMINGS_FILE, encoding=performance.ENCODING)


def _event(name: str, start: float, end: float, **extra: Any) -> dict[str, Any]:
    base = pd.Timestamp("2026-01-01T00:00:00Z")
    times = {
        key: (base + pd.Timedelta(seconds=value)).isoformat()
        for key, value in {"start": start, "end": end}.items()
    }
    return {"name": name, "id": f"{name}-{start}", **times, **extra}


def _action(label: str, start: float) -> dict[str, Any]:
    return _event("User Action", start, start, metrics={"sourceLabel": f"UserAction_{label}"})


def _visual(title: str, start: float, end: float) -> dict[str, Any]:
    details = {"visualTitle": title, "visualId": title, "visualType": "card"}
    return _event("Visual Container Lifecycle", start, end, id=f"{title}-{start}", metrics=details)


def test_recording_is_split_by_page_and_load() -> None:
    events = [
        _action("StartedMonitoring", 0),
        _action("Refresh", 1),
        _visual("A", 1.1, 1.5),
        _event("Query", 1.1, 1.4, id="query", parentId="A-1.1"),
        _event("Execute DAX Query", 1.2, 1.3, parentId="query"),
        _action("ChangePage", 5),
        _visual("B", 5.5, 7),
        _action("Refresh", 10),
        _visual("B", 10, 10.2),
    ]
    rows = performance.read_recording(events, ["One", "Two"])

    assert rows[["page", "load", "run"]].values.tolist() == [
        ["One", "refresh", 1],
        ["Two", "first load", 1],
        ["Two", "refresh", 1],
    ]
    assert rows["visual_ms"].tolist() == [400, 1500, 200]
    assert rows["finished_ms"].tolist() == [500, 2000, 200]
    assert rows["dax_ms"].tolist() == [100, 0, 0]

    with pytest.raises(ValueError, match="2 pages"):
        performance.read_recording(events, ["One"])


def test_every_page_was_refreshed_three_times(timings: pd.DataFrame) -> None:
    refreshes = timings[timings["load"] == performance.REFRESH]
    runs = refreshes.groupby(["report", "page"])["run"].nunique()
    assert set(runs) == {3}
    assert runs.groupby("report").size().to_dict() == {"new": 9, "old": 4}


def test_new_report_visuals_meet_the_target(timings: pd.DataFrame) -> None:
    new = performance.visual_times(timings).query("report == 'new'")
    assert new["visual_ms"].max() < performance.TARGET_MS


def test_document_matches_the_timings(timings: pd.DataFrame) -> None:
    document = DOCUMENT.read_text(encoding="utf-8")
    slowest = performance.summarise(timings).query("load == 'refresh'")
    for report in ("old", "new"):
        assert performance.markdown_table(timings, report) in document
    worst = slowest.groupby("report")["visual_ms"].max() / 1000
    assert (
        f"| Slowest visual on refresh | {worst['old']:.2f} s | {worst['new']:.2f} s |" in document
    )


def test_download_named_in_the_readme_exists() -> None:
    readme = (performance.PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert f"(powerbi/{REPORT_FILE.name})" in readme
    assert "dashboard_p4.pbix" not in readme
    assert REPORT_FILE.exists()
