"""pytest plugin: write one JSON record per test node id.

Loaded with ``-p tf_report`` (its directory must be on PYTHONPATH).
Output path comes from the ``TF_REPORT`` environment variable.

Outcome per node id is the worst of its phases (setup/call/teardown):
error > failed > passed > skipped.  Collection errors are recorded under
``__collection__::<path>`` so a broken import can never look like a pass.
"""

from __future__ import annotations

import json
import os

_RANK = {"skipped": 0, "passed": 1, "failed": 2, "error": 3}
_results: dict[str, str] = {}


def _merge(nodeid: str, outcome: str) -> None:
    prev = _results.get(nodeid)
    if prev is None or _RANK[outcome] > _RANK[prev]:
        _results[nodeid] = outcome


def pytest_runtest_logreport(report):  # noqa: D401 - pytest hook
    if report.when == "call":
        if report.passed:
            outcome = "passed"
        elif report.skipped:
            # xfail counts as skipped (not a pass, not a failure)
            outcome = "skipped"
        else:
            outcome = "failed"
    else:  # setup / teardown
        if report.failed:
            outcome = "error"
        elif report.skipped:
            outcome = "skipped"
        else:
            return
    _merge(report.nodeid, outcome)


def pytest_collectreport(report):
    if report.failed:
        _merge(f"__collection__::{report.nodeid or '<root>'}", "error")


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("TF_REPORT")
    if not path:
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(
            {"exitstatus": int(exitstatus), "tests": dict(sorted(_results.items()))},
            fh,
            indent=1,
        )
