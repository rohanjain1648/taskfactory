"""Repository ingestion: clone at the base commit, build a code digest, collect
upstream changes (for the novelty gate) and create isolated working copies."""

from __future__ import annotations

import ast
import shutil
import time
from pathlib import Path

from .config import Profile
from .util import CommandError, git, log, write_text

EXCLUDES = ["/tf_test.py", "/.taskfactory/", "__pycache__/", ".pytest_cache/"]


def net_git(*args: str, cwd: Path) -> str:
    """git over the network: HTTP/1.1 avoids flaky HTTP/2 stream resets on large packs."""
    return git("-c", "http.version=HTTP/1.1", "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=60",
               *args, cwd=cwd)


def _retry(fn, what: str, attempts: int = 4, delay: float = 5.0):
    for i in range(1, attempts + 1):
        try:
            return fn()
        except CommandError as exc:
            if i == attempts:
                raise
            log.warning("%s failed (attempt %d/%d), retrying in %.0fs: %s", what, i, attempts, delay,
                        exc.output.strip().splitlines()[-1:] or exc.rc)
            time.sleep(delay)
            delay *= 2


def ensure_clone(profile: Profile, dest: Path) -> Path:
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        log.info("cloning %s -> %s", profile.url, dest)

        def _clone() -> None:
            if dest.exists():  # partial clone from a failed attempt
                shutil.rmtree(dest, onerror=_force_remove)
            net_git("clone", "--quiet", profile.url, str(dest), cwd=dest.parent)

        _retry(_clone, f"clone {profile.url}")
    _retry(lambda: net_git("fetch", "--quiet", "--tags", "origin", cwd=dest), "fetch tags")
    git("checkout", "--quiet", "--detach", profile.base_commit, cwd=dest)
    head = git("rev-parse", "HEAD", cwd=dest).strip()
    if head != profile.base_commit:
        raise RuntimeError(f"base clone at {head}, expected {profile.base_commit}")
    if profile.base_ref:
        tag_sha = git("rev-list", "-n", "1", profile.base_ref, cwd=dest, check=False).strip()
        if tag_sha and tag_sha != profile.base_commit:
            log.warning("base_ref %s points to %s, not base_commit", profile.base_ref, tag_sha)
    return dest


def upstream_head(profile: Profile, clone: Path) -> str:
    _retry(lambda: net_git("fetch", "--quiet", "origin", profile.upstream_ref, cwd=clone), "fetch upstream")
    return git("rev-parse", "FETCH_HEAD", cwd=clone).strip()


def upstream_changes(profile: Profile, clone: Path, upstream_sha: str) -> str:
    """Everything upstream did after the base commit: commit subjects + changelog additions."""
    subjects = git("log", "--no-merges", "--format=- %s", f"{profile.base_commit}..{upstream_sha}", cwd=clone)
    changelog_add = ""
    if profile.changelog:
        diff = git("diff", f"{profile.base_commit}..{upstream_sha}", "--", profile.changelog, cwd=clone, check=False)
        changelog_add = "\n".join(
            line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")
        )
    return (
        f"## Upstream commits after base ({profile.base_commit[:12]}..{upstream_sha[:12]})\n"
        f"{subjects.strip() or '(none)'}\n\n## Changelog lines added upstream\n{changelog_add.strip() or '(none)'}\n"
    )


def _public_api(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return []
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            args = [a.arg for a in node.args.args]
            out.append(f"def {node.name}({', '.join(args)})")
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            methods = [
                n.name for n in node.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and (not n.name.startswith("_") or n.name == "__init__")
            ]
            bases = [ast.unparse(b) for b in node.bases]
            out.append(f"class {node.name}({', '.join(bases)}): {', '.join(methods[:25])}")
    return out


def code_digest(profile: Profile, clone: Path, changelog_lines: int = 120) -> str:
    """A compact, model-friendly map of the repository at the base commit."""
    parts = [f"# Repository {profile.org}/{profile.name} @ {profile.base_ref} ({profile.base_commit})\n"]
    for src in profile.source_dirs:
        for py in sorted((clone / src).rglob("*.py")):
            rel = py.relative_to(clone).as_posix()
            n_lines = sum(1 for _ in py.open(encoding="utf-8", errors="replace"))
            api = _public_api(py)
            parts.append(f"\n## {rel} ({n_lines} lines)")
            parts.extend(f"  {a}" for a in api[:60])
    tests = sorted((clone / profile.test_dir).rglob("test_*.py"))
    parts.append(f"\n## Test files ({len(tests)})")
    parts.extend(f"  {t.relative_to(clone).as_posix()}" for t in tests)
    if profile.changelog and (clone / profile.changelog).exists():
        head = (clone / profile.changelog).read_text(encoding="utf-8").splitlines()[:changelog_lines]
        parts.append(f"\n## {profile.changelog} (most recent releases, already implemented)\n" + "\n".join(head))
    return "\n".join(parts) + "\n"


def make_working_copy(base_clone: Path, dest: Path, commit: str) -> Path:
    """Fresh, isolated, LF-only working copy at ``commit`` (shares objects with the base clone)."""
    if dest.exists():
        shutil.rmtree(dest, onerror=_force_remove)
    dest.parent.mkdir(parents=True, exist_ok=True)
    git("clone", "--quiet", "--shared", "--no-checkout", str(base_clone), str(dest), cwd=dest.parent)
    git("config", "core.autocrlf", "false", cwd=dest)
    git("config", "core.eol", "lf", cwd=dest)
    git("checkout", "--quiet", "--detach", commit, cwd=dest)
    write_text(dest / ".git" / "info" / "exclude", "\n".join(EXCLUDES) + "\n")
    return dest


def normalize_line_endings(repo: Path) -> None:
    """Convert CRLF -> LF in every modified/untracked text file (Windows editors)."""
    changed = git("status", "--porcelain", "--untracked-files=all", cwd=repo).splitlines()
    for line in changed:
        rel = line[3:].strip().strip('"')
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        p = repo / rel
        if p.is_file():
            data = p.read_bytes()
            if b"\r\n" in data and b"\0" not in data:
                p.write_bytes(data.replace(b"\r\n", b"\n"))


def _force_remove(func, path, _exc):  # pragma: no cover - Windows read-only git objects
    import os
    import stat

    os.chmod(path, stat.S_IWRITE)
    func(path)
