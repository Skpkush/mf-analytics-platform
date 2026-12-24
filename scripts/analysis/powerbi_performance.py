"""Turn Power BI Performance Analyzer exports into page and visual load times.

In Performance Analyzer, start recording and press Refresh visuals three times on each page.
Export the recording, then pass the file with the page names in the order they were visited:

    python scripts/analysis/powerbi_performance.py add new new_report.json "Summary" "Risk"
    python scripts/analysis/powerbi_performance.py show
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TIMINGS_FILE = PROJECT_ROOT / "docs" / "powerbi" / "performance_timings.csv"
ENCODING = "utf-8-sig"
TARGET_MS = 1000
FIRST_LOAD = "first load"
REFRESH = "refresh"
VISUAL_EVENT = "Visual Container Lifecycle"
DAX_EVENT = "Execute DAX Query"


def _time(event: dict[str, Any], end: str) -> pd.Timestamp:
    return pd.Timestamp(event[end])


def _milliseconds(later: pd.Timestamp, earlier: pd.Timestamp) -> int:
    return round((later - earlier).total_seconds() * 1000)


def read_recording(events: list[dict[str, Any]], pages: list[str]) -> pd.DataFrame:
    """Return one row per visual and load.

    Args:
        events: The events in a Performance Analyzer export.
        pages: Page names in the order they were visited.

    Returns:
        Page, load type, run, visual, its time, its DAX time and when it finished.

    Raises:
        ValueError: If the recording does not hold the same number of pages.
    """
    parents = {event["id"]: event.get("parentId") for event in events}
    dax: dict[str, int] = {}
    for event in events:
        if event["name"] != DAX_EVENT or "end" not in event:
            continue
        top = event["id"]
        while parents.get(top):
            top = parents[top]
        dax[top] = dax.get(top, 0) + _milliseconds(_time(event, "end"), _time(event, "start"))

    loads: list[dict[str, Any]] = []
    page = run = 0
    for event in sorted(
        (e for e in events if e["name"] == "User Action"), key=lambda e: e["start"]
    ):
        action = event["metrics"]["sourceLabel"].removeprefix("UserAction_")
        if action == "ChangePage":
            page, run = page + 1, 0
            loads.append(
                {"start": _time(event, "start"), "page": page, "load": FIRST_LOAD, "run": 1}
            )
        elif action == "Refresh":
            run += 1
            loads.append(
                {"start": _time(event, "start"), "page": page, "load": REFRESH, "run": run}
            )
    if page + 1 != len(pages):
        raise ValueError(f"The recording has {page + 1} pages, but {len(pages)} names were given")

    rows = []
    for event in events:
        if event["name"] != VISUAL_EVENT or "end" not in event:
            continue
        load = next((x for x in reversed(loads) if x["start"] <= _time(event, "start")), None)
        if load is None:
            continue
        rows.append(
            {
                "page": pages[load["page"]],
                "load": load["load"],
                "run": load["run"],
                "visual": event["metrics"]["visualTitle"],
                "visual_id": event["metrics"]["visualId"],
                "visual_type": event["metrics"]["visualType"],
                "visual_ms": _milliseconds(_time(event, "end"), _time(event, "start")),
                "dax_ms": dax.get(event["id"], 0),
                "finished_ms": _milliseconds(_time(event, "end"), load["start"]),
            }
        )
    return pd.DataFrame(rows)


def summarise(timings: pd.DataFrame) -> pd.DataFrame:
    """Return the page time and slowest visual for each report, page and load type.

    A page is ready when its last visual finishes. Refreshes use the middle of their runs.
    """
    keys = ["report", "page", "load"]
    ready = timings.groupby([*keys, "run"], sort=False)["finished_ms"].max()
    result = ready.groupby(keys, sort=False).median().round().astype(int).to_frame("page_ms")
    visuals = visual_times(timings).sort_values("visual_ms", ascending=False)
    slowest = visuals.groupby(keys, sort=False).first()[["visual", "visual_ms", "dax_ms"]]
    return result.join(slowest).reset_index()


def visual_times(timings: pd.DataFrame) -> pd.DataFrame:
    """Return the middle time of each visual for each report, page and load type."""
    keys = ["report", "page", "load", "visual", "visual_id"]
    middle = timings.groupby(keys, sort=False)[["visual_ms", "dax_ms"]].median()
    return middle.round().astype(int).reset_index()


def markdown_table(timings: pd.DataFrame, report: str) -> str:
    """Return one report's page times as a Markdown table, in seconds."""
    summary = summarise(timings).query("report == @report")
    lines = [
        "| Page | First load | Refresh | Slowest visual on refresh | Its time |",
        "|---|---|---|---|---|",
    ]
    for page, rows in summary.groupby("page", sort=False):
        loads = rows.set_index("load")
        first = "Not recorded"
        if FIRST_LOAD in loads.index:
            first = f"{loads.loc[FIRST_LOAD, 'page_ms'] / 1000:.2f} s"
        refresh = loads.loc[REFRESH]
        lines.append(
            f"| {page} | {first} | {refresh['page_ms'] / 1000:.2f} s "
            f"| {refresh['visual']} | {refresh['visual_ms'] / 1000:.2f} s |"
        )
    return "\n".join(lines)


def add_recording(report: str, recording: Path, pages: list[str]) -> pd.DataFrame:
    """Read an export and replace that report's rows in the timings file."""
    data = json.loads(recording.read_text(encoding=ENCODING))
    new = read_recording(data["events"], pages)
    new.insert(0, "report", report)
    if TIMINGS_FILE.exists():
        old = pd.read_csv(TIMINGS_FILE, encoding=ENCODING)
        new = pd.concat([old[old["report"] != report], new], ignore_index=True)
    new.to_csv(TIMINGS_FILE, index=False, encoding=ENCODING)
    return new


def main() -> None:
    """Add a recording, or show the results."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("report")
    add.add_argument("recording", type=Path)
    add.add_argument("pages", nargs="+")
    commands.add_parser("show")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.command == "add":
        timings = add_recording(args.report, args.recording, args.pages)
    else:
        timings = pd.read_csv(TIMINGS_FILE, encoding=ENCODING)
    for report in timings["report"].unique():
        logger.info("\n%s report\n%s", report, markdown_table(timings, report))
    slow = visual_times(timings).query("visual_ms > @TARGET_MS")
    logger.info("\nVisuals over %s ms:\n%s", TARGET_MS, slow.to_string(index=False))


if __name__ == "__main__":
    main()
