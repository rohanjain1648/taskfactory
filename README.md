# taskfactory

**An automated factory that turns a real open-source repository into validated
Harbor 0.25.x feature-development tasks
for evaluating AI coding agents. No human writes the tasks or the tests.**

Built for the Innodata AI Hackathon, Track 1. The reference target is
[`pallets/click`](https://github.com/pallets/click) at release **8.5.1**
(`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

```
taskfactory run   →   5 Harbor task packages   +   an evidence report
                      nop = 0.0, oracle = 1.0 on every one, verified in real Harbor
```

| | |
|---|---|
| **Input** | one profile file: repository URL, pinned commit, Docker setup, test command, feature archetypes |
| **Output** | ready-to-run Harbor task packages in `tasks/`, plus a full audit trail in `runs/<run-id>/` |
| **Reference run** | 5 of 5 tasks accepted · Harbor matrix all green · mean mutation score 0.79 · **$2.38** in model cost · about 24 min |
| **Full design doc** | [docs/TECHNICAL.md](docs/TECHNICAL.md) |

---

## Contents

1. [Why this exists](#why-this-exists)
2. [Results of the reference run](#results-of-the-reference-run)
3. [How it works](#how-it-works)
4. [Quality gates](#quality-gates)
5. [Grader and anti-tamper hardening](#grader-and-anti-tamper-hardening)
6. [Installation](#installation)
7. [Usage](#usage)
8. [CLI reference](#cli-reference)
9. [Outputs](#outputs)
10. [Task package format](#task-package-format)
11. [Targeting another repository](#targeting-another-repository)
12. [Project layout](#project-layout)
13. [Cost and runtime](#cost-and-runtime)
14. [Troubleshooting](#troubleshooting)
15. [Limitations](#limitations)

---

## Why this exists

Agent benchmarks need **feature-development** tasks: "add this capability to a real
codebase". Bug fixes alone are not enough. A good task needs four things:
- a realistic feature that doesn't already exist upstream
- a precise instruction that specifies everything the tests check
- hidden tests strong enough to reject wrong implementations
- a grader that rejects the do-nothing baseline and accepts the reference solution

Writing one by hand takes an engineer hours. taskfactory automates the whole loop.
It never trusts the model's own claims: every task is accepted only on evidence from
real test runs in Docker and from real `harbor run` trials.

---

## Results of the reference run

Run `click-r1`: 12 candidates proposed, 5 built, **5 accepted**. 4 were accepted on the
first attempt and 1 after a repair round.

| Task | Archetype | F2P tests | P2P tests | Mutants killed | Upstream F2P pass | Attempts | Harbor nop / oracle |
|---|---|---:|---:|---:|---:|---:|:---:|
| [`click-bytesize-param-type`](tasks/click-bytesize-param-type): add a `ByteSize` parameter type that parses human-readable sizes | new-parameter-type | 36 | 2434 | 22/30 (0.73) | 0/36 | 1 | 0.0 / 1.0 |
| [`click-command-aliases`](tasks/click-command-aliases): support aliases for subcommands in groups | decorators-and-api | 14 | 2434 | 25/30 (0.83) | 0/14 | 1 | 0.0 / 1.0 |
| [`click-result-assertion-helpers`](tasks/click-result-assertion-helpers): add assertion helpers to `click.testing.Result` | testing-utilities | 11 | 2434 | 23/30 (0.77) | 0/11 | 1 | 0.0 / 1.0 |
| [`click-option-conflicts-with`](tasks/click-option-conflicts-with): add `conflicts_with` to `click.Option` | option-validation-rule | 15 | 2434 | 19/30 (0.63) | 0/15 | 1 | 0.0 / 1.0 |
| [`click-choice-descriptions-completion`](tasks/click-choice-descriptions-completion): per-value `Choice` descriptions in shell completion | shell-completion | 13 | 2434 | 23/23 (1.00) | 0/13 | 2 | 0.0 / 1.0 |

- **F2P** (fail-to-pass): new feature tests. They must fail on the base commit and pass with the solution.
- **P2P** (pass-to-pass): the existing Click test suite, used as regression guards.
- **Upstream F2P pass**: how many feature tests pass on upstream `main` (`08b803cf32ce`). 0 means the feature does not already exist upstream.
- **Mutants killed**: mutated copies of the reference patch that the feature tests detect. A higher number means stronger tests.

Model cost by stage: ideation $0.63, builds $1.26, the one repair $0.30, spec reviews
$0.18. The evidence dashboard is in
[`runs/click-r1/report.html`](runs/click-r1/report.html) and the metrics are in
[`runs/click-r1/metrics.json`](runs/click-r1/metrics.json).

---

## How it works

```
prepare ─▶ ideate ─▶ select ─▶ build ─▶ validate ─┬─▶ package ─▶ harbor run ─▶ report
                                 ▲                 │
                                 └──── repair ◀────┘  up to 2 rounds, fed concrete failure evidence
```

| # | Stage | What happens | Model |
|---|---|---|---|
| 1 | **Prepare** | Clone the repo at the pinned commit. Build the task's Docker image from the **same** `environment/Dockerfile` that ships in every package. Build a second image at upstream `main` for the novelty check. Write a code digest and a summary of upstream changes. | none |
| 2 | **Ideate** | Read the codebase with read-only tools (Read/Glob/Grep) and propose `n_candidates` (12) grounded features. Each one carries an archetype, behaviour rules, public API, the files it touches, a test plan and self-scored realism, testability and novelty. | Opus |
| 3 | **Select** | Apply hard filters: known archetype, at least 3 behaviour rules, touches library source, unique id. Then pick greedily by score under two diversity constraints: **one task per archetype**, and **at most 2 tasks modifying any one source file** (`__init__.py` ignored). Leftover candidates become ordered backups. | none |
| 4 | **Build** | In an isolated working copy, an agent implements the feature and writes a hidden test file and `instruction.md`. Its only shell access is `python tf_test.py`, which runs pytest inside the task's Linux image with **no network**. It cannot edit `pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini` or `conftest.py`. | Sonnet |
| 5 | **Validate** | Run the six [quality gates](#quality-gates) in Docker. On failure, the exact problems (failing test ids, surviving mutant diffs, reviewer objections) go back to the **same agent session** (`--resume`) for repair. If a task is rejected, the next backup takes its place automatically. | Sonnet (review) |
| 6 | **Package** | Write the exact Harbor layout. The `fail_to_pass` / `pass_to_pass` lists come from real test runs, never from the model's claims. All gate evidence is recorded in `task.toml`. | none |
| 7 | **Harbor** | Run the real `harbor run -a nop` and `harbor run -a oracle` on every accepted package and check that the rewards are 0.0 and 1.0. | none |
| 8 | **Report** | Write `report.html`, `report.md` and `metrics.json`. | none |

Each model call goes through headless Claude Code (`claude -p --output-format json`)
with the following settings:
- an explicit tool allow-list;
- `WebFetch`, `WebSearch` and sub-agents always denied;
- `--setting-sources project` and `--strict-mcp-config`, so the operator's personal
  plugins and MCP servers never leak into the run;
- a per-call budget cap (`--max-budget-usd`).

Every call is logged as JSON to `runs/<id>/llm/`, with the prompt, result, cost, turns
and session id.

---

## Quality gates

A candidate is accepted only if **all** of these pass.

| Gate | Check | Threshold | On failure |
|---|---|---|---|
| **Probe** | The solution patch applies cleanly. The new tests pass with it. The existing suite still passes and **actually ran**: at least 95% of the tests that pass on the base run with the solution. Feature tests fail on the base commit. | at least 4 F2P tests; at most 50% of new tests already passing on the base | repair |
| **Matrix** | A simulated `nop` run gives exactly 0.0 and a simulated `oracle` run gives exactly 1.0, using the final F2P/P2P lists and the real `test.sh` logic. | exact | repair |
| **Flakiness** | A second oracle run gives identical per-test outcomes. | 0 flaky tests | repair |
| **Novelty** | The feature tests run against upstream `main`. If **all** of them pass there, the feature already exists upstream. | not all passing | **reject** (fatal, no repair) |
| **Mutation** | The reference patch is mutated with AST operators, **only on the lines it changed**. Operators: comparison swap, and/or swap, arithmetic swap, drop `not`, flip bool, int +1, alter string, `return None`, negate condition, drop statement. | at least 50% killed (up to 30 mutants) | repair, with diffs of the surviving mutants |
| **Spec review** | An LLM reviewer reads only `instruction.md` and the hidden tests. It checks that every asserted behaviour is specified and that the instruction doesn't leak the solution. It also scores clarity, realism and difficulty. | no blocking issues | repair |

The evidence from every attempt is kept in
`runs/<id>/candidates/<cid>/validation/attempt<N>/`, in the `probe/`, `matrix/`,
`novelty/` and `mutation/` folders and the files `review.json` and `validation.json`.

---

## Grader and anti-tamper hardening

`tests/test.sh` runs inside the task container after the agent finishes. Before it
grades anything, it takes these steps:

1. It restores the original test files from the base commit (`git checkout BASE -- tests`).
2. It deletes every file the agent added under `tests/` (`git clean -fdx -- tests`).
3. It resets `pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini` and the root
   `conftest.py` to the base commit, or deletes them if they didn't exist there. An
   agent therefore can't win by adding a `conftest.py` that forces passes, or by
   weakening the pytest config.
4. It copies in the hidden feature tests and runs the whole suite with
   `--continue-on-collection-errors`. Without that flag, a feature test that fails to
   import on the untouched repo would abort the session and silently skip every
   regression test.

Grading rule ([`templates/grade.py`](taskfactory/templates/grade.py)):

- any P2P test not passing gives reward **0.0**;
- otherwise the reward is the **fraction of F2P tests passing**, which is 1.0 when all pass;
- a test that never ran, for example because of an import error, counts as not passing.

The reward goes to `/logs/verifier/reward.txt`. A per-test report goes next to it.

---

## Installation

### Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | ≥ 3.11 | 3.12 tested |
| Docker | any recent | Docker Desktop on Windows/macOS. Allow at least 4 GB of RAM |
| git | any recent | |
| [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) | 2.x | `npm i -g @anthropic-ai/claude-code`, authenticated with a Claude subscription or `ANTHROPIC_API_KEY` |
| Harbor | 0.25.x | installed automatically as a dependency |

### Install

```bash
cd taskfactory
python -m venv .venv

# Linux / macOS
.venv/bin/pip install -e .
# Windows (PowerShell)
.venv\Scripts\pip install -e .
```

### Verify

```bash
python -m taskfactory doctor
```

```
  OK  git: git version 2.45.0.windows.1
  OK  docker: 29.6.1
  OK  claude: 2.1.337 (Claude Code)
  OK  harbor: 0.25.0 (need 0.25.x)
```

`doctor` exits non-zero if any check fails.

> On Windows, `claude` is installed as a `claude.cmd` shim; `doctor` and the factory
> both find it automatically.

---

## Usage

All commands are run from the `taskfactory/` directory. You can use either
`taskfactory <cmd>`, which is the installed entry point, or
`python -m taskfactory <cmd>`.

### Generate tasks (full pipeline)

```bash
python -m taskfactory run --run-id my-run --parallel 2
```

This runs every stage end to end. It writes packages to `tasks/` and evidence to
`runs/my-run/`. The exit code is 0 if at least `n_tasks` tasks were accepted, and 2
otherwise.

**Resume.** Run the same command again with the same `--run-id`. The stored
selection (`ideation/selection.json`) and finished candidates (`candidates/<cid>/result.json`)
are reused, so only unfinished work runs again.

### Run the official Harbor matrix on existing packages

```bash
python -m taskfactory harbor --tasks tasks/
```

This runs `nop` and `oracle` for every package and writes the results to
`runs/harbor-<timestamp>/`. The exit code is 0 only if every package gives 0.0 and 1.0.

To run Harbor directly on a single package:

```bash
harbor run -p tasks/click-option-conflicts-with -a nop      # expect reward 0.0
harbor run -p tasks/click-option-conflicts-with -a oracle   # expect reward 1.0
```

### Replay without model calls

```bash
python -m taskfactory replay --run-id click-r1
```

This runs every gate again on the stored build artefacts, rewrites the packages,
reruns Harbor and rebuilds the report. It makes **no model calls**, so it is free and
deterministic apart from the review gate, which it skips. Use it to audit a run, or to
regenerate packages after you change a template.

### Rebuild the report

```bash
python -m taskfactory report --run-id click-r1
```

---

## CLI reference

```
taskfactory [options] {doctor,run,replay,harbor,report}
```

| Option | Default | Used by | Meaning |
|---|---|---|---|
| `--profile PATH` | `profiles/click.toml` | run, replay, report | Repository profile |
| `--run-id ID` | timestamp `YYYYmmdd-HHMMSS` | run, replay, report | Name of the run directory |
| `--runs-dir DIR` | `runs/` | all | Where run directories are written |
| `--out DIR` | `tasks/` | run, replay | Where accepted packages are written |
| `--workspace DIR` | `.work/` | run, replay | Scratch clones and working copies |
| `--tasks DIR` | `tasks/` | harbor | Packages to run the Harbor matrix on |
| `--model-ideate` | `opus` | run | Model for ideation |
| `--model-build` | `sonnet` | run | Model for build and repair |
| `--model-review` | `sonnet` | run | Model for the spec-review gate |
| `--max-repairs N` | `2` | run | Repair rounds per candidate |
| `--parallel N` | `3` | run | Candidates built and validated at the same time |
| `--mutants N` | `30` | run, replay | Maximum mutants per task |
| `--budget-per-call USD` | `6.0` | run | Hard spend cap passed to each Claude Code call |
| `--skip-harbor` | off | run, replay | Stop after packaging; skip the real Harbor trials |
| `-v, --verbose` | off | all | Debug logging |

---

## Outputs

### `tasks/<task-name>/`

These are ready-to-run Harbor packages. See [Task package format](#task-package-format).

### `runs/<run-id>/`

```
runs/click-r1/
├── run_config.json            the exact CLI arguments used
├── factory.log                the human-readable timeline (ACCEPTED / repair / harbor lines)
├── results.json               per-candidate outcome, attempts, evidence, cost, Harbor rewards
├── metrics.json               run-level metrics (acceptance, mutation, cost, overlap matrix)
├── report.html, report.md     evidence dashboard
├── context/
│   ├── prepare.json           base and upstream commits, image tags, Harbor version
│   ├── digest.md              code digest given to ideation
│   └── upstream_changes.md    what upstream changed after the release (avoids re-proposing it)
├── ideation/
│   ├── raw_response.md        the ideation model's full answer
│   ├── candidates.json        all proposed candidates
│   └── selection.json         selected, backups and rejected-with-reason
├── llm/                       one JSON per model call: prompt, result, cost, turns, session id
├── candidates/<cid>/
│   ├── build.json, instruction.md, solution.patch, feature_tests/
│   ├── validation/attempt<N>/ probe/ matrix/ novelty/ mutation/ review.json validation.json
│   └── result.json
└── harbor/<task-name>/        matrix.json, plus the raw nop/ and oracle/ Harbor job output
```

---

## Task package format

```
<task-name>/
├── instruction.md              the only file the evaluated agent sees
├── task.toml                   Harbor 1.4 schema + metadata + validation evidence
├── environment/Dockerfile      builds the repo at base_commit (single shallow commit, no history to mine)
├── solution/
│   ├── solve.sh                applies solution.patch (used by the oracle agent)
│   └── solution.patch          reference implementation: source + docs, no tests
└── tests/
    ├── test.sh                 verifier: restore → harden → run → grade → /logs/verifier/reward.txt
    ├── fail_to_pass.json       feature test node ids
    ├── pass_to_pass.json       regression test node ids (the full existing suite)
    ├── feature_tests/          the hidden feature test file(s)
    └── harness/                tf_report.py (pytest result plugin) + grade.py
```

`task.toml` records provenance and every piece of gate evidence. Example from
`click-option-conflicts-with`:

```toml
[metadata]
task_type = "feature-development"
archetype = "option-validation-rule"
difficulty = "medium"
repo = "pallets/click"
base_ref = "8.5.1"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
license = "BSD-3-Clause"
fail_to_pass_count = 15
pass_to_pass_count = 2434
generator_models = ["opus", "sonnet", "sonnet"]
validation_sim_nop_reward = 0.0
validation_sim_oracle_reward = 1.0
validation_flaky_tests = 0
validation_upstream_commit = "08b803cf32ceb2ae6a772c62d5da42757a897d44"
validation_upstream_f2p_passing = 0
validation_mutation_score = 0.633
validation_review_clarity = 4
validation_review_realism = 3

[verifier]
timeout_sec = 900.0

[agent]
timeout_sec = 3600.0

[environment]
cpus = 2
memory_mb = 2048
storage_mb = 4096
workdir = "/testbed"
```

---

## Targeting another repository

Everything repository-specific lives in a single TOML profile. The factory code has
no Click-specific logic and works for any Python/pytest project.

```toml
# profiles/myrepo.toml
[repo]
name = "myrepo"
org = "someorg"
url = "https://github.com/someorg/myrepo.git"
license = "MIT"
language = "python"
base_ref = "v2.3.0"                       # release tag (for humans)
base_commit = "<full 40-char sha>"        # what is actually pinned
upstream_ref = "main"                     # novelty gate compares against this
default_branch = "main"
source_dirs = ["src/myrepo"]              # candidates must touch these
test_dir = "tests"
docs_dirs = ["docs"]
changelog = "CHANGES.md"

[environment]
base_image = "python:3.12-slim-bookworm"
workdir = "/testbed"
system_packages = []                      # extra apt packages the test suite needs
install_cmd = "pip install -e . pytest"
test_runner = "pytest"
test_cmd = "python -m pytest tests"       # the factory appends its own plugin flags
cpus = 2
memory_mb = 2048
storage_mb = 4096

[generation]
archetypes = ["new-api", "validation-rule", "output-formatting", "..."]
n_tasks = 5
n_candidates = 12
```

```bash
python -m taskfactory run --profile profiles/myrepo.toml --run-id myrepo-r1
```

Tips:
- **Check the base suite first.** If some upstream tests need a system tool (for
  Click's pager tests, `less`), add it to `system_packages`. Otherwise those tests fail
  on the base and are excluded from P2P.
- **Write archetypes as kinds of change** a maintainer would accept, not as file
  names. They drive the variation across tasks.
- **Non-Python repos** (for example zod or jsoncpp) need a different test-result
  plugin and mutation operators. See [docs/TECHNICAL.md](docs/TECHNICAL.md), section 9.

---

## Project layout

```
taskfactory/
├── README.md
├── pyproject.toml              package metadata; depends on harbor==0.25.*
├── profiles/click.toml         reference repository profile
├── docs/TECHNICAL.md           full design, decisions, limitations
├── taskfactory/
│   ├── cli.py                  argument parsing and the five commands
│   ├── config.py               Profile (TOML) and RunConfig dataclasses
│   ├── pipeline.py             orchestration: prepare, generate (parallel + backups), harbor_validate
│   ├── repo.py                 clone/fetch with retries, digest, upstream change summary
│   ├── docker_env.py           Dockerfile rendering, content-addressed image builds, in-container test runs
│   ├── llm.py                  Claude Code headless backend: tool allow-lists, budget, JSON call logs
│   ├── ideate.py               ideation prompt, hard filters, diversity-constrained selection
│   ├── build.py                agentic build and repair, artefact extraction, protected-file checks
│   ├── validate.py             probe, matrix, flakiness, novelty and spec-review gates
│   ├── mutate.py               AST mutation testing restricted to changed lines
│   ├── package.py              writes the Harbor package layout
│   ├── harbor_run.py           real `harbor run` nop/oracle matrix and reward parsing
│   ├── report.py               HTML/Markdown report and metrics.json
│   ├── util.py                 logging, subprocess, JSON helpers
│   └── templates/              Dockerfile.tmpl, test.sh.tmpl, solve.sh.tmpl, grade.py, tf_report.py
├── tasks/                      generated task packages (5 from the reference run)
└── runs/                       run artefacts (click-r1 is the reference run; smoke-e2e is a pipeline smoke test)
```

---

## Cost and runtime

From the reference run (`--parallel 2`, 5 tasks):

| | |
|---|---|
| Model calls | 12 (1 ideation, 5 builds, 1 repair, 5 reviews) |
| Model cost | $2.38 total, about $0.48 per accepted task |
| Wall time | about 24 min end to end, including the Harbor matrix |
| Per-candidate build and validate | 236–336 s |
| Per Harbor trial | about 40 s, with a warm image |
| Disk | about 330 MB per Docker image (2 images: base and upstream); about 20 MB of workspace |

The `--budget-per-call` option is a hard ceiling that Claude Code enforces on each call.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `doctor`: `BAD docker` | The Docker daemon isn't running. Start Docker Desktop and wait for "Engine running". |
| `doctor`: `BAD claude` | The CLI isn't on PATH. Run `npm i -g @anthropic-ai/claude-code`, then `claude` once to authenticate. |
| The Docker engine hangs or the WSL VM crashes mid-run (Windows) | The system drive is full, usually because the pagefile grows under WSL memory pressure. Free several GB on C:, stop unrelated containers, or move Docker's data root to another drive. |
| `docker build` TLS timeout, or a git `HTTP/2 stream` reset | Transient network errors. Builds retry 3 times. Git uses HTTP/1.1 with low-speed limits and exponential-backoff retries. Re-run with the same `--run-id` to resume. |
| Many P2P tests fail on the base, for example pager tests | A system binary is missing from the image. Add it to `[environment].system_packages` in the profile. The image tag includes a hash of the Dockerfile, so it rebuilds automatically. |
| The probe reports that no existing test passed on the base, or that the regression suite didn't run | pytest aborted early, usually on a collection error, or the install failed. Check `validation/attempt<N>/probe/` for the raw output. |
| The run ends with exit code 2 | Fewer than `n_tasks` tasks were accepted after using all the backups. See "Rejected candidates" in `report.html` for the last blocking problem of each one. |

---

## Limitations

- **Python/pytest only, today.** The pipeline is language-agnostic, but the test-result
  plugin and the mutation operators are Python-specific. Only `pallets/click` has
  actually been run.
- **Text-only tasks.** Multimodal tasks (for example, screenshots in instructions)
  are on the roadmap and not implemented.
- **No agent benchmarking.** Tasks are validated with `nop` and `oracle`. No real
  coding agents have been scored on them yet.
- **The difficulty label is the LLM reviewer's opinion.** It hasn't been calibrated
  against agent solve rates.
- **Mutation testing is a proxy for test strength.** A score of 0.63 means 11 of 30
  mutants survived. Some of those may be equivalent mutants.

See [docs/TECHNICAL.md](docs/TECHNICAL.md) for the full design rationale, the stage
internals and the roadmap.

---

## License

The generated task packages contain code derived from `pallets/click`
(BSD-3-Clause). Each package records its upstream license in `task.toml`.
