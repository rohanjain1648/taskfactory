"""Gate 5 - mutation testing of the reference solution.

Mutants are generated ONLY on lines added/changed by the reference patch (so we
measure whether the *feature tests* pin down the *feature*), using classic AST
operators. Each mutant must make at least one fail_to_pass test fail ("killed").

An identity mutant (file round-tripped through ast.unparse) is run first; if the
tests do not pass on it, mutation results would be meaningless and are discarded.
"""

from __future__ import annotations

import ast
import copy
import random
import re
import shutil
from pathlib import Path

from .config import RunConfig
from .docker_env import docker_run
from .repo import make_working_copy
from .util import git, log, read_json, write_json, write_text

_CMP_SWAP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE,
             ast.LtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
_BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult,
             ast.Div: ast.Mult, ast.Mod: ast.Mult}


def changed_lines(patch: str) -> dict[str, set[int]]:
    """New-side line numbers of '+' lines, per .py file in a unified diff."""
    out: dict[str, set[int]] = {}
    current, line_no = None, 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = path[2:] if path.startswith("b/") else None
            if current and not current.endswith(".py"):
                current = None
            continue
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
        if m:
            line_no = int(m.group(1))
            continue
        if current is None or line.startswith("--- "):
            continue
        if line.startswith("+"):
            out.setdefault(current, set()).add(line_no)
            line_no += 1
        elif line.startswith(" "):
            line_no += 1
    return out


