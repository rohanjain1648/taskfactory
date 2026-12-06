"""Orchestration: prepare -> ideate -> select -> (build -> validate -> repair)* -> package -> harbor -> report."""

from __future__ import annotations

import difflib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import build as build_mod
from . import validate as val
from .config import RunConfig
from .docker_env import ensure_image
from .harbor_run import harbor_version, run_matrix
from .ideate import ideate, save_selection, select_diverse
from .llm import ClaudeCodeBackend
from .mutate import mutation_test
from .package import task_name, write_package
from .repo import code_digest, ensure_clone, upstream_changes, upstream_head
from .util import log, read_json, write_json, write_text


# --------------------------------------------------------------------------- prepare
def prepare(cfg: RunConfig) -> dict:
    p = cfg.profile
    ensure_clone(p, cfg.base_clone)
    up_sha = upstream_head(p, cfg.base_clone)
    image = ensure_image(p, cfg.workspace / "build")
    up_image = ensure_image(p, cfg.workspace / "build", commit=up_sha)
    digest = code_digest(p, cfg.base_clone)
    upstream = upstream_changes(p, cfg.base_clone, up_sha)
    write_text(cfg.run_dir / "context" / "digest.md", digest)
    write_text(cfg.run_dir / "context" / "upstream_changes.md", upstream)
    info = {"base_commit": p.base_commit, "base_ref": p.base_ref, "image": image,
            "upstream_ref": p.upstream_ref, "upstream_commit": up_sha, "upstream_image": up_image,
            "harbor_version": harbor_version()}
    write_json(cfg.run_dir / "context" / "prepare.json", info)
    log.info("prepared: base %s (%s), upstream %s %s", p.base_ref, p.base_commit[:12], p.upstream_ref, up_sha[:12])
    return info


# --------------------------------------------------------------------------- per candidate
_print_lock = threading.Lock()


def _describe_survivors(art, work: Path, survived: list[str], limit: int = 6) -> str:
    mdir = work / "mutation"
    manifest = read_json(mdir / "manifest.json", {}) or {}
    chunks = []
    for mid in survived[:limit]:
        entry = manifest.get("mutants", {}).get(mid)
        if not entry:
            continue
        ident = (mdir / "identity" / entry["file"]).read_text(encoding="utf-8").splitlines()
        mut = (mdir / entry["path"]).read_text(encoding="utf-8").splitlines()
        diff = list(difflib.unified_diff(ident, mut, lineterm="", n=1))[2:12]
        chunks.append(f"[{entry['op']} in {entry['file']}]\n" + "\n".join(diff))
    return "\n".join(chunks)


def run_gates(cfg: RunConfig, llm: ClaudeCodeBackend | None, art, ctx: dict, work: Path, final: bool) -> val.Validation:
    v = val.Validation()
    if art.problems:
        v.problems = list(art.problems)
        return v
    v = val.probe(cfg, art, ctx["image"], work / "probe")
    if v.problems:
        return v
    v = val.matrix(cfg, art, ctx["image"], work / "matrix", v)
    if v.problems:
        return v
    v = val.novelty(cfg, art, ctx["upstream_image"], ctx["upstream_commit"], work / "novelty", v)
    if v.problems:
        v.evidence["fatal"] = "novelty"
        return v
    if llm is not None:
        v = val.review(cfg, llm, art, work, v)
    mut = mutation_test(cfg, art, ctx["image"], v.f2p, work, cfg.mutants_per_task)
    v.evidence.update({"mutation_score": mut.get("score"), "mutants": mut.get("mutants"),
                       "mutants_killed": mut.get("killed")})
    score = mut.get("score")
    if score is not None and score < val.MIN_MUTATION_SCORE:
        msg = (f"feature tests are too weak: only {mut['killed']}/{mut['mutants']} deliberately broken versions of "
               f"your implementation were detected. Add assertions so tests fail on mutants like:\n"
               + _describe_survivors(art, work, mut.get("survived", [])))
        v.problems.append(msg)
    v.ok = not v.problems
    return v


