"""taskfactory command line.

  taskfactory doctor                      check prerequisites (docker, harbor, claude, git)
  taskfactory run      [--run-id ID]      full pipeline: prepare, ideate, build+validate, package, harbor, report
  taskfactory replay   --run-id ID        re-validate + re-package + Harbor from stored artifacts (no model calls)
  taskfactory harbor   [--tasks DIR]      run the official nop/oracle matrix on existing task packages
  taskfactory report   --run-id ID        rebuild the HTML/Markdown report
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from .config import FACTORY_ROOT, Profile, RunConfig
from .util import log, read_json, run, setup_logging, write_json


def _cfg(args) -> RunConfig:
    profile = Profile.load(Path(args.profile))
    run_id = args.run_id or time.strftime("%Y%m%d-%H%M%S")
    run_dir = Path(args.runs_dir).resolve() / run_id
    return RunConfig(
        profile=profile, run_dir=run_dir, out_dir=Path(args.out).resolve(),
        workspace=Path(args.workspace).resolve(), model_ideate=args.model_ideate,
        model_build=args.model_build, model_review=args.model_review,
        max_repairs=args.max_repairs, parallel=args.parallel, mutants_per_task=args.mutants,
        budget_usd_per_call=args.budget_per_call,
    )


def cmd_doctor(args) -> int:
    ok = True
    checks = [
        ("git", ["git", "--version"]),
        ("docker", ["docker", "info", "--format", "{{.ServerVersion}}"]),
        ("claude", [shutil.which("claude") or shutil.which("claude.cmd") or "claude", "--version"]),
    ]
    for name, cmd in checks:
        try:
            out = run(cmd, check=False, timeout=60)
            good = out.returncode == 0
            print(f"  {'OK ' if good else 'BAD'} {name}: {out.stdout.strip().splitlines()[0] if out.stdout.strip() else ''}")
            ok &= good
        except Exception as exc:  # noqa: BLE001
            print(f"  BAD {name}: {exc}")
            ok = False
    from .harbor_run import harbor_version
    hv = harbor_version()
    good = "0.25" in hv
    print(f"  {'OK ' if good else 'BAD'} harbor: {hv} (need 0.25.x)")
    return 0 if ok and good else 1


def cmd_run(args) -> int:
    from .llm import ClaudeCodeBackend
    from .pipeline import generate, harbor_validate, prepare
    from .report import build_report

    cfg = _cfg(args)
    setup_logging(cfg.run_dir / "factory.log", args.verbose)
    log.info("run %s -> %s", cfg.run_dir.name, cfg.out_dir)
    write_json(cfg.run_dir / "run_config.json", {k: str(v) for k, v in vars(args).items()})
    ctx = prepare(cfg)
    llm = ClaudeCodeBackend(cfg.run_dir / "llm", cfg.budget_usd_per_call)
    results = generate(cfg, llm, ctx)
    if not args.skip_harbor:
        results = harbor_validate(cfg, results)
    report = build_report(cfg, results, llm.total_cost)
    log.info("report: %s", report)
    return 0 if sum(r.get("accepted", False) for r in results) >= cfg.profile.n_tasks else 2


def cmd_replay(args) -> int:
    from .pipeline import harbor_validate, prepare, process_candidate
    from .report import build_report

    cfg = _cfg(args)
    setup_logging(cfg.run_dir / "replay.log", args.verbose)
    ctx = prepare(cfg)
    previous = read_json(cfg.run_dir / "results.json", []) or []
    ids = [r["id"] for r in previous if r.get("accepted")] or [p.name for p in cfg.candidates_dir.iterdir()]
    sel = read_json(cfg.run_dir / "ideation" / "selection.json", {}) or {}
    cands = {c["id"]: c for c in sel.get("selected", []) + sel.get("backups", [])}
    results = [process_candidate(cfg, None, cands.get(i, {"id": i}), ctx, replay=True) for i in ids]
    if not args.skip_harbor:
        results = harbor_validate(cfg, results)
    print(build_report(cfg, results))
    return 0


def cmd_harbor(args) -> int:
    from .harbor_run import run_matrix

    setup_logging(None, args.verbose)
    tasks_dir = Path(args.tasks).resolve()
    out = Path(args.runs_dir).resolve() / f"harbor-{time.strftime('%Y%m%d-%H%M%S')}"
    all_ok = True
    for task in sorted(p for p in tasks_dir.iterdir() if (p / "task.toml").exists()):
        res = run_matrix(task, out / task.name)
        all_ok &= all(r["ok"] for r in res.values())
    print(f"results in {out}")
    return 0 if all_ok else 1


def cmd_report(args) -> int:
    from .report import build_report

    cfg = _cfg(args)
    print(build_report(cfg, read_json(cfg.run_dir / "results.json", []) or []))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="taskfactory", description="Automated Harbor task factory (Innodata Track 1)")
    ap.add_argument("--profile", default=str(FACTORY_ROOT / "profiles" / "click.toml"))
    ap.add_argument("--runs-dir", default=str(FACTORY_ROOT / "runs"))
    ap.add_argument("--out", default=str(FACTORY_ROOT / "tasks"))
    ap.add_argument("--workspace", default=str(FACTORY_ROOT / ".work"))
    ap.add_argument("--run-id")
    ap.add_argument("--model-ideate", default="opus")
    ap.add_argument("--model-build", default="sonnet")
    ap.add_argument("--model-review", default="sonnet")
    ap.add_argument("--max-repairs", type=int, default=2)
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--mutants", type=int, default=30)
    ap.add_argument("--budget-per-call", type=float, default=6.0)
    ap.add_argument("--skip-harbor", action="store_true")
    ap.add_argument("--tasks", default=str(FACTORY_ROOT / "tasks"))
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("command", choices=["doctor", "run", "replay", "harbor", "report"])
    args = ap.parse_args(argv)
    return {"doctor": cmd_doctor, "run": cmd_run, "replay": cmd_replay,
            "harbor": cmd_harbor, "report": cmd_report}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
