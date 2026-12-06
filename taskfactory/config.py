"""Repository profile + run configuration."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

FACTORY_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Profile:
    name: str
    org: str
    url: str
    license: str
    language: str
    base_ref: str
    base_commit: str
    upstream_ref: str
    source_dirs: list[str]
    test_dir: str
    docs_dirs: list[str]
    changelog: str
    base_image: str
    workdir: str
    system_packages: list[str]
    install_cmd: str
    test_runner: str
    test_cmd: str
    cpus: int
    memory_mb: int
    storage_mb: int
    archetypes: list[str]
    n_tasks: int
    n_candidates: int
    path: Path = field(default=Path())

    @property
    def short_commit(self) -> str:
        return self.base_commit[:12]

    @classmethod
    def load(cls, path: Path) -> "Profile":
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        r, e, g = data["repo"], data["environment"], data["generation"]
        commit = r["base_commit"]
        if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
            raise ValueError(f"base_commit must be a full 40-char hex SHA, got {commit!r}")
        return cls(
            name=r["name"], org=r["org"], url=r["url"], license=r["license"],
            language=r["language"], base_ref=r["base_ref"], base_commit=commit,
            upstream_ref=r.get("upstream_ref", "main"), source_dirs=r["source_dirs"],
            test_dir=r["test_dir"], docs_dirs=r.get("docs_dirs", []),
            changelog=r.get("changelog", ""), base_image=e["base_image"],
            workdir=e["workdir"], system_packages=e.get("system_packages", []),
            install_cmd=e["install_cmd"],
            test_runner=e["test_runner"], test_cmd=e["test_cmd"], cpus=e.get("cpus", 2),
            memory_mb=e.get("memory_mb", 2048), storage_mb=e.get("storage_mb", 4096),
            archetypes=g["archetypes"], n_tasks=g.get("n_tasks", 5),
            n_candidates=g.get("n_candidates", 12), path=Path(path).resolve(),
        )


@dataclass
class RunConfig:
    profile: Profile
    run_dir: Path                     # runs/<run-id>/  (all intermediate state + logs)
    out_dir: Path                     # tasks/          (final Harbor task packages)
    workspace: Path                   # clones + per-candidate working copies
    model_ideate: str = "opus"
    model_build: str = "sonnet"
    model_review: str = "sonnet"
    max_repairs: int = 2
    parallel: int = 3
    budget_usd_per_call: float = 6.0
    mutants_per_task: int = 30

    @property
    def base_clone(self) -> Path:
        return self.workspace / f"{self.profile.name}-base"

    @property
    def candidates_dir(self) -> Path:
        return self.run_dir / "candidates"
