# taskfactory: technical documentation

Innodata AI Hackathon, Track 1: an automated factory that turns a real open-source
repository into validated Harbor 0.25.x feature-development tasks for evaluating AI
coding agents.

| | |
|---|---|
| Target repository | [`pallets/click`](https://github.com/pallets/click) (BSD-3-Clause) |
| Base commit | release `8.5.1`, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Harbor | 0.25.0, task schema 1.4 |
| Output | 5 task packages in [`tasks/`](../tasks); all pass the real `harbor run` nop/oracle matrix |
| Model cost of the reference run | **$2.38** for 12 model calls; about 22 minutes of wall-clock time |

---

## 1. Problem and approach

Hand-written coding benchmarks are slow to produce, cover few kinds of task, and leak:
once a task is public, its solution ends up in the training data. A factory can solve
this only if every task it emits is **trustworthy without a human reviewing it**:

* the requirement is precise enough that a correct implementation passes,
* the hidden tests actually pin down the new behaviour,
* existing behaviour is protected,
* the feature is genuinely new, and
* the grader cannot be gamed.

taskfactory gets there by keeping the model's role and the factory's role apart:

* **The model creates.** It proposes features, implements them, writes the tests and
  writes the requirement.
* **The factory decides.** Every claim the model makes is re-checked by running real
  tests in the task's own Docker image. The `fail_to_pass` and `pass_to_pass` lists,
  the rewards and the acceptance decision all come from measured test outcomes, never
  from what the model says.

When a check fails, the measured evidence goes back to the same agent session for
repair. If a candidate cannot be repaired, it is replaced by a backup candidate.

---

## 2. Architecture

```mermaid
flowchart LR
    P[profiles/click.toml] --> PR[prepare]
    PR -->|clone @ base_commit<br/>build base + upstream images<br/>code digest, upstream changelog| ID[ideate<br/>Opus, read-only]
    ID -->|12 candidates| SE[select<br/>diversity constraints]
    SE -->|5 tasks + ordered backups| BU[build<br/>Sonnet agent]
    BU --> VA{validate<br/>6 gates in Docker}
    VA -->|evidence| RE[repair<br/>same session]
    RE --> VA
    VA -->|rejected after 2 repairs| SE
    VA -->|accepted| PK[package<br/>Harbor layout]
    PK --> HB[harbor run<br/>nop + oracle]
    HB --> RP[report<br/>HTML / MD / JSON]
```

| module | responsibility |
|---|---|
| `config.py` | Loads the repository profile and run settings. Rejects a `base_commit` that isn't a full 40-character SHA. |
| `repo.py` | Clones at the pinned commit and verifies `HEAD`. Builds the code digest (public API per module, test files, recent changelog). Collects upstream commits and changelog lines added after the base. Creates isolated LF-only working copies. Network git operations retry over HTTP/1.1. |
| `docker_env.py` | Renders `environment/Dockerfile` and builds the image under a content-addressed tag (`<commit>-<dockerfile sha256>`). Runs throwaway containers with no network. Simulates Harbor `nop`/`oracle` trials. |
| `llm.py` | Headless Claude Code (`claude -p`) with per-stage tool allow-lists. Personal settings, MCP servers and hooks are not loaded. Each call has a budget cap and is logged as JSON. |
| `ideate.py` | Ideation prompt, hard filters, diversity-constrained selection, overlap matrix. |
| `build.py` | Build and repair prompts. Extracts artefacts deterministically from git: the solution patch, the feature tests, the instruction and the metadata. |
| `validate.py` | Probe, matrix, flakiness, novelty and spec-review gates. |
| `mutate.py` | AST mutation testing restricted to lines the reference patch changed. |
| `package.py` | Writes the Harbor package and `task.toml`. |
| `harbor_run.py` | Runs the real `harbor run -a nop|oracle` and parses the trial `result.json`. |
| `pipeline.py` | Orchestration: thread pool, backups, resume. |
| `report.py` | Evidence dashboard and metrics. |
| `templates/` | `Dockerfile`, `test.sh`, `solve.sh`, plus `tf_report.py` (a pytest plugin) and `grade.py`, which ship inside every package. |

### Repository-agnostic design

Everything specific to click lives in [`profiles/click.toml`](../profiles/click.toml):

* the URL, pinned commit, licence and upstream ref,
* source, test and docs directories, and the changelog,
* the base image, extra system packages, and install and test commands,
* container resources,
* the feature archetype taxonomy and the candidate and task counts.

The factory code contains no click-specific logic.

---

## 3. Pipeline stages

### 3.1 Prepare

* Clone the repository and check out the base commit. Verify `HEAD` matches it and
  that the release tag points to it.
* Build the task image from the **same Dockerfile that ships in every package**. The
  factory therefore validates in exactly the environment Harbor will build, and
  Docker's layer cache makes Harbor's build nearly free. The Dockerfile does a shallow
  fetch of that single commit, so **no later git history is present in the task
  environment** and an agent cannot recover a future upstream solution from `git log`.
* Build a second image at upstream `main`, for the novelty gate.
* Run the full suite once as a sanity check. Click 8.5.1 passes in the image with
  2434 passed and 0 failed. (The profile installs `less`, because click's pager tests
  call it, as on upstream CI.)

### 3.2 Ideate

Claude Opus gets read-only tools (`Read`, `Glob`, `Grep`), the code digest, the list of
upstream changes after the release, and the archetype taxonomy. It must ground every
idea in code that actually exists, and propose 12 candidates in a fixed JSON schema. Each
candidate has:

* an id, title and archetype,
* a summary,
* 3–8 precise behaviour rules,
* the exact public API,
* the files it will touch and a test plan,
* self-scored realism, testability and novelty.

The prompt rules out bug fixes, refactors, docs-only work, anything upstream already
did, non-deterministic behaviour and backwards-incompatible changes.

### 3.3 Select (the variation strategy)

The selection is deterministic and explainable:

1. **Hard filters.** The archetype must be known, the candidate needs at least 3
   behaviour rules, and it must touch library source.
2. **Greedy pick by score** (realism + testability + novelty) under two constraints:
   * **one task per archetype**, and
   * **at most 2 selected tasks may modify any one source file**. Package `__init__.py`
     files don't count, since re-exporting a name is not real overlap.
3. Constraints are relaxed only if fewer than 5 candidates survive: the file cap
   first, then the archetype rule.
4. The remaining candidates become **ordered backups**. Uncovered archetypes come
   first, then higher scores. A backup automatically replaces any task that is
   rejected.

The file-cap rule came from a real failure. An earlier rule accepted 4 tasks that all
modified only `core.py`, two of them semantically adjacent (command aliases and prefix
matching). The final set spans 5 archetypes and 3 files, and no file is shared by more
than 2 tasks.

### 3.4 Build

A Claude Sonnet agent works in an isolated working copy at the base commit. Its tools
are `Read`, `Glob`, `Grep`, `Edit` and `Write`, plus exactly three shell commands:
`python tf_test.py …`, `git diff` and `git status`. `tf_test.py` runs pytest **inside the
task's Linux image with networking disabled**, so what the agent sees is what Harbor
will see.

The agent delivers:

* the implementation, with a changelog entry and docs where relevant,
* one **new** test file `tests/test_tf_<slug>.py` with 6–15 tests,
* `instruction.md`, written as a precise feature request,
* `meta.json`.

The factory then **extracts the artefacts itself from git**; it does not rely on the
agent's report:

* The solution patch is the diff against the base, excluding the test directory.
* The feature tests are the newly added `test_tf_*` files.
* Any modification to an existing test file is reported as a problem.
* Any change to the pytest configuration files is reported as a problem, because the
  grader resets those files (see 4.2).
* Missing source changes, or an instruction shorter than 400 characters, are reported
  as problems.

### 3.5 Validate and repair

The six gates run in order (see 4.1). If any gate fails, its problems go back to the
**same Claude Code session** (`--resume`) as concrete evidence: failing node ids,
regressions, patch-apply errors, or diffs of mutants the tests missed. There are up to 2
repair rounds. Novelty failures are final and skip repair, because a feature that exists
upstream cannot be fixed.

### 3.6 Package

The package is written in the Harbor layout (section 5). The `fail_to_pass` and
`pass_to_pass` lists come from the probe runs. All of the validation evidence is
recorded under `[metadata]` in `task.toml`.

### 3.7 Official Harbor matrix

For every accepted package the factory runs:

```
harbor run -p <task> -a nop    -k 1 -o <dir> --no-delete -y   # expect reward 0.0
harbor run -p <task> -a oracle -k 1 -o <dir> --no-delete -y   # expect reward 1.0
```

It reads the reward from the trial's `result.json`
(`verifier_result.rewards.reward`) and records the result in `runs/<id>/harbor/`.

---

## 4. Quality assurance

### 4.1 Validation gates

| # | gate | method | pass criterion |
|---|---|---|---|
| 1 | **probe** | Package with empty lists. Run a simulated `nop` and `oracle`, recording per-test outcomes. | The patch applies cleanly. Every new test passes with the solution. No existing test regresses. The existing suite actually ran. At least 4 new tests fail on the base. At most 50% of the new tests already pass on the base. |
| 2 | **matrix** | Write the real F2P/P2P lists and re-run `nop` and `oracle`. | `nop` gives 0.0 with no P2P failures. `oracle` gives 1.0. |
| 3 | **flakiness** | Run `oracle` a second time. | 1.0 again, with identical per-test outcomes. |
| 4 | **novelty** | Run the F2P tests on the upstream `main` image. | Not all F2P tests pass upstream; otherwise the feature already exists. |
| 5 | **mutation** | AST mutants of the reference patch, applied only on the lines it changed, at most 30 per task. Includes an identity control. | The F2P tests catch at least 50% of the mutants. The identity control must pass, or the score is discarded. |
| 6 | **spec review** | A Sonnet reviewer sees only `instruction.md` and the hidden tests. | No blocking issue: nothing the tests assert is left unspecified, and the instruction does not leak the solution. |

**How F2P and P2P are derived:**
* **F2P** is the set of new tests that pass with the solution and do not pass on the
  base.
* **P2P** is every test that passes in both runs: the whole existing suite, plus any
  new compatibility tests.

**Mutation operators:**
* negating comparisons, swapping boolean operators and arithmetic operators,
* dropping `not`, flipping boolean constants, incrementing integer constants,
* changing string constants, so error messages are pinned,
* turning a `return` into `return None`, negating `if`/`while` conditions,
* deleting a statement.

Only lines added by the reference patch are mutated. The score therefore measures
whether the tests pin down **the feature**, not the rest of click.

### 4.2 Grader design and hardening

`tests/test.sh` is the verifier entry point:

1. `git checkout <base_commit> -- tests` restores the original test files.
2. `git clean -fdx -- tests` deletes **every file the agent added** under `tests/`.
3. `pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini` and the root `conftest.py`
   are reset to the base commit, or deleted if they didn't exist there.
4. The hidden feature tests are copied in.
5. The suite runs with `-p tf_report --continue-on-collection-errors`.
6. `grade.py` writes `/logs/verifier/reward.txt` and `grading_report.json`.

Steps 1–3 close the obvious reward hacks: deleting or weakening regression tests,
adding a `conftest.py` that forces passes, or editing the pytest config (for example
dropping `filterwarnings = error`).

**Result recording.** `tf_report.py` records one outcome per node id, taking the worst
of the setup, call and teardown phases. A collection error is recorded as
`__collection__::<path>`, so an import error can never count as a pass. A test that
didn't run counts as not passing.

**Why `--continue-on-collection-errors` is essential.** Feature tests usually import a
name that doesn't exist on the base yet. Without this flag pytest aborts the whole
session on that import error, no regression test runs, and P2P is silently empty. The
smoke test found exactly this. The probe now fails loudly if no existing test passed on
the untouched repository.

**Reward rule:**
* 0 if any P2P test does not pass,
* otherwise the fraction of F2P tests that pass (1.0 when all pass),
* 0 if the F2P list is empty.

### 4.3 Leakage controls

* **Tests are hidden from the agent.** The agent sees only `instruction.md` and the
  repository. Harbor provides `tests/` for the verifier phase only.
* **No future history.** The environment holds a single shallow commit.
* **Features are not upstream.** The novelty gate makes sure the solution cannot be
  copied from upstream `main`.
* **The instruction gives nothing away.** It is reviewed for references to tests and
  for leaking the solution.
* **Fresh tasks on demand.** Each run generates new features, so the benchmark can be
  refreshed whenever an earlier set is suspected of having leaked.

### 4.4 Reproducibility and auditability

* **Pinned versions:** the 40-character base commit, the base image tag, and exact
  pytest and Harbor versions.
* **Content-addressed images:** the tag includes a hash of the Dockerfile, so an
  environment change always triggers a rebuild.
* **Logged model calls:** every call is stored in `runs/<id>/llm/` with its prompt,
  result, model, turns, cost, duration and session id.
* **Logged validation:** every validation attempt is stored with its raw test results,
  grading reports and mutation diffs.
* **Replay:** `taskfactory replay` re-validates and re-packages from stored artefacts
  without calling any model.
* **Resume:** a stopped run continues from the candidates it has already finished.

---

## 5. Task package format

```
click-option-conflicts-with/
├── instruction.md              # feature request: motivation, requirements, example
├── task.toml                   # schema 1.4; [metadata] holds repo, base_commit, license, evidence
├── environment/Dockerfile      # python:3.12-slim-bookworm + click @ base_commit (editable install)
├── solution/
│   ├── solve.sh                # git apply --check, then git apply
│   └── solution.patch          # source + docs + changelog (no tests)
└── tests/
    ├── test.sh                 # restore → harden → run → grade
    ├── fail_to_pass.json       # 15 feature tests
    ├── pass_to_pass.json       # 2434 regression tests
    ├── feature_tests/test_tf_option_conflicts_with.py
    └── harness/{tf_report.py, grade.py}
```

`task.toml` resources: 2 CPUs, 2048 MB memory and 4096 MB storage. Timeouts: 1200 s for
the build, 3600 s for the agent and 900 s for the verifier.

---

## 6. Results of the reference run (`runs/click-r1`)

### 6.1 Accepted tasks

| task | archetype | patch | F2P | P2P | mutation | upstream F2P pass | review clarity / realism / difficulty | attempts | Harbor nop / oracle |
|---|---|---|---|---|---|---|---|---|---|
| `click-bytesize-param-type`: `click.ByteSize` parses `10K`, `1.5MiB`, `2GB` into bytes with min/max bounds | new-parameter-type | +140 lines, `types.py` | 36 | 2434 | 0.73 (22/30) | 0/36 | 4 / 4 / easy | 1 | **0.0 / 1.0** |
| `click-command-aliases`: subcommand aliases, resolved by groups and shown in help, with collision checks | decorators-and-api | +88, `core.py` | 14 | 2434 | 0.83 (25/30) | 0/14 | 4 / 4 / medium | 1 | **0.0 / 1.0** |
| `click-result-assertion-helpers`: `Result.assert_exit_code()`, `assert_success()`, `reraise()` | testing-utilities | +79, `testing.py` | 11 | 2434 | 0.77 (23/30) | 0/11 | 4 / 4 / easy | 1 | **0.0 / 1.0** |
| `click-option-conflicts-with`: declarative mutually exclusive options | option-validation-rule | +87, `core.py` | 15 | 2434 | 0.63 (19/30) | 0/15 | 4 / 3 / medium | 1 | **0.0 / 1.0** |
| `click-choice-descriptions-completion`: per-value `Choice` descriptions in shell completion | shell-completion | +52, `types.py` | 13 | 2434 | 1.00 (23/23) | 0/13 | 4 / 4 / easy | 2 | **0.0 / 1.0** |

### 6.2 Run metrics

| metric | value |
|---|---|
| Candidates proposed | 12, across 8 archetypes |
| Built / accepted | 5 / 5. Backups were not needed. |
| Accepted on the first attempt | 4 / 5 |
| Repair rounds used | 1 |
| Mean mutation score | 0.79 |
| Simulated matrix (nop / oracle / oracle re-run) | 0.0 / 1.0 / 1.0 for all 5, with 0 flaky tests |
| Real Harbor matrix | all green; about 37–43 s per trial |
| Model calls | 12: 1 Opus ideation, 5 Sonnet builds, 1 repair, 5 reviews |
| Model cost | $2.38 in total: $0.63 for ideation, $0.17–$0.30 per build, about $0.04 per review |

One build had been started in an earlier attempt of this run that was stopped and
restarted with the corrected selection rule. It was killed before reporting its cost,
so its cost is not included.

### 6.3 Example of the repair loop

`choice-descriptions-completion` was specified during ideation to always add a
`descriptions` key to `Choice.to_info_dict()`. The agent implemented that spec and
openly reported that it broke the existing test
`tests/test_info_dict.py::test_parameter[Choice ParamType]`, which compares the info
dict exactly.

The probe rejected the attempt as a regression. In a 42-second repair round the agent:

* emitted the key only when descriptions are given,
* updated its own test, and
* rewrote requirement 7 of `instruction.md` to match.

The second attempt passed every gate. Backwards compatibility won over the original
spec, and the spec, tests and implementation stayed consistent.

### 6.4 Where the evidence is

| evidence | location |
|---|---|
| Dashboard | `runs/click-r1/report.html`; also `report.md` and `metrics.json` |
| Ideation | `runs/click-r1/ideation/`: raw response, all 12 candidates, the selection with backups and the overlap matrix. `selection.v1-superseded.json` is the superseded selection. |
| Per-candidate build | `runs/click-r1/candidates/<id>/`: build record, solution patch, instruction, feature tests |
| Per-candidate validation | `runs/click-r1/candidates/<id>/validation/attempt<N>/`: raw test results, grading reports, mutation manifest and summary, review verdict |
| Official Harbor trials | `runs/click-r1/harbor/<task>/{nop,oracle}/` |
| Model call logs | `runs/click-r1/llm/` |
| End-to-end smoke test | `runs/smoke-e2e/`: a hand-written toy task run through every non-LLM stage, including real Harbor |

---

## 7. Running it

```bash
python -m venv .venv
.venv/Scripts/pip install -e .                 # installs harbor==0.25.*
taskfactory doctor                             # git, docker, claude, harbor 0.25.x
taskfactory run --run-id my-run --parallel 2   # whole pipeline
taskfactory harbor --tasks tasks/              # official matrix on existing packages
taskfactory replay --run-id click-r1           # re-validate from artefacts, no model calls
taskfactory report --run-id click-r1           # rebuild the report
```

Useful options:

| option | default |
|---|---|
| `--model-ideate` | `opus` |
| `--model-build`, `--model-review` | `sonnet` |
| `--max-repairs` | 2 |
| `--mutants` | 30 |
| `--budget-per-call` (USD) | 6 |
| `--skip-harbor` | off |
| `--profile` | `profiles/click.toml` |

**Resource notes.** The reference run used 2 parallel builds on a 14 GB machine that started
with about 7 GB of memory commit free. On Windows with Docker Desktop, keep several GB free on the system drive: the
pagefile grows under the WSL VM's memory load, and a full drive takes the Docker engine
down.

---

## 8. Key design decisions

| decision | rationale |
|---|---|
| The agent is headless Claude Code, not raw completions | Implementing a feature is an agentic loop: read, edit, run, iterate. Claude Code provides that loop with tight tool allow-lists, and it authenticates with either a subscription or an API key. |
| The agent's only shell is `tf_test.py` (pytest in the task image, no network) | It cannot touch the network or the host. Its test results match the verifier's environment exactly. |
| The factory, not the model, extracts artefacts and derives F2P/P2P | Model self-reports are unreliable. The agent sometimes didn't run its tests against the base. Measured outcomes are ground truth. |
| The whole existing suite is used as P2P | It's the strongest regression signal and cheap: the full click suite runs in about 11 s. |
| Simulated trials first, then the real Harbor run | Simulation takes seconds and gives the per-test detail repair needs. The real `harbor run` is the final verdict. |
| Mutation testing only on lines the patch changed | It measures how well the tests pin down the feature, which a coverage figure would not. Surviving mutants make concrete repair evidence. |
| The novelty gate runs the tests on upstream `main` instead of asking a model | It's objective, and it catches features upstream added after the release. |
| The diversity rule is a per-file cap plus unique archetypes | It's simple, explainable and deterministic. Similarity scores from a model would not be. |
| One task per archetype | Different kinds of feature (types, validation, help, invocation, testing utilities, completion, terminal UI, API) need different skills from an agent. |

---

## 9. Limitations and future work

* **Scope.** This submission implements the coding-task factory (Track 1). The
  multimodal and synthetic-image tasks mentioned in the idea submission are **not**
  implemented.
* **Difficulty.** The reviewer rated the tasks 3 easy and 2 medium. A difficulty
  target could be added to ideation, for example multi-file features or cross-cutting
  behaviour. A strong-agent calibration pass could also be added: run a real agent
  through Harbor and reject tasks it solves trivially.
* **Spec review is LLM-judged.** It complements the executable gates but cannot prove
  fairness. A stronger check would be to have an independent agent implement the
  feature from `instruction.md` alone and require it to pass the hidden tests.
* **Mutation thresholds.** The minimum score is 0.5. `option-conflicts-with` scored
  0.63: some error-message and boolean-operator mutants survived. A higher bar is easy
  to set but costs more repair rounds.
* **Novelty only checks upstream `main`.** Open pull requests and forks are not
  checked.
* **Python and pytest only.** See the next section.
* **Network at build time.** The task Dockerfile fetches the base commit from GitHub.
  For air-gapped use, vendor a source tarball into `environment/`.

### Extending to zod / jsoncpp (non-Python repositories)

Only four pieces are tied to pytest:

1. `tf_report.py`, the per-test result recorder,
2. the `test_cmd` in the profile,
3. `mutate.py`, which uses Python AST operators, and
4. the `tf_test.py` shim the agent uses.

A repository with another test runner would use these instead:

* **Result recording.** Add a JUnit-XML results adapter. Vitest (zod) and CTest or
  GoogleTest (jsoncpp) can both emit JUnit XML, and `grade.py` already works on
  generic node-id → outcome maps.
* **Profile.** Set `language`, `install_cmd`, `test_cmd` and `test_dir` in a new
  profile.
* **Mutation testing.** Swap in a language-specific mutator (for example Stryker for
  TypeScript or Mull for C++), or fall back to a line-deletion mutator on the diff.

Ideation, selection, build and repair, packaging, the Harbor runner and the report are
language-neutral already.