def _sites(tree: ast.AST, lines: set[int]) -> list[tuple[int, str]]:
    """Enumerate (node_index, operator) mutation sites on changed lines."""
    sites = []
    for idx, node in enumerate(ast.walk(tree)):
        ln = getattr(node, "lineno", None)
        if ln is None or ln not in lines:
            continue
        if isinstance(node, ast.Compare) and type(node.ops[0]) in _CMP_SWAP:
            sites.append((idx, "cmp"))
        elif isinstance(node, ast.BoolOp):
            sites.append((idx, "boolop"))
        elif isinstance(node, ast.BinOp) and type(node.op) in _BIN_SWAP:
            sites.append((idx, "binop"))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            sites.append((idx, "drop_not"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            sites.append((idx, "bool_const"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            sites.append((idx, "int_const"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value and len(node.value) < 200:
            sites.append((idx, "str_const"))
        elif isinstance(node, ast.Return) and node.value is not None:
            sites.append((idx, "return_none"))
        elif isinstance(node, (ast.If, ast.While)):
            sites.append((idx, "negate_cond"))
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.Expr, ast.Raise)) and not (
            isinstance(node, ast.Expr) and isinstance(getattr(node, "value", None), ast.Constant)
        ):
            sites.append((idx, "drop_stmt"))
    return sites


def _apply(tree: ast.AST, idx: int, op: str) -> ast.AST | None:
    tree = copy.deepcopy(tree)
    target = next(n for i, n in enumerate(ast.walk(tree)) if i == idx)
    if op == "cmp":
        target.ops[0] = _CMP_SWAP[type(target.ops[0])]()
    elif op == "boolop":
        target.op = ast.Or() if isinstance(target.op, ast.And) else ast.And()
    elif op == "binop":
        target.op = _BIN_SWAP[type(target.op)]()
    elif op == "drop_not":
        replacement = target.operand
        return _replace(tree, target, replacement)
    elif op == "bool_const":
        target.value = not target.value
    elif op == "int_const":
        target.value = target.value + 1
    elif op == "str_const":
        target.value = target.value + "_MUT" if len(target.value) > 1 else ""
    elif op == "return_none":
        target.value = ast.Constant(value=None)
    elif op == "negate_cond":
        target.test = ast.UnaryOp(op=ast.Not(), operand=target.test)
    elif op == "drop_stmt":
        return _replace(tree, target, ast.Pass())
    return tree


def _replace(tree: ast.AST, old: ast.AST, new: ast.AST) -> ast.AST:
    for parent in ast.walk(tree):
        for fname, value in ast.iter_fields(parent):
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if item is old:
                        value[i] = new
                        return tree
            elif value is old:
                setattr(parent, fname, new)
                return tree
    return tree


MUTRUN = r'''
import json, os, shutil, subprocess, sys
m = json.load(open("/mut/manifest.json"))
os.chdir(m["workdir"])
subprocess.run(["git", "apply", "--whitespace=nowarn", "/mut/solution.patch"], check=True)
subprocess.run(["cp", "-r", "/mut/feature/.", m["test_dir"] + "/"], check=True)
def run_tests():
    r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--color=no", *m["f2p"]],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    return r.returncode
results = {}
for mid, entry in m["mutants"].items():
    target = entry["file"]
    backup = "/tmp/orig_" + target.replace("/", "_")
    shutil.copy(target, backup)
    shutil.copy("/mut/" + entry["path"], target)
    try:
        rc = run_tests()
    except subprocess.TimeoutExpired:
        rc = -1
    shutil.copy(backup, target)
    results[mid] = rc
json.dump(results, open("/mut/results.json", "w"), indent=1)
'''


def mutation_test(cfg: RunConfig, art, image: str, f2p: list[str], work: Path, max_mutants: int) -> dict:
    p = cfg.profile
    mdir = work / "mutation"
    if mdir.exists():
        shutil.rmtree(mdir)
    solved = make_working_copy(cfg.base_clone, cfg.workspace / "mut" / art.cid, p.base_commit)
    write_text(mdir / "solution.patch", art.solution_patch)
    git("apply", "--whitespace=nowarn", str((mdir / "solution.patch").resolve()), cwd=solved)

    lines = changed_lines(art.solution_patch)
    all_sites = []
    for rel, lns in lines.items():
        if not rel.startswith(tuple(p.source_dirs)):
            continue
        src = (solved / rel).read_text(encoding="utf-8")
        tree = ast.parse(src)
        all_sites += [(rel, tree, idx, op) for idx, op in _sites(tree, lns)]
    rng = random.Random(f"{art.cid}-{p.base_commit}")
    rng.shuffle(all_sites)

    mutants: dict[str, dict] = {}
    seen: set[str] = set()
    identity_files = {}
    for rel, tree, idx, op in all_sites:
        if len(mutants) >= max_mutants:
            break
        if rel not in identity_files:
            identity_files[rel] = ast.unparse(tree)
        try:
            mutated = _apply(tree, idx, op)
            code = ast.unparse(mutated) if mutated is not None else None
        except Exception:
            continue
        if not code or code == identity_files[rel] or code in seen:
            continue
        seen.add(code)
        mid = f"m{len(mutants):03d}"
        write_text(mdir / mid / rel, code + "\n")
        mutants[mid] = {"file": rel, "path": f"{mid}/{rel}", "op": op}
    for rel, code in identity_files.items():
        write_text(mdir / "identity" / rel, code + "\n")
        mutants[f"identity::{rel}"] = {"file": rel, "path": f"identity/{rel}", "op": "identity"}

    prefix = p.test_dir.rstrip("/") + "/"
    for rel, content in art.feature_tests.items():
        write_text(mdir / "feature" / rel[len(prefix):], content)
    write_json(mdir / "manifest.json", {"workdir": p.workdir, "test_dir": p.test_dir, "f2p": f2p, "mutants": mutants})
    write_text(mdir / "mutrun.py", MUTRUN)
    shutil.rmtree(solved, ignore_errors=True)

    if not mutants:
        return {"mutants": 0, "killed": 0, "score": None, "note": "no mutation sites on changed lines"}
    log.info("[mutation] %s: running %d mutants", art.cid, len(mutants))
    rc, out = docker_run(image, "python /mut/mutrun.py", mounts={mdir: "/mut"}, timeout=3600)
    results = read_json(mdir / "results.json", {}) or {}
    identity_ok = all(results.get(k) == 0 for k in mutants if k.startswith("identity::"))
    real = {k: v for k, v in results.items() if not k.startswith("identity::")}
    killed = sorted(k for k, v in real.items() if v != 0)
    survived = sorted(k for k, v in real.items() if v == 0)
    by_op: dict[str, list[int]] = {}
    for k, v in real.items():
        s = by_op.setdefault(mutants[k]["op"], [0, 0])
        s[0] += v != 0
        s[1] += 1
    summary = {
        "mutants": len(real), "killed": len(killed), "survived": survived,
        "score": round(len(killed) / len(real), 3) if real and identity_ok else None,
        "identity_ok": identity_ok, "by_operator": by_op,
        "container_rc": rc, "container_output": out[-1500:] if rc else "",
    }
    write_json(mdir / "summary.json", summary)
    return summary
