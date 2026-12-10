"""Shared stdlib-only cold-agent CLI launcher for `cold_critic.py` and `revise.py`."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

AgentMode = Literal["read-only", "workspace-write"]

CLAUDE_RO_TOOLS = "Read,Glob,Grep,Bash"
CLAUDE_RO_ALLOWED = "Read,Glob,Grep,Bash(git diff:*),Bash(git status:*),Bash(git log:*),Bash(git show:*)"
CLAUDE_RW_TOOLS = "Read,Edit,Write,Glob,Grep,Bash"


@dataclass(frozen=True)
class AgentRunSpec:
    agent: str
    argv: list[str]
    env_overrides: dict[str, str | None]
    reply_file: Path | None


def freehand_session_defaults(session: str | None) -> tuple[str, str]:
    """Read `(model, reasoning_effort)` from `FREEHAND_SESSION/config.json` when present."""
    if not session:
        return "", ""
    cfg = Path(session) / "config.json"
    if not cfg.is_file():
        return "", ""
    try:
        settings = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "", ""
    model = str(settings.get("model") or "").strip()
    effort = str(settings.get("reasoning_effort") or "").strip()
    return model, effort


def _env_first(prefixes: Sequence[str], suffix: str) -> str:
    for prefix in prefixes:
        if val := os.environ.get(f"{prefix}_{suffix}", "").strip():
            return val
    return ""


def _detect_agent(prefixes: Sequence[str], label: str) -> str:
    if explicit := _env_first(prefixes, "AGENT").lower():
        return explicit
    if os.environ.get("FREEHAND_SESSION"):
        return "freehand"
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude"
    if os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SANDBOX"):
        return "codex"
    for candidate in ("freehand", "claude", "codex"):
        if shutil.which(candidate):
            return candidate
    env_hint = f"{prefixes[0]}_AGENT or {prefixes[0]}_CMD" if prefixes else "CRITIC_AGENT"
    sys.exit(f"{label}: no supported agent CLI found (set {env_hint})")


def resolve_agent_cmd(
    *,
    mode: AgentMode,
    label: str,
    env_prefixes: Sequence[str],
    cwd: Path,
    tmp_dir: Path,
    extra_dirs: Sequence[Path] = (),
    explicit_effort: str | None = None,
    default_effort: str | None = None,
) -> AgentRunSpec:
    """Resolve a cold agent CLI invocation with unified session inheritance and isolation."""
    if custom := _env_first(env_prefixes, "CMD"):
        argv = ["bash", "-lc", custom] if mode == "workspace-write" else shlex.split(custom)
        return AgentRunSpec("custom", argv, {}, None)

    agent = _detect_agent(env_prefixes, label)
    session = os.environ.get("FREEHAND_SESSION")
    model = _env_first(env_prefixes, "MODEL")
    effort = (explicit_effort or _env_first(env_prefixes, "EFFORT")).strip()

    if agent == "freehand":
        if not shutil.which("freehand"):
            sys.exit(f"{label}: `freehand` not found on PATH")
        sess_model, sess_effort = freehand_session_defaults(session)
        model = model or sess_model
        effort = effort or sess_effort or (default_effort or "")
        flags: list[str] = []
        if model:
            flags += ["--model", model]
        if effort:
            flags += ["--effort", effort]
        return AgentRunSpec("freehand", ["freehand", *flags, "-p", "-"], {"FREEHAND_SESSION": None}, None)

    effort = effort or (default_effort or "")
    if agent == "claude":
        if not shutil.which("claude"):
            sys.exit(f"{label}: `claude` not found on PATH")
        if mode == "read-only":
            flags = [
                "-p",
                "--permission-mode",
                "dontAsk",
                "--no-session-persistence",
                "--tools",
                CLAUDE_RO_TOOLS,
                "--allowedTools",
                CLAUDE_RO_ALLOWED,
            ]
        else:
            flags = [
                "-p",
                "--permission-mode",
                "acceptEdits",
                "--tools",
                CLAUDE_RW_TOOLS,
                "--allowedTools",
                CLAUDE_RW_TOOLS,
                "--no-session-persistence",
            ]
        for extra in extra_dirs:
            flags += ["--add-dir", str(extra)]
        if model:
            flags += ["--model", model]
        if effort:
            flags += ["--effort", effort]
        return AgentRunSpec(
            "claude",
            ["claude", *flags],
            {"CLAUDECODE": None, "CLAUDE_CODE_ENTRYPOINT": None},
            None,
        )

    if agent == "codex":
        if not shutil.which("codex"):
            sys.exit(f"{label}: `codex` not found on PATH")
        reply_file = tmp_dir / "codex-last-message.md"
        sandbox = "read-only" if mode == "read-only" else "workspace-write"
        flags = ["exec", "-s", sandbox, "--ephemeral", "-C", str(cwd), "-o", str(reply_file)]
        if mode == "workspace-write":
            for extra in extra_dirs:
                flags += ["--add-dir", str(extra)]
        if model:
            flags += ["-m", model]
        if effort:
            flags += ["-c", f'model_reasoning_effort="{effort}"']
        return AgentRunSpec("codex", ["codex", *flags, "-"], {}, reply_file)

    sys.exit(f"{label}: unsupported agent {agent!r} (expected freehand|claude|codex)")


def run_agent(
    spec: AgentRunSpec,
    prompt: str,
    *,
    cwd: Path,
    base_env: dict[str, str],
    timeout_s: int,
) -> tuple[int, str, str]:
    """Run the resolved cold agent and return `(returncode, reply_text, stderr_text)`."""
    child_env = dict(base_env)
    for key, val in spec.env_overrides.items():
        if val is None:
            child_env.pop(key, None)
        else:
            child_env[key] = val

    proc = subprocess.run(
        spec.argv,
        cwd=cwd,
        env=child_env,
        input=prompt,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    reply = ""
    if spec.reply_file is not None and spec.reply_file.is_file():
        reply = spec.reply_file.read_text(encoding="utf-8").strip()
    if not reply:
        reply = proc.stdout.strip()
    return proc.returncode, reply, proc.stderr
