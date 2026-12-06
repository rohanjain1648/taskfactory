"""Stage 3 - build: an agent implements one candidate feature end-to-end.

The agent works in an isolated working copy at the base commit and produces:
  * the reference implementation (library code, docs/changelog),
  * a NEW hidden test file ``tests/test_tf_<slug>.py``,
  * ``.taskfactory/instruction.md`` - the only thing the evaluated AI will see,
  * ``.taskfactory/meta.json``.
Its only shell access is ``python tf_test.py ...`` which runs pytest *inside the task's
Docker image* (Linux, network disabled), so what it sees is what Harbor will see.

Afterwards the factory (not the model) extracts artifacts deterministically from git.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .config import RunConfig
from .llm import ClaudeCodeBackend, LLMResult
from .repo import make_working_copy, normalize_line_endings
from .util import git, read_json, write_json, write_text

# Reset to the base commit by tests/test.sh before grading (anti-tamper), so solutions may not edit them.
PROTECTED_FILES = {"pyproject.toml", "setup.cfg", "tox.ini", "pytest.ini", "conftest.py"}

BUILD_TOOLS = [
    "Read", "Glob", "Grep", "Edit", "Write",
    "Bash(python tf_test.py:*)", "Bash(git diff:*)", "Bash(git status:*)",
]

TF_TEST = '''"""Run pytest inside the task's Docker image (Linux, no network). Usage: python tf_test.py [pytest args]"""
import os, subprocess, sys
IMAGE = {image!r}
HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:] or ["tests"]
cmd = ["docker", "run", "--rm", "--network", "none", "-v", HERE + ":{workdir}", "-w", "{workdir}",
       IMAGE, "python", "-m", "pytest", "-p", "no:cacheprovider", "--color=no", *args]
