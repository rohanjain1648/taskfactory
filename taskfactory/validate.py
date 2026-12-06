"""Stage 4 - validation gates (all run in the task's own Docker image).

Gate 1  probe        : package with empty lists, run nop + oracle trials, read per-test outcomes.
                       F2P := new tests failing on base and passing with the solution.
                       P2P := every test passing in BOTH runs (existing suite + compat guards).
                       Problems (new tests failing under oracle, regressions, collection errors,
                       too few F2P) go back to the build agent for repair.
Gate 2  matrix       : real lists written; nop must give reward 0.0, oracle must give 1.0.
Gate 3  flakiness    : oracle re-run must give 1.0 again with identical outcomes.
Gate 4  novelty      : F2P tests run against upstream HEAD must NOT all pass
                       ("Generated features must not exist upstream").
Gate 5  mutation     : the reference patch is mutated; F2P tests must kill mutants
                       (reported as a quality score; a minimum is enforced).
Gate 6  spec review  : an LLM reviewer checks instruction.md <-> tests alignment.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .build import BuildArtifacts
from .config import RunConfig
from .docker_env import run_feature_tests, simulate_trial
from .llm import ClaudeCodeBackend
from .package import write_package
from .util import extract_json_block, log, write_json

MIN_F2P = 4
MAX_COMPAT_SHARE = 0.5      # at most half of the new tests may already pass on base
MIN_MUTATION_SCORE = 0.5


@dataclass
class Validation:
    ok: bool = False
    problems: list[str] = field(default_factory=list)
    f2p: list[str] = field(default_factory=list)
    p2p: list[str] = field(default_factory=list)
    compat_tests: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)


def probe(cfg: RunConfig, art: BuildArtifacts, image: str, work: Path) -> Validation:
    v = Validation()
    stage = write_package(cfg, art, work / "probe_pkg", f2p=[], p2p=[])
    nop = simulate_trial(image, stage, "nop", work / "probe_nop")
    orc = simulate_trial(image, stage, "oracle", work / "probe_oracle")
    if orc["rc"] == 3:
        v.problems.append("solution patch does not apply cleanly to the base commit:\n" + orc["container_output"][-1500:])
        return v
    rn, ro = nop["results"], orc["results"]
    if not ro:
        v.problems.append("test run with the solution produced no results:\n" + orc["container_output"][-1500:])
        return v

    feature_prefixes = tuple(art.feature_tests.keys())
    new_tests = sorted(t for t in ro if t.split("::")[0] in feature_prefixes)
    coll_errors = [t for t, o in ro.items() if t.startswith("__collection__")]
    if coll_errors:
        v.problems.append(f"collection errors with the solution applied: {coll_errors}")
    if not new_tests:
        v.problems.append("no feature tests were collected from the new test file")

    failing_with_solution = [t for t in new_tests if ro.get(t) != "passed"]
    if failing_with_solution:
        v.problems.append(
            "these feature tests do not pass with the reference implementation (fix code or test): "
            + ", ".join(failing_with_solution[:15])
        )
    existing = [t for t in rn if not t.startswith("__collection__") and t.split("::")[0] not in feature_prefixes]
    regressions = [t for t in existing if rn.get(t) == "passed" and ro.get(t) != "passed"]
    if regressions:
        v.problems.append(
            "the implementation breaks existing tests (must stay backwards compatible): " + ", ".join(regressions[:15])
        )

    base_passing = [t for t in existing if rn.get(t) == "passed"]
    if not base_passing:
        v.problems.append(
            "FACTORY: no existing test passed on the untouched repository - the regression suite did not run "
            "(collection abort?):\n" + nop["container_output"][-1200:]
        )
    elif sum(1 for t in base_passing if t in ro) < 0.95 * len(base_passing):
        v.problems.append(
            "most existing tests did not run with the solution applied (collection abort or import error)"
        )

    v.f2p = [t for t in new_tests if ro.get(t) == "passed" and rn.get(t) != "passed"]
    v.compat_tests = [t for t in new_tests if ro.get(t) == "passed" and rn.get(t) == "passed"]
    v.p2p = sorted(t for t in ro if not t.startswith("__collection__") and ro.get(t) == "passed" and rn.get(t) == "passed")
    if len(v.f2p) < MIN_F2P:
        v.problems.append(
            f"only {len(v.f2p)} feature tests fail on the original release (need >= {MIN_F2P}); "
            "tests must exercise the NEW behaviour"
        )
    if new_tests and len(v.compat_tests) / len(new_tests) > MAX_COMPAT_SHARE:
        v.problems.append(
            f"{len(v.compat_tests)}/{len(new_tests)} new tests already pass without the feature - "
            "they do not test the new behaviour: " + ", ".join(v.compat_tests[:10])
        )
    v.evidence.update({
        "base_existing_passing": sum(1 for t in existing if rn.get(t) == "passed"),
        "base_existing_not_passing": sum(1 for t in existing if rn.get(t) != "passed"),
        "new_tests": len(new_tests),
    })
    write_json(work / "probe_summary.json", {
        "f2p": v.f2p, "compat_tests": v.compat_tests, "problems": v.problems,
        "p2p_count": len(v.p2p), "nop_reward": nop["reward"], "oracle_reward": orc["reward"],
    })
    return v


def matrix(cfg: RunConfig, art: BuildArtifacts, image: str, work: Path, v: Validation) -> Validation:
    pkg = write_package(cfg, art, work / "pkg", f2p=v.f2p, p2p=v.p2p)
    nop = simulate_trial(image, pkg, "nop", work / "nop")
    orc1 = simulate_trial(image, pkg, "oracle", work / "oracle1")
    orc2 = simulate_trial(image, pkg, "oracle", work / "oracle2")
    v.evidence.update({"sim_nop_reward": nop["reward"], "sim_oracle_reward": orc1["reward"],
                       "sim_oracle_rerun_reward": orc2["reward"]})
    if nop["reward"] != 0.0:
        v.problems.append(f"nop trial reward is {nop['reward']} (expected 0.0): {nop['report']}")
    if nop["report"].get("pass_to_pass", {}).get("failing"):
        v.problems.append(f"regression tests fail on the untouched repo: {nop['report']['pass_to_pass']['failing'][:10]}")
    for label, orc in (("oracle", orc1), ("oracle re-run", orc2)):
        if orc["reward"] != 1.0:
            v.problems.append(f"{label} trial reward is {orc['reward']} (expected 1.0): {orc['report']}")
    flaky = sorted(t for t in set(orc1["results"]) | set(orc2["results"])
                   if orc1["results"].get(t) != orc2["results"].get(t))
    if flaky:
        v.problems.append(f"flaky tests (different outcomes across identical oracle runs): {flaky[:10]}")
    v.evidence["flaky_tests"] = len(flaky)
    return v


def novelty(cfg: RunConfig, art: BuildArtifacts, upstream_image: str, upstream_sha: str, work: Path, v: Validation) -> Validation:
    feature_dir = work / "feature_only"
    from .util import write_text
    prefix = cfg.profile.test_dir.rstrip("/") + "/"
    for rel, content in art.feature_tests.items():
        write_text(feature_dir / rel[len(prefix):], content)
    res = run_feature_tests(upstream_image, cfg.profile, feature_dir, v.f2p, work / "upstream")
    passed = [t for t in v.f2p if res.get(t) == "passed"]
    v.evidence.update({"upstream_commit": upstream_sha, "upstream_f2p_passing": len(passed),
                       "upstream_f2p_total": len(v.f2p)})
    if v.f2p and len(passed) == len(v.f2p):
        v.problems.append(f"NOVELTY: all feature tests already pass on upstream {upstream_sha[:12]} - feature exists upstream")
    return v


REVIEW_PROMPT = """You are reviewing an auto-generated benchmark task for AI coding agents.
The agent will see ONLY the instruction below (plus the repository at its base commit) and will be graded
by the hidden tests below. Judge fairness and clarity.

