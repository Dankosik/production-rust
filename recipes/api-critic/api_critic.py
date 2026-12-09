#!/usr/bin/env python3
"""Run a single-shot cold-context Session 0 API & type critique on a Rust crate's `src/`.

Combines a 0-token deterministic public-surface pre-check (glob re-exports, `&'static str`
error tuples, `{:?}` Debug leaks inside `#[error(...)]`, missing `#[non_exhaustive]`, adjacent
same-type params, `pub async fn` on call-time operations, and S0 logic loops) with one
read-only model call (`0` tools) using `.agents/skills/rust-coder/references/api-critic.md`.

Supports FreeHand, Claude Code, Codex, or custom CLI via `API_CRITIC_CMD`. Stdlib only.

Usage:
    api_critic.py [CRATE_DIR] [--contract FILE] [--brownfield] [--check-only]
                  [--rubric FILE] [--effort LEVEL] [--timeout SEC]
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_RUBRICS = (
    ".agents/skills/rust-coder/references/api-critic.md",
    "skills/rust-coder/references/api-critic.md",
)
MAX_TOTAL_CHARS = 32_000
DEFAULT_TIMEOUT_S = 180

PUB_GLOB_RE = re.compile(r"^\s*pub\s+use\s+[^;]*::\*\s*;", re.MULTILINE)
ERROR_DEBUG_FMT_RE = re.compile(r"#\[error\([^)]*\{[^}]*:\?[^}]*\}")
PUB_ENUM_ERR_RE = re.compile(r"pub\s+enum\s+(\w*(?:Error|Rejection))\b")
STATIC_STR_VARIANT_RE = re.compile(r"\b(\w+)\s*\(\s*&'static\s+str\s*\)")
ASYNC_CALLTIME_RE = re.compile(
    r"pub\s+async\s+fn\s+(shutdown|close|seal|flush_now|refresh_now|drain)\b"
)
LOOP_KW_RE = re.compile(r"\bfor\s+[^;{\n]+\bin\b|\bwhile\s+[^{]+\{|\bloop\s*\{")
PUB_FN_SIG_RE = re.compile(
    r"pub(?:\([^)]*\))?\s+(?:const\s+)?(?:async\s+)?fn\s+(\w+)\s*(?:<[^>]*>)?\s*\(([^)]*)\)",
    re.DOTALL,
)
SCALAR_LIKE = frozenset(
    {
        "usize",
        "isize",
        "u8",
        "u16",
        "u32",
        "u64",
        "u128",
        "i8",
        "i16",
        "i32",
        "i64",
        "i128",
        "f32",
        "f64",
        "bool",
        "&str",
        "&'a str",
        "&'_ str",
        "String",
        "Duration",
    }
)


def _strip_cfg_test(text: str) -> str:
    return text.split("#[cfg(test)]", 1)[0]


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _parse_param_types(params: str) -> list[tuple[str, str]]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in params:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        tail = "".join(buf).strip()
        if tail:
            parts.append(tail)

    out: list[tuple[str, str]] = []
    for part in parts:
        if "self" in part.split(":")[0] or ":" not in part:
            continue
        name, ty = part.split(":", 1)
        name = name.strip().removeprefix("mut ").strip()
        ty_norm = " ".join(ty.strip().split())
        out.append((name, ty_norm))
    return out


def audit_surface(crate_dir: Path, *, brownfield: bool = False) -> tuple[int, list[str]]:
    """Run 0-token deterministic surface checks on `src/*.rs`."""
    src_dir = crate_dir / "src"
    if not src_dir.is_dir():
        sys.exit(f"api-critic: no src/ directory found in {crate_dir}")
    files = sorted(p for p in src_dir.rglob("*.rs") if p.name != "tests.rs")
    if not files:
        sys.exit(f"api-critic: no production .rs files under {src_dir}")

    total_loc = 0
    warnings: list[str] = []
    for path in files:
        rel = path.relative_to(crate_dir).as_posix()
        prod = _strip_cfg_test(path.read_text(encoding="utf-8", errors="replace"))
        total_loc += sum(
            1 for line in prod.splitlines() if line.strip() and not line.strip().startswith("//")
        )

        for match in PUB_GLOB_RE.finditer(prod):
            warnings.append(f"{rel}:{_line_of(prod, match.start())}: pub glob re-export (`pub use ...::*`)")

        for match in ERROR_DEBUG_FMT_RE.finditer(prod):
            warnings.append(
                f"{rel}:{_line_of(prod, match.start())}: Debug format `{{...:?}}` inside #[error(...)] — implement Display instead"
            )

        for match in PUB_ENUM_ERR_RE.finditer(prod):
            enum_name = match.group(1)
            ln = _line_of(prod, match.start())
            prefix = prod[max(0, match.start() - 260) : match.start()]
            if "#[non_exhaustive]" not in prefix:
                warnings.append(f"{rel}:{ln}: `pub enum {enum_name}` missing #[non_exhaustive]")
            brace_open = prod.find("{", match.end())
            if brace_open != -1:
                depth = 0
                end = brace_open
                for idx in range(brace_open, len(prod)):
                    if prod[idx] == "{":
                        depth += 1
                    elif prod[idx] == "}":
                        depth -= 1
                        if depth == 0:
                            end = idx
                            break
                body = prod[brace_open:end]
                for sm in STATIC_STR_VARIANT_RE.finditer(body):
                    warnings.append(
                        f"{rel}:{_line_of(prod, brace_open + sm.start())}: `{enum_name}::{sm.group(1)}(&'static str)` stringly error variant"
                    )

        for match in ASYNC_CALLTIME_RE.finditer(prod):
            warnings.append(
                f"{rel}:{_line_of(prod, match.start())}: `pub async fn {match.group(1)}` — if call-time work/sealing is required, use `pub fn -> impl Future + Send + use<...>`"
            )

        for match in PUB_FN_SIG_RE.finditer(prod):
            if prod[match.start() : match.start() + 4] == "pub(":
                continue
            fn_name, params_raw = match.group(1), match.group(2)
            params = _parse_param_types(params_raw)
            for (n1, t1), (n2, t2) in itertools.pairwise(params):
                if t1 == t2 and t1 in SCALAR_LIKE:
                    warnings.append(
                        f"{rel}:{_line_of(prod, match.start())}: `pub fn {fn_name}` has adjacent same-type params `{n1}: {t1}, {n2}: {t2}` — consider a named struct"
                    )
                    break

        if not brownfield:
            for match in LOOP_KW_RE.finditer(prod):
                warnings.append(
                    f"{rel}:{_line_of(prod, match.start())}: loop `{match.group(0).strip()}` inside Zero-Logic Session 0 skeleton"
                )

    return total_loc, warnings


def _read_surface_files(crate_dir: Path) -> str:
    src_dir = crate_dir / "src"
    files = sorted(p for p in src_dir.rglob("*.rs") if p.name != "tests.rs")
    files.sort(key=lambda p: (0 if p.name == "lib.rs" else 1, p.as_posix()))

    parts: list[str] = []
    used = 0
    for path in files:
        rel = path.relative_to(crate_dir).as_posix()
        prod = _strip_cfg_test(path.read_text(encoding="utf-8", errors="replace")).rstrip()
        if not prod:
            continue
        numbered = "\n".join(f"{i:4d}: {line}" for i, line in enumerate(prod.splitlines(), 1))
        block = f"### `{rel}`\n```rust\n{numbered}\n```\n"
        if used + len(block) > MAX_TOTAL_CHARS:
            remaining = max(0, MAX_TOTAL_CHARS - used)
            if remaining > 400:
                parts.append(block[:remaining] + "\n... [truncated]\n```\n")
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


def _find_repo_root(start: Path) -> Path:
    proc = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    return start.resolve()


def _resolve_rubric(repo: Path, crate_dir: Path, explicit: Path | None) -> Path:
    if explicit:
        return explicit.resolve()
    for root in (repo, crate_dir):
        for rel in DEFAULT_RUBRICS:
            cand = root / rel
            if cand.is_file():
                return cand
    sys.exit(f"api-critic: rubric not found at {DEFAULT_RUBRICS[0]} (pass --rubric FILE)")


def _resolve_agent_cmd(effort: str, tmp_dir: Path) -> tuple[str, list[str], dict[str, str | None], Path | None]:
    if override := os.environ.get("API_CRITIC_CMD", "").strip():
        return "custom", shlex.split(override), {}, None

    session = os.environ.get("FREEHAND_SESSION")
    agent = os.environ.get("API_CRITIC_AGENT", "").strip().lower()
    if not agent:
        if session:
            agent = "freehand"
        elif os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
            agent = "claude"
        elif os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SANDBOX"):
            agent = "codex"
        elif shutil.which("freehand"):
            agent = "freehand"
        elif shutil.which("claude"):
            agent = "claude"
        elif shutil.which("codex"):
            agent = "codex"
        else:
            sys.exit("api-critic: no supported agent CLI found (set API_CRITIC_AGENT or API_CRITIC_CMD)")

    model = os.environ.get("API_CRITIC_MODEL", "").strip()
    if agent == "freehand":
        if not shutil.which("freehand"):
            sys.exit("api-critic: `freehand` not found on PATH")
        if session and not model:
            cfg = Path(session) / "config.json"
            if cfg.is_file():
                model = str(json.loads(cfg.read_text(encoding="utf-8")).get("model") or "")
        flags: list[str] = []
        if model:
            flags += ["--model", model]
        if effort:
            flags += ["--effort", effort]
        return "freehand", ["freehand", *flags, "--json", "-p", "-"], {"FREEHAND_SESSION": None}, None

    if agent == "claude":
        if not shutil.which("claude"):
            sys.exit("api-critic: `claude` not found on PATH")
        flags = ["-p", "--tools", "", "--no-session-persistence"]
        if model:
            flags += ["--model", model]
        if effort:
            flags += ["--effort", effort]
        env_overrides: dict[str, str | None] = {"CLAUDECODE": None, "CLAUDE_CODE_ENTRYPOINT": None}
        return "claude", ["claude", *flags], env_overrides, None

    if agent == "codex":
        if not shutil.which("codex"):
            sys.exit("api-critic: `codex` not found on PATH")
        reply_file = tmp_dir / "codex-reply.md"
        flags = ["exec", "-s", "read-only", "--ephemeral", "-o", str(reply_file)]
        if model:
            flags += ["-m", model]
        if effort:
            flags += ["-c", f'model_reasoning_effort="{effort}"']
        return "codex", ["codex", *flags, "-"], {}, reply_file

    sys.exit(f"api-critic: unsupported API_CRITIC_AGENT={agent!r} (expected freehand|claude|codex or API_CRITIC_CMD)")


def _parse_freehand_jsonl(raw: str) -> str:
    deltas: list[str] = []
    summary = ""
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("type") == "text" and isinstance(obj.get("delta"), str):
            deltas.append(obj["delta"])
        elif obj.get("type") == "result" and isinstance(obj.get("summary"), str):
            summary = obj["summary"]
    return "".join(deltas).strip() or summary.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a 0-token surface check + single-shot cold Session 0 API critique.")
    parser.add_argument("crate_dir", nargs="?", type=Path, default=Path.cwd(), help="Crate directory containing src/ (default: cwd)")
    parser.add_argument("--contract", type=Path, default=None, help="Optional task contract / spec file")
    parser.add_argument("--rubric", type=Path, default=None, help=f"Path to rubric (default: {DEFAULT_RUBRICS[0]})")
    parser.add_argument("--effort", default=os.environ.get("API_CRITIC_EFFORT", "high"))
    parser.add_argument("--brownfield", action="store_true", help="Brownfield public-seam mode (skip greenfield S0 loop check)")
    parser.add_argument("--check-only", action="store_true", help="Run only the 0-token deterministic surface pre-check (no LLM call)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    args = parser.parse_args()

    crate_dir = args.crate_dir.resolve()
    loc, warnings = audit_surface(crate_dir, brownfield=args.brownfield)
    if args.check_only:
        if not warnings:
            print(f"OK — 0 mechanical surface warnings ({loc} LOC).")
            return 0
        print(f"Surface pre-check ({loc} LOC): {len(warnings)} warning(s):")
        for w in warnings:
            print(f"- {w}")
        return 1

    repo = _find_repo_root(crate_dir)
    rubric_path = _resolve_rubric(repo, crate_dir, args.rubric)
    rubric = rubric_path.read_text(encoding="utf-8")
    task_text = args.contract.resolve().read_text(encoding="utf-8") if args.contract else ""
    cargo_toml = (crate_dir / "Cargo.toml").read_text(encoding="utf-8") if (crate_dir / "Cargo.toml").is_file() else ""
    surface = _read_surface_files(crate_dir)
    mech_block = "\n".join(f"- {w}" for w in warnings) if warnings else "None (0 deterministic surface warnings)."
    bf_note = (
        "\nNote: Brownfield public-seam evolution. Flag unintended breakage to untouched public APIs or untouched files.\n"
        if args.brownfield
        else ""
    )

    payload = (
        f"{rubric}\n{bf_note}\n"
        f"## Task Contract\n\n{task_text or '(not provided — review from Cargo.toml, doc comments, and src/ types)'}\n\n"
        f"## Cargo.toml\n```toml\n{cargo_toml.strip()}\n```\n\n"
        f"## Deterministic Pre-Check Findings (0-token)\n{mech_block}\n\n"
        f"## Proposed Public Surface (`src/`)\n\n{surface}\n\n"
        "Respond directly with your critique using the exact bullet format above (or literal `LGTM — no public API defects.`). "
        "Do NOT call any tools or edit any files."
    )

    with tempfile.TemporaryDirectory(prefix="api-critic-") as tmp:
        tmp_dir = Path(tmp)
        agent, cmd, env_overrides, reply_file = _resolve_agent_cmd(args.effort, tmp_dir)
        child_env = os.environ.copy()
        for key, val in env_overrides.items():
            if val is None:
                child_env.pop(key, None)
            else:
                child_env[key] = val
        started = time.monotonic()
        proc = subprocess.run(
            cmd,
            input=payload,
            cwd=tmp_dir,
            env=child_env,
            text=True,
            capture_output=True,
            timeout=args.timeout,
            check=False,
        )
        elapsed_s = round(time.monotonic() - started, 1)
        if proc.returncode != 0:
            sys.stderr.write(proc.stderr or proc.stdout or f"api-critic ({agent}): exited {proc.returncode}\n")
            return proc.returncode
        if agent == "freehand":
            critique = _parse_freehand_jsonl(proc.stdout)
        elif reply_file and reply_file.is_file():
            critique = reply_file.read_text(encoding="utf-8").strip()
        else:
            critique = proc.stdout.strip()

    sys.stderr.write(f"api-critic ({agent}, {elapsed_s}s, {loc} LOC, {len(warnings)} mech warning(s)):\n")
    sys.stdout.write(critique + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