sys.exit(subprocess.call(cmd))
'''

BUILD_PROMPT = """You are a senior maintainer of {repo}. The current directory is a clean working copy at
release {base_ref} (commit {base_commit}). Implement the feature below as a production-quality change,
and produce a benchmark task package for it.

## Feature: {title}
Archetype: {archetype}
Summary: {summary}
Behaviour rules:
{rules}
Public API: {public_api}
Likely files: {files}
Test plan: {test_plan}

You may refine details (names, messages, edge cases) if the code base suggests a better fit, but keep
the feature's intent, keep it backwards compatible, and keep it small (roughly 30-250 lines of library code).

## Deliverables (all required)
1. IMPLEMENTATION in `{src}` following the project's style (type hints, docstrings). Add a short entry to
   {changelog} under a new "Unreleased" section at the top, and update docs in `docs/` if a page obviously
   covers the touched API. Do NOT modify any existing file under `{test_dir}/`, and do NOT modify
   pyproject.toml, setup.cfg, tox.ini, pytest.ini or a root conftest.py (the grader resets them).
2. HIDDEN TESTS in exactly one NEW file `{test_dir}/{test_file}`:
   - pytest functions (parametrize allowed); 6-15 tests; deterministic; no network, no sleeps, no real TTY;
     use `click.testing.CliRunner` for end-to-end behaviour where relevant.
   - Every test must check behaviour that instruction.md specifies (names, defaults, outputs, error
     messages, exit codes). Never test private helpers or incidental formatting the spec doesn't pin down.
   - Cover the main path, each behaviour rule, edge cases and error cases.
   - Most tests must FAIL on the unmodified release and PASS with your implementation.
3. `.taskfactory/instruction.md` - the task statement given to the AI coding agent being evaluated (it sees
   ONLY this file plus the repository). Write it like a high-quality GitHub feature request / spec:
   - Title line, motivation, then a precise "Requirements" section listing every public name, signature,
     default, behaviour rule, exact user-visible text and error message the hidden tests rely on.
   - A short usage example. Mention which module(s) the feature belongs in.
   - Do NOT reveal test file names, test code, or the reference implementation. Do not mention "hidden tests".
4. `.taskfactory/meta.json`: {{"title": "...", "archetype": "{archetype}", "difficulty": "easy|medium|hard",
   "summary": "...", "test_file": "{test_dir}/{test_file}"}}

## How to run tests
Only use `python tf_test.py <pytest args>` (it runs pytest in the task's Linux Docker image), e.g.
`python tf_test.py {test_dir}/{test_file} -q` and finally the full suite `python tf_test.py {test_dir} -q -x`.
Before finishing, confirm: the full suite passes with your change. Also temporarily think through which of your
tests would fail on the original release (they must, for the feature tests).

When done, reply with a 3-line summary.
"""

REPAIR_PROMPT = """The task factory validated your work in a clean Docker container and found problems.
Fix them (edit implementation, tests or instruction as needed; keep all deliverables consistent), re-run
`python tf_test.py ...` to confirm, then reply with a short summary.

Problems:
{problems}
"""


@dataclass
class BuildArtifacts:
    cid: str
    workdir: Path
    test_file: str = ""
    instruction: str = ""
    meta: dict = field(default_factory=dict)
    solution_patch: str = ""
    feature_tests: dict[str, str] = field(default_factory=dict)  # repo-relative path -> content
    changed_files: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    session_id: str | None = None
    cost_usd: float = 0.0


def candidate_dir(cfg: RunConfig, cid: str) -> Path:
    return cfg.candidates_dir / cid


def start_build(cfg: RunConfig, llm: ClaudeCodeBackend, cand: dict, image: str) -> BuildArtifacts:
    p = cfg.profile
    cid = cand["id"]
    wc = make_working_copy(cfg.base_clone, cfg.workspace / "wc" / cid, p.base_commit)
    write_text(wc / "tf_test.py", TF_TEST.format(image=image, workdir=p.workdir))
    (wc / ".taskfactory").mkdir(exist_ok=True)
    test_file = f"test_tf_{cid.replace('-', '_')}.py"
    prompt = BUILD_PROMPT.format(
        repo=f"{p.org}/{p.name}", base_ref=p.base_ref, base_commit=p.base_commit,
        title=cand["title"], archetype=cand["archetype"], summary=cand.get("summary", ""),
        rules="\n".join(f"- {r}" for r in cand.get("behaviour_rules", [])),
        public_api=cand.get("public_api", ""), files=", ".join(cand.get("files_touched", [])),
        test_plan=cand.get("test_plan", ""), src=", ".join(p.source_dirs), changelog=p.changelog,
        test_dir=p.test_dir, test_file=test_file,
    )
    res = llm.call(prompt, stage=f"build-{cid}", cwd=wc, model=cfg.model_build, tools=BUILD_TOOLS, max_turns=120)
    art = extract(cfg, cid, wc, expected_test_file=f"{p.test_dir}/{test_file}")
    _account(art, res)
    return art


def repair(cfg: RunConfig, llm: ClaudeCodeBackend, art: BuildArtifacts, problems: list[str], attempt: int) -> BuildArtifacts:
    prompt = REPAIR_PROMPT.format(problems="\n".join(f"- {x}" for x in problems))
    res = llm.call(prompt, stage=f"repair{attempt}-{art.cid}", cwd=art.workdir, model=cfg.model_build,
                   tools=BUILD_TOOLS, max_turns=80, resume=art.session_id)
    new = extract(cfg, art.cid, art.workdir, expected_test_file=art.test_file or None)
    new.cost_usd = art.cost_usd
    _account(new, res)
    if not new.session_id:
        new.session_id = art.session_id
    return new


def _account(art: BuildArtifacts, res: LLMResult) -> None:
    art.cost_usd += res.cost_usd
    art.session_id = res.session_id or art.session_id
    if res.is_error:
        art.problems.append(f"agent run ended with an error: {res.raw.get('subtype')} {res.text[:300]}")


def extract(cfg: RunConfig, cid: str, wc: Path, expected_test_file: str | None) -> BuildArtifacts:
    """Deterministically turn the agent's working copy into task artifacts."""
    p = cfg.profile
    art = BuildArtifacts(cid=cid, workdir=wc)
    normalize_line_endings(wc)
    git("add", "-A", cwd=wc)
    status = git("diff", "--cached", "--name-status", p.base_commit, cwd=wc).splitlines()
    test_prefix = p.test_dir.rstrip("/") + "/"
    for line in status:
        kind, _, path = line.partition("\t")
        path = path.split("\t")[-1]
        art.changed_files.append(path)
        if path.startswith(test_prefix):
            if kind.startswith("A") and path.rsplit("/", 1)[-1].startswith("test_tf_"):
                art.feature_tests[path] = (wc / path).read_text(encoding="utf-8")
            else:
                art.problems.append(
                    f"existing test file `{path}` was modified/added ({kind}); revert it - put all new tests in "
                    f"`{expected_test_file}` only"
                )
    if not art.feature_tests:
        art.problems.append(f"no new feature test file found (expected `{expected_test_file}`)")
    art.test_file = expected_test_file or (next(iter(art.feature_tests)) if art.feature_tests else "")
    art.solution_patch = git(
        "diff", "--cached", "--binary", p.base_commit, "--", ".", f":(exclude){p.test_dir}", cwd=wc
    )
    touched_cfg = [f for f in art.changed_files if f in PROTECTED_FILES]
    if touched_cfg:
        art.problems.append(
            f"{touched_cfg} were modified; the grader resets these files to the base commit, so the feature "
            "must not depend on changing them - revert those edits"
        )
    if not any(f.startswith(tuple(p.source_dirs)) for f in art.changed_files):
        art.problems.append("no library source file changed - the feature is not implemented")
    instr = wc / ".taskfactory" / "instruction.md"
    art.instruction = instr.read_text(encoding="utf-8").replace("\r\n", "\n") if instr.exists() else ""
    if len(art.instruction.strip()) < 400:
        art.problems.append(".taskfactory/instruction.md is missing or too short (< 400 chars)")
    art.meta = read_json(wc / ".taskfactory" / "meta.json", {}) or {}
    git("reset", "-q", cwd=wc)  # leave the working tree as the agent left it
    save(cfg, art)
    return art


def save(cfg: RunConfig, art: BuildArtifacts) -> None:
    d = candidate_dir(cfg, art.cid)
    if (d / "feature_tests").exists():
        shutil.rmtree(d / "feature_tests")
    write_text(d / "instruction.md", art.instruction)
    write_text(d / "solution.patch", art.solution_patch)
    for rel, content in art.feature_tests.items():
        write_text(d / "feature_tests" / rel, content)
    write_json(d / "build.json", {
        "cid": art.cid, "test_file": art.test_file, "meta": art.meta, "changed_files": art.changed_files,
        "problems": art.problems, "session_id": art.session_id, "cost_usd": round(art.cost_usd, 4),
        "workdir": str(art.workdir),
    })


def load(cfg: RunConfig, cid: str) -> BuildArtifacts:
    """Replay mode: rebuild artifacts from a previous run without calling any model."""
    d = candidate_dir(cfg, cid)
    info = json.loads((d / "build.json").read_text(encoding="utf-8"))
    tests = {}
    ft = d / "feature_tests"
    if ft.exists():
        for f in ft.rglob("*.py"):
            tests[f.relative_to(ft).as_posix()] = f.read_text(encoding="utf-8")
    return BuildArtifacts(
        cid=cid, workdir=Path(info.get("workdir", "")), test_file=info["test_file"],
        instruction=(d / "instruction.md").read_text(encoding="utf-8"), meta=info.get("meta", {}),
        solution_patch=(d / "solution.patch").read_text(encoding="utf-8"), feature_tests=tests,
        changed_files=info.get("changed_files", []), problems=info.get("problems", []),
        session_id=info.get("session_id"), cost_usd=info.get("cost_usd", 0.0),
    )