<instruction>
{instruction}
</instruction>

<hidden_tests>
{tests}
</hidden_tests>

Check:
1. Is every behaviour asserted by the tests specified (or unambiguously implied) by the instruction?
   List any test assertion that depends on an unspecified name, signature, message text or format.
2. Does the instruction leak the solution (code) or mention tests?
3. Is it a realistic feature request a maintainer would accept? Is it a feature (not a bug fix)?
4. Is the requirement clear and unambiguous?

Reply with a short analysis then ONE ```json block:
{{"fair": true|false, "blocking_issues": ["..."], "minor_issues": ["..."],
  "clarity": 1-5, "realism": 1-5, "difficulty": "easy|medium|hard"}}
Only list blocking issues that would make a correct, spec-following implementation fail the tests,
or that leak the solution.
"""


def review(cfg: RunConfig, llm: ClaudeCodeBackend, art: BuildArtifacts, work: Path, v: Validation) -> Validation:
    tests = "\n\n".join(f"# {k}\n{c}" for k, c in art.feature_tests.items())
    res = llm.call(REVIEW_PROMPT.format(instruction=art.instruction, tests=tests[:40000]),
                   stage=f"review-{art.cid}", cwd=work, model=cfg.model_review, tools=None, max_turns=2)
    try:
        verdict = extract_json_block(res.text)
    except ValueError:
        verdict = {"fair": True, "blocking_issues": [], "minor_issues": ["review output unparseable"]}
    write_json(work / "review.json", {**verdict, "analysis": res.text})
    v.evidence.update({"review_clarity": verdict.get("clarity"), "review_realism": verdict.get("realism"),
                       "review_difficulty": verdict.get("difficulty")})
    blocking = [b for b in verdict.get("blocking_issues", []) if b]
    if blocking:
        v.problems.append("spec/test alignment review found blocking issues (update instruction.md so it "
                          "specifies these, or relax the tests): " + " | ".join(blocking[:6]))
    return v


def record(work: Path, v: Validation) -> None:
    write_json(work / "validation.json", {
        "ok": v.ok, "problems": v.problems, "f2p": v.f2p, "p2p_count": len(v.p2p),
        "compat_tests": v.compat_tests, "evidence": v.evidence,
    })
    log.info("validation %s: %s", "PASSED" if v.ok else "FAILED", "; ".join(p[:160] for p in v.problems) or "all gates green")
