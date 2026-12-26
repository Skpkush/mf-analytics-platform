"""Check that the notebook runs, has saved results, and says what its results say."""

from __future__ import annotations

import contextlib
import io
import json
import re
from pathlib import Path

import matplotlib
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "01_data_exploration.ipynb"
NUMBER = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")
CELLS = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]


def _source(cell: dict) -> str:
    return "".join(cell["source"])


def _printed(cell: dict) -> str:
    return "".join("".join(o["text"]) for o in cell["outputs"] if o["output_type"] == "stream")


def _wrong_numbers(note: str, printed: str) -> set[str]:
    """Return the numbers in a sentence that the chart's own output doesn't show."""
    return set(NUMBER.findall(note)) - set(NUMBER.findall(printed))


def test_every_cell_has_content_and_ran_in_order() -> None:
    assert all(_source(cell).strip() for cell in CELLS)
    code = [cell for cell in CELLS if cell["cell_type"] == "code"]
    assert [cell["execution_count"] for cell in code] == list(range(1, len(code) + 1))
    kinds = [output["output_type"] for cell in code for output in cell["outputs"]]
    assert "error" not in kinds
    assert not any(o.get("name") == "stderr" for cell in code for o in cell["outputs"])


def test_every_chart_has_a_picture_and_a_true_sentence() -> None:
    charts = [i for i, cell in enumerate(CELLS) if "plt.show()" in _source(cell)]
    assert len(charts) == 6
    for i in charts:
        assert any("image/png" in o.get("data", {}) for o in CELLS[i]["outputs"])
        note = _source(CELLS[i + 1])
        assert note.startswith("**What it shows:** ")
        # Dates and names such as "Nifty 50" are printed too, so every number must match.
        assert _wrong_numbers(note, _printed(CELLS[i])) == set(), note


def test_a_wrong_number_is_caught() -> None:
    assert _wrong_numbers("It gained 63%.", "adjusted +62%") == {"63"}


def test_synthetic_data_is_labelled() -> None:
    for i, cell in enumerate(CELLS):
        if cell["cell_type"] == "code" and "_demo" in _source(cell):
            assert "SYNTHETIC DATA" in _source(cell)
            assert "not real" in _source(CELLS[i - 1])


def test_counts_match_the_project_numbers() -> None:
    numbers = json.loads((ROOT / "docs" / "metrics.json").read_text(encoding="utf-8"))
    text = " ".join(_printed(cell) for cell in CELLS if cell["cell_type"] == "code")
    assert f"Listed: {numbers['universe']['schemes_listed']:,}." in text
    assert f"Can be compared: {numbers['powerbi_report']['funds']:,} " in text


@pytest.mark.filterwarnings("ignore:FigureCanvasAgg is non-interactive")
def test_running_it_again_gives_the_saved_results(monkeypatch: pytest.MonkeyPatch) -> None:
    matplotlib.use("Agg")
    monkeypatch.chdir(NOTEBOOK.parent)
    names: dict[str, object] = {}
    with matplotlib.rc_context():
        for cell in CELLS:
            if cell["cell_type"] == "code":
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    exec(compile(_source(cell), NOTEBOOK.name, "exec"), names)  # noqa: S102
                assert output.getvalue() == _printed(cell)
        names["plt"].close("all")  # type: ignore[attr-defined]
