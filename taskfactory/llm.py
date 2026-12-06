"""LLM backend: Claude Code CLI in headless mode (``claude -p``).

Why Claude Code instead of raw completions: implementing a feature and writing
tests is an *agentic* job (read code, edit, run tests, iterate). Claude Code gives
us that loop with tight tool allow-lists, and it authenticates with either a Claude
subscription or ANTHROPIC_API_KEY, so judges can run the factory either way.

Every call is logged as JSON under <run_dir>/llm/ (prompt, result, cost, turns,
session id) for auditability and cost accounting.
"""

from __future__ import annotations

import itertools
import json
import os
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .util import log, run, write_json

# Tools the model must never use inside the factory (no network, no sub-agents).
ALWAYS_DENY = ["WebFetch", "WebSearch", "Task", "Agent", "NotebookEdit", "Skill"]
READ_ONLY_TOOLS = ["Read", "Glob", "Grep"]


@dataclass
class LLMResult:
    text: str
    session_id: str | None
    cost_usd: float
    num_turns: int
    is_error: bool
    duration_s: float
    raw: dict


class ClaudeCodeBackend:
    def __init__(self, log_dir: Path, budget_usd_per_call: float = 6.0):
        self.log_dir = log_dir
        self.budget = budget_usd_per_call
        self.exe = shutil.which("claude") or shutil.which("claude.cmd")
        if not self.exe:
            raise RuntimeError("Claude Code CLI not found on PATH (npm i -g @anthropic-ai/claude-code)")
        self._counter = itertools.count(1)
        self._lock = threading.Lock()
        self.total_cost = 0.0

    def call(
        self,
        prompt: str,
        *,
        stage: str,
        cwd: Path,
        model: str,
        tools: list[str] | None = None,
        max_turns: int = 40,
        system_append: str | None = None,
        resume: str | None = None,
        add_dirs: list[Path] | None = None,
        timeout: float = 3600,
    ) -> LLMResult:
        cmd = [
            self.exe, "-p",
            "--output-format", "json",
            "--model", model,
            "--max-turns", str(max_turns),
            # Do not load the operator's personal plugins / MCP servers / hooks:
            # the factory must behave identically on every machine.
            "--setting-sources", "project",
            "--strict-mcp-config",
            "--max-budget-usd", str(self.budget),
        ]
        deny = list(ALWAYS_DENY)
        if tools:
            cmd += ["--allowedTools", ",".join(tools)]
        else:
            deny += ["Bash", "Edit", "Write", "Read", "Glob", "Grep"]
        cmd += ["--disallowedTools", ",".join(deny)]
        if system_append:
            cmd += ["--append-system-prompt", system_append]
        if resume:
            cmd += ["--resume", resume]
        for d in add_dirs or []:
            cmd += ["--add-dir", str(d)]

        # Allow running from inside another Claude Code session (nested headless run).
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
        with self._lock:
            n = next(self._counter)
        t0 = time.time()
        proc = run(cmd, cwd=cwd, check=False, timeout=timeout, env=env, input_text=prompt)
        dt = time.time() - t0
        raw: dict
        try:
            raw = json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raw = {"is_error": True, "result": proc.stdout[-4000:], "parse_error": True}
        result = LLMResult(
            text=str(raw.get("result") or ""),
            session_id=raw.get("session_id"),
            cost_usd=float(raw.get("total_cost_usd") or 0.0),
            num_turns=int(raw.get("num_turns") or 0),
            is_error=bool(raw.get("is_error")) or proc.returncode != 0,
            duration_s=round(dt, 1),
            raw=raw,
        )
        with self._lock:
            self.total_cost += result.cost_usd
        write_json(
            self.log_dir / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(t0))}-{n:03d}-{stage}.json",
            {
                "stage": stage, "model": model, "cwd": str(cwd), "tools": tools,
                "max_turns": max_turns, "resume": resume, "prompt": prompt,
                "result": result.text, "session_id": result.session_id,
                "cost_usd": result.cost_usd, "num_turns": result.num_turns,
                "is_error": result.is_error, "duration_s": result.duration_s,
                "subtype": raw.get("subtype"), "returncode": proc.returncode,
            },
        )
        log.info(
            "[llm] %s model=%s turns=%s cost=$%.2f %.0fs%s",
            stage, model, result.num_turns, result.cost_usd, dt, " ERROR" if result.is_error else "",
        )
        return result
