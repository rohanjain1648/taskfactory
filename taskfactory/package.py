"""Stage 5 - write a Harbor 0.25.x task package.

<task>/
  instruction.md            the only file the evaluated agent sees
  task.toml                 metadata incl. repo, base_commit (40 chars), license, evidence
  environment/Dockerfile    builds the repo at base_commit
  solution/solve.sh         applies solution/solution.patch
  solution/solution.patch   reference implementation (no test files)
  tests/test.sh             verifier entry point -> /logs/verifier/reward.txt
  tests/fail_to_pass.json   feature tests (SWE-bench style)
  tests/pass_to_pass.json   regression tests (SWE-bench style)
  tests/feature_tests/...   the hidden feature test file(s), repo-relative
  tests/harness/            tf_report.py (pytest plugin) + grade.py (reward rules)
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import __version__
from .build import BuildArtifacts
from .config import RunConfig
from .docker_env import write_environment_dir
from .util import TEMPLATES, render, toml_value, write_json, write_text


def task_name(cfg: RunConfig, cid: str) -> str:
    return f"{cfg.profile.name}-{cid}"


def write_package(
    cfg: RunConfig,
    art: BuildArtifacts,
    dest: Path,
    f2p: list[str],
    p2p: list[str],
    evidence: dict | None = None,
) -> Path:
    p = cfg.profile
    name = task_name(cfg, art.cid)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    write_text(dest / "instruction.md", art.instruction.strip() + "\n")
    write_environment_dir(p, dest / "environment")

    write_text(dest / "solution" / "solution.patch", art.solution_patch)
    write_text(dest / "solution" / "solve.sh",
               render("solve.sh.tmpl", task_name=name, workdir=p.workdir), executable=True)

    tests = dest / "tests"
    write_text(tests / "test.sh", render(
        "test.sh.tmpl", task_name=name, workdir=p.workdir, base_commit=p.base_commit,
        test_dir=p.test_dir, test_runner=p.test_runner, test_cmd=p.test_cmd,
    ), executable=True)
    write_json(tests / "fail_to_pass.json", sorted(f2p))
    write_json(tests / "pass_to_pass.json", sorted(p2p))
    test_prefix = p.test_dir.rstrip("/") + "/"
    for rel, content in art.feature_tests.items():
        inner = rel[len(test_prefix):] if rel.startswith(test_prefix) else rel
        write_text(tests / "feature_tests" / inner, content)
    for helper in ("tf_report.py", "grade.py"):
        write_text(tests / "harness" / helper, (TEMPLATES / helper).read_text(encoding="utf-8"))

    write_text(dest / "task.toml", _task_toml(cfg, art, name, f2p, p2p, evidence or {}))
    return dest


def _task_toml(cfg: RunConfig, art: BuildArtifacts, name: str, f2p: list[str], p2p: list[str], ev: dict) -> str:
    p = cfg.profile
    meta = art.meta or {}
    title = meta.get("title") or art.cid
    keywords = [p.name, p.language, "feature", meta.get("archetype", "feature")]
    metadata = {
        "task_type": "feature-development",
        "title": title,
        "archetype": meta.get("archetype", ""),
        "difficulty": meta.get("difficulty", "medium"),
        "category": "software-engineering",
        "repo": f"{p.org}/{p.name}",
        "repo_url": p.url.removesuffix(".git"),
        "base_ref": p.base_ref,
        "base_commit": p.base_commit,
        "license": p.license,
        "language": p.language,
        "test_runner": p.test_runner,
        "fail_to_pass_count": len(f2p),
        "pass_to_pass_count": len(p2p),
        "generator": f"taskfactory {__version__}",
        "generator_models": [cfg.model_ideate, cfg.model_build, cfg.model_review],
    }
    for k, v in ev.items():
        if isinstance(v, (str, int, float, bool)):
            metadata[f"validation_{k}"] = v

    lines = [
        'schema_version = "1.4"',
        "",
        "[task]",
        f"name = {toml_value('taskfactory/' + name)}",
        'version = "1.0.0"',
        f"description = {toml_value(title)}",
        f"keywords = {toml_value(keywords)}",
        "authors = [{ name = \"taskfactory (automated)\" }]",
        "",
        "[metadata]",
        *(f"{k} = {toml_value(v)}" for k, v in metadata.items()),
        "",
        "[verifier]",
        "timeout_sec = 900.0",
        "",
        "[agent]",
        "timeout_sec = 3600.0",
        "",
        "[environment]",
        "build_timeout_sec = 1200.0",
        f"cpus = {p.cpus}",
        f"memory_mb = {p.memory_mb}",
        f"storage_mb = {p.storage_mb}",
        f"workdir = {toml_value(p.workdir)}",
        "",
    ]
    return "\n".join(lines)