def process_candidate(cfg: RunConfig, llm: ClaudeCodeBackend | None, cand: dict, ctx: dict, replay: bool = False) -> dict:
    cid = cand["id"]
    t0 = time.time()
    work_root = cfg.candidates_dir / cid / "validation"
    history = []
    try:
        art = build_mod.load(cfg, cid) if replay else build_mod.start_build(cfg, llm, cand, ctx["image"])
        attempts = 0 if replay else cfg.max_repairs
        for attempt in range(attempts + 1):
            work = work_root / f"attempt{attempt}"
            v = run_gates(cfg, llm, art, ctx, work, final=attempt == attempts)
            val.record(work, v)
            history.append({"attempt": attempt, "ok": v.ok, "problems": v.problems, "evidence": v.evidence})
            if v.ok or v.evidence.get("fatal") or attempt == attempts:
                break
            log.info("[%s] repair %d: %s", cid, attempt + 1, " | ".join(p[:120] for p in v.problems))
            art = build_mod.repair(cfg, llm, art, v.problems, attempt + 1)
    except Exception as exc:  # keep the factory running; record the failure
        log.exception("[%s] crashed", cid)
        history.append({"attempt": len(history), "ok": False, "problems": [f"factory exception: {exc!r}"], "evidence": {}})
        v, art = val.Validation(problems=[repr(exc)]), None

    result = {"id": cid, "title": cand.get("title"), "archetype": cand.get("archetype"),
              "accepted": bool(v.ok), "attempts": len(history), "history": history,
              "seconds": round(time.time() - t0), "cost_usd": round(getattr(art, "cost_usd", 0.0), 3)}
    if v.ok and art is not None:
        dest = cfg.out_dir / task_name(cfg, cid)
        write_package(cfg, art, dest, v.f2p, v.p2p, evidence=v.evidence)
        result.update({"task_dir": str(dest), "f2p": len(v.f2p), "p2p": len(v.p2p), "evidence": v.evidence})
    write_json(cfg.candidates_dir / cid / "result.json", result)
    with _print_lock:
        log.info("[%s] %s after %d attempt(s), %ss", cid, "ACCEPTED" if v.ok else "REJECTED", len(history), result["seconds"])
    return result


# --------------------------------------------------------------------------- whole run
def generate(cfg: RunConfig, llm: ClaudeCodeBackend, ctx: dict) -> list[dict]:
    p = cfg.profile
    sel_path = cfg.run_dir / "ideation" / "selection.json"
    if sel_path.exists():
        sel = read_json(sel_path)
        selected, backups = sel["selected"], sel["backups"]
        log.info("reusing existing ideation selection (%d + %d backups)", len(selected), len(backups))
    else:
        digest = (cfg.run_dir / "context" / "digest.md").read_text(encoding="utf-8")
        upstream = (cfg.run_dir / "context" / "upstream_changes.md").read_text(encoding="utf-8")
        cands = ideate(cfg, llm, digest, upstream)
        selected, backups, rejected = select_diverse(cands, p.archetypes, p.n_tasks, p.source_dirs)
        save_selection(cfg.run_dir, selected, backups, rejected)
        log.info("selected: %s", ", ".join(f"{c['id']} [{c['archetype']}]" for c in selected))

    results: dict[str, dict] = {}
    for c in selected + backups:
        r = read_json(cfg.candidates_dir / c["id"] / "result.json")
        if r:
            results[c["id"]] = r  # resume support
    queue = [c for c in selected if c["id"] not in results]
    spare = [c for c in backups if c["id"] not in results]

    def accepted() -> int:
        return sum(1 for r in results.values() if r.get("accepted"))

    with ThreadPoolExecutor(max_workers=cfg.parallel) as pool:
        futures = {pool.submit(process_candidate, cfg, llm, c, ctx): c for c in queue}
        while futures:
            done = next(iter(f for f in list(futures) if f.done()), None)
            if done is None:
                time.sleep(2)
                continue
            c = futures.pop(done)
            results[c["id"]] = done.result()
            in_flight = len(futures)
            if accepted() + in_flight < p.n_tasks and spare:
                nxt = spare.pop(0)
                log.info("replacing rejected %s with backup %s [%s]", c["id"], nxt["id"], nxt["archetype"])
                futures[pool.submit(process_candidate, cfg, llm, nxt, ctx)] = nxt
    write_json(cfg.run_dir / "results.json", list(results.values()))
    return list(results.values())


def harbor_validate(cfg: RunConfig, results: list[dict]) -> list[dict]:
    for r in results:
        if not r.get("accepted"):
            continue
        task_dir = Path(r["task_dir"])
        r["harbor"] = run_matrix(task_dir, cfg.run_dir / "harbor" / task_dir.name)
        write_json(cfg.candidates_dir / r["id"] / "result.json", r)
    write_json(cfg.run_dir / "results.json", results)
    return results
