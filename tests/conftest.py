"""
pytest configuration — adds scripts/transformation to sys.path so
test files can import data_quality, clean_nav, and clean_transactions
without installing them as packages. It also makes skipped tests fail on GitHub.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts" / "transformation"))

FAIL_ON_SKIP = "FAIL_ON_SKIP"


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Fail the run if a test was skipped and FAIL_ON_SKIP is set, as it is on GitHub.

    Some tests skip themselves when dbt is missing. That helps on a new PC, but on GitHub
    it would hide a broken setup.
    """
    if not os.environ.get(FAIL_ON_SKIP) or exitstatus != pytest.ExitCode.OK:
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    skipped = reporter.stats.get("skipped", []) if reporter else []
    if skipped:
        reporter.write_line(f"\n{len(skipped)} skipped, which counts as a failure here:")
        for report in skipped:
            reporter.write_line(f"  {report.nodeid}")
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
