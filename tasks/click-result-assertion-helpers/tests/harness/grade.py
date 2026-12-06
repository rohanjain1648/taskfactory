"""Grade a test run against SWE-bench-style fail_to_pass / pass_to_pass lists.

Reward rules (Innodata Track 1 validation matrix):
  * any pass_to_pass (regression) test not passing -> reward 0.0
  * otherwise reward = share of fail_to_pass (feature) tests that pass
    (1.0 when all feature tests pass).
A test that was not run at all (e.g. collection/import error) counts as not passing.

Usage: python grade.py RESULTS_JSON FAIL_TO_PASS_JSON PASS_TO_PASS_JSON REWARD_TXT REPORT_JSON
"""

from __future__ import annotations

import json
import sys


def grade(results: dict[str, str], f2p: list[str], p2p: list[str]) -> dict:
    def ok(nodeid: str) -> bool:
        return results.get(nodeid) == "passed"

    f2p_passed = [t for t in f2p if ok(t)]
    p2p_failed = [t for t in p2p if not ok(t)]
    if p2p_failed:
        reward = 0.0
    elif not f2p:
        reward = 0.0
    else:
        reward = len(f2p_passed) / len(f2p)
    return {
        "reward": round(reward, 6),
        "fail_to_pass": {
            "total": len(f2p),
            "passed": len(f2p_passed),
            "failing": [t for t in f2p if not ok(t)],
        },
        "pass_to_pass": {
            "total": len(p2p),
            "passed": len(p2p) - len(p2p_failed),
            "failing": p2p_failed,
        },
        "collection_errors": sorted(k for k in results if k.startswith("__collection__::")),
    }


def main(argv: list[str]) -> int:
    results_path, f2p_path, p2p_path, reward_path, report_path = argv[1:6]
    try:
        with open(results_path, encoding="utf-8") as fh:
            results = json.load(fh).get("tests", {})
    except (OSError, ValueError):
        results = {}  # pytest crashed before writing results: everything counts as failed
    with open(f2p_path, encoding="utf-8") as fh:
        f2p = json.load(fh)
    with open(p2p_path, encoding="utf-8") as fh:
        p2p = json.load(fh)

    report = grade(results, f2p, p2p)
    with open(reward_path, "w", encoding="utf-8") as fh:
        fh.write(f"{report['reward']}\n")
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    print(
        f"[grade] reward={report['reward']} "
        f"F2P {report['fail_to_pass']['passed']}/{report['fail_to_pass']['total']} "
        f"P2P {report['pass_to_pass']['passed']}/{report['pass_to_pass']['total']}"
    )
    for t in report["fail_to_pass"]["failing"][:20]:
        print(f"[grade]   F2P not passing: {t}")
    for t in report["pass_to_pass"]["failing"][:20]:
        print(f"[grade]   P2P regression: {t}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
