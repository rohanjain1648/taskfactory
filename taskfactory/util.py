"""Small shared helpers: subprocess, files (always LF), templates, logging."""

from __future__ import annotations

import json
import logging
import os
import re
import string
import subprocess
import time
from pathlib import Path
from typing import Any, Iterable

TEMPLATES = Path(__file__).parent / "templates"

log = logging.getLogger("taskfactory")


def setup_logging(log_file: Path | None = None, verbose: bool = False) -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname).1s %(message)s", "%H:%M:%S")
    root = logging.getLogger("taskfactory")
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    sh = logging.StreamHandler()
    sh.setLevel(logging.DEBUG if verbose else logging.INFO)
    sh.setFormatter(fmt)
    root.addHandler(sh)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)
        root.addHandler(fh)


class CommandError(RuntimeError):
    def __init__(self, cmd: list[str], rc: int, output: str):
        super().__init__(f"command failed (rc={rc}): {' '.join(cmd)[:300]}\n{output[-3000:]}")
        self.cmd, self.rc, self.output = cmd, rc, output


def run(
    cmd: list[str],
    cwd: Path | str | None = None,
    check: bool = True,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess:
    """Run a command, capturing stdout+stderr together as UTF-8 text."""
    log.debug("$ %s", " ".join(str(c) for c in cmd)[:500])
    t0 = time.time()
    proc = subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        input=input_text,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )
    log.debug("  -> rc=%s in %.1fs", proc.returncode, time.time() - t0)
    if check and proc.returncode != 0:
        raise CommandError([str(c) for c in cmd], proc.returncode, proc.stdout or "")
    return proc


def git(*args: str, cwd: Path, check: bool = True) -> str:
    return run(["git", "-c", "core.autocrlf=false", *args], cwd=cwd, check=check).stdout


def write_text(path: Path, text: str, executable: bool = False) -> Path:
    """Write text with LF line endings (files end up inside Linux containers)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = text.replace("\r\n", "\n")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    if executable:
        try:
            os.chmod(path, 0o755)
        except OSError:
            pass
    return path


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data: Any) -> Path:
    return write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def render(template_name: str, **values: Any) -> str:
    """Render a ``string.Template`` file from taskfactory/templates (``$$`` = literal ``$``)."""
    tmpl = string.Template((TEMPLATES / template_name).read_text(encoding="utf-8"))
    return tmpl.substitute({k: str(v) for k, v in values.items()})


def slugify(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:max_len].rstrip("-") or "task"


def toml_value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(toml_value(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)  # JSON string escaping is valid TOML basic string


def chunks(items: list, n: int) -> Iterable[list]:
    for i in range(0, len(items), n):
        yield items[i : i + n]


def extract_json_block(text: str) -> Any:
    """Pull the last ```json fenced block (or the last {...}/[...] span) out of LLM text."""
    blocks = re.findall(r"```(?:json)?\s*\n(.*?)```", text, flags=re.S)
    for candidate in reversed(blocks):
        try:
            return json.loads(candidate)
        except ValueError:
            continue
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if 0 <= start < end:
            try:
                return json.loads(text[start : end + 1])
            except ValueError:
                pass
    raise ValueError("no JSON object found in model output")
