"""Stage 6 - official validation matrix with the real Harbor CLI (0.25.x).

  harbor run -p <task_dir> -a nop    -k 1 -o <out_dir> --no-delete -y   -> expect reward 0.0
  harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y   -> expect reward 1.0
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from .util import log, run, write_json

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def harbor_exe() -> str:
    venv_bin = Path(sys.executable).parent
    for name in ("harbor.exe", "harbor"):
        if (venv_bin / name).exists():
            return str(venv_bin / name)
    found = shutil.which("harbor")
    if not found:
        raise RuntimeError('Harbor CLI not found; pip install "harbor==0.25.*"')
    return found


def harbor_version() -> str:
    return run([harbor_exe(), "--version"], check=False).stdout.strip()


def run_matrix(task_dir: Path, out_root: Path, agents=("nop", "oracle"), timeout: float = 3600) -> dict:
    results = {}
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    for agent in agents:
        out_dir = out_root / agent
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [harbor_exe(), "run", "-p", str(task_dir.resolve()), "-a", agent, "-k", "1",
               "-o", str(out_dir.resolve()), "--no-delete", "-y"]
        t0 = time.time()
        proc = run(cmd, check=False, timeout=timeout, env=env)
        (out_dir / "harbor_cli_output.txt").write_text(proc.stdout, encoding="utf-8")
        trial = _latest_trial_result(out_dir)
        reward = None
        exception = None
        if trial:
            vr = trial.get("verifier_result") or {}
            reward = (vr.get("rewards") or {}).get("reward")
            exception = (trial.get("exception_info") or {}).get("exception_type")
        results[agent] = {
            "reward": reward,
            "expected": EXPECTED[agent],
            "ok": reward == EXPECTED[agent],
            "exception": exception,
            "returncode": proc.returncode,
            "seconds": round(time.time() - t0, 1),
            "trial_dir": str(trial.get("_dir")) if trial else None,
        }
        log.info("[harbor] %s %s -> reward=%s (expected %s)%s", task_dir.name, agent, reward,
                 EXPECTED[agent], f" exception={exception}" if exception else "")
    write_json(out_root / "matrix.json", results)
    return results


def _latest_trial_result(out_dir: Path) -> dict | None:
    """Find the newest trial-level result.json (one that carries verifier_result)."""
    best, best_mtime = None, -1.0
    for path in out_dir.rglob("result.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and "trial_name" in data:
            m = path.stat().st_mtime
            if m > best_mtime:
                data["_dir"] = path.parent
                best, best_mtime = data, m
    return best
