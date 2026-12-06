"""Stage 2 - ideation: propose grounded feature candidates, then select a diverse set.

Variation strategy (deterministic, explainable):
  1. The model proposes ``n_candidates`` features, each tagged with an archetype
     from the profile's taxonomy, the files it will touch and its behaviour rules.
  2. Hard filters: known archetype, >= 3 behaviour rules, touches a source file.
  3. Greedy selection by score (realism + testability + novelty) under two
     diversity constraints: one task per archetype, and at most MAX_TASKS_PER_FILE
     selected tasks modifying any one source file (package __init__.py ignored).
     Constraints are relaxed (file cap first, then archetype) only if fewer than
     ``n_tasks`` candidates survive. Leftovers are kept as ordered backups that
     replace any task that later fails validation.
"""

from __future__ import annotations

from pathlib import Path

from .config import RunConfig
from .llm import READ_ONLY_TOOLS, ClaudeCodeBackend
from .util import extract_json_block, log, slugify, write_json, write_text

IDEATE_PROMPT = """You are the ideation stage of an automated *coding task factory*.
The working directory is a clone of {repo} checked out at release {base_ref} (commit {base_commit}).
Your job: propose {n} realistic NEW FEATURE development tasks for this repository. Each task will
later be implemented by a strong engineer (reference solution) and become a benchmark task for AI
coding agents, graded by hidden pytest tests.

Read the real code before proposing anything (use Read/Grep/Glob). Ground every idea in concrete
classes/functions that exist today.

HARD REQUIREMENTS for every candidate
- A *feature* (new capability or a deliberate change to existing behaviour). NOT a bug fix,
  refactor, typing, docs-only, performance or deprecation task.
- Must NOT already exist in this release and must NOT be something upstream already did after
  this release (see "Upstream changes" below) - pick genuinely new behaviour.
- Self-contained: implementable in roughly 30-250 lines of library code, touching 1-3 source files.
- Fully testable offline with pytest + click.testing.CliRunner: deterministic, no network,
  no real terminal, no timing/sleeps, no OS-specific behaviour.
- Backwards compatible by default: existing tests must keep passing (new behaviour is opt-in or
  only affects previously-unsupported inputs).
- Precisely specifiable: public names, signatures, defaults, output text and error messages can
  be pinned down in a requirements document so hidden tests are fair.
- Substantively different from the other candidates: different behaviour, rules or
  interactions - not renamings of the same idea.
- No security-exploit or credential-related features.

Spread candidates across these archetypes (each candidate gets exactly one):
{archetypes}

Upstream changes after this release (do NOT propose these or close variants):
{upstream}

Repository digest:
{digest}

OUTPUT: finish your reply with ONE fenced ```json block of this exact shape:
{{"candidates": [
  {{"id": "short-kebab-id",
    "title": "imperative one-line title",
    "archetype": "<one archetype from the list>",
    "summary": "2-4 sentences: what the user gets and why it is useful",
    "behaviour_rules": ["precise rule 1", "precise rule 2", "... (3-8 rules incl. edge cases + error cases)"],
    "public_api": "exact new/changed public API (names, parameters, defaults)",
    "files_touched": ["src/click/....py"],
    "test_plan": "what the hidden tests will exercise",
    "difficulty": "easy|medium|hard",
    "realism": 1-5, "testability": 1-5, "novelty": 1-5,
    "novelty_rationale": "why this is not already in the codebase or upstream"}}
]}}
"""


def ideate(cfg: RunConfig, llm: ClaudeCodeBackend, digest: str, upstream: str) -> list[dict]:
    p = cfg.profile
    prompt = IDEATE_PROMPT.format(
        repo=f"{p.org}/{p.name}", base_ref=p.base_ref, base_commit=p.base_commit,
        n=p.n_candidates, archetypes="\n".join(f"- {a}" for a in p.archetypes),
        upstream=upstream[:12000], digest=digest[:30000],
    )
    res = llm.call(prompt, stage="ideate", cwd=cfg.base_clone, model=cfg.model_ideate,
                   tools=READ_ONLY_TOOLS, max_turns=60)
    write_text(cfg.run_dir / "ideation" / "raw_response.md", res.text)
    data = extract_json_block(res.text)
    cands = data["candidates"] if isinstance(data, dict) else data
    write_json(cfg.run_dir / "ideation" / "candidates.json", cands)
    log.info("ideation produced %d candidates", len(cands))
    return cands


def _score(c: dict) -> float:
    def num(k: str) -> float:
        try:
            return float(c.get(k, 3))
        except (TypeError, ValueError):
            return 3.0
    return num("realism") + num("testability") + num("novelty")


MAX_TASKS_PER_FILE = 2  # at most this many selected tasks may modify the same source file


def _core_files(c: dict) -> set[str]:
    """Files a candidate changes, ignoring package __init__.py (re-exports are not real overlap)."""
    return {f for f in c.get("files_touched", []) if isinstance(f, str) and not f.endswith("__init__.py")}


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def select_diverse(cands: list[dict], archetypes: list[str], n: int, source_prefixes: list[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (selected, backups, rejected-with-reason)."""
    valid, rejected = [], []
    seen_ids = set()
    for c in cands:
        reason = None
        c["id"] = slugify(c.get("id") or c.get("title", "task"), 40)
        files = [f for f in c.get("files_touched", []) if isinstance(f, str)]
        if c.get("archetype") not in archetypes:
            reason = f"unknown archetype {c.get('archetype')!r}"
        elif len(c.get("behaviour_rules", [])) < 3:
            reason = "fewer than 3 behaviour rules (under-specified)"
        elif not any(f.startswith(tuple(source_prefixes)) for f in files):
            reason = "does not touch library source"
        elif c["id"] in seen_ids:
            reason = "duplicate id"
        if reason:
            rejected.append({**c, "reject_reason": reason})
        else:
            seen_ids.add(c["id"])
            valid.append(c)

    valid.sort(key=_score, reverse=True)
    selected: list[dict] = []

    def fits(c: dict, unique_archetype: bool, file_cap: int | None) -> bool:
        if c in selected:
            return False
        if unique_archetype and any(s["archetype"] == c["archetype"] for s in selected):
            return False
        if file_cap is not None:
            for f in _core_files(c):
                if sum(1 for s in selected if f in _core_files(s)) >= file_cap:
                    return False
        return True

    # Strictest pass first; relax the file cap, then the archetype rule, only if needed.
    for unique_archetype, file_cap in ((True, MAX_TASKS_PER_FILE), (True, None), (False, None)):
        for c in valid:
            if len(selected) >= n:
                break
            if fits(c, unique_archetype, file_cap):
                selected.append(c)
    backups = [c for c in valid if c not in selected]
    # Prefer backups whose archetype is not yet covered
    covered = {s["archetype"] for s in selected}
    backups.sort(key=lambda c: (c["archetype"] in covered, -_score(c)))
    return selected, backups, rejected


def diversity_matrix(tasks: list[dict]) -> list[list[float]]:
    """Pairwise file-overlap Jaccard (0 = disjoint) used as variation evidence in the report."""
    sets = [_core_files(t) for t in tasks]
    return [[round(_jaccard(a, b), 2) for b in sets] for a in sets]


def save_selection(run_dir: Path, selected: list[dict], backups: list[dict], rejected: list[dict]) -> None:
    write_json(run_dir / "ideation" / "selection.json",
               {"selected": selected, "backups": backups, "rejected": rejected,
                "file_overlap_matrix": diversity_matrix(selected)})
