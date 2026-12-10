#!/usr/bin/env python3
"""Run a 0-token pre-check + single-shot cold runtime/concurrency/boundary critique on a Rust crate's `src/`.

Mirrors `api_critic.py` for post-implementation / pre-freeze (`revise.py`) internal mechanics:
  1. 0-token deterministic pre-check (leftover `no_run` doctests in `src/lib.rs`, `pub use ...::*`,
     `Variant(&'static str)` error tuples, `{:?}` Debug leaks or `{source}` double-prints inside `#[error(...)]`,
     and Cargo-invisible nested `tests/*/Cargo.toml`).
  2. One read-only cold model call (`0` tools) using `mech-critic.md`, returning at most 4 proportional,
     surgical findings (or `LGTM — no runtime, concurrency, or boundary defects.`).

Supports FreeHand, Claude Code, Codex, or custom CLI via `MECH_CRITIC_CMD`. Stdlib only.

Usage:
    mech_critic.py [CRATE_DIR] [--contract FILE] [--brownfield] [--base REF]
                   [--check-only] [--rubric FILE] [--effort LEVEL] [--timeout SEC]
"""

from __future__ import annotations

import argparse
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

DEFAULT_RUBRIC = ".agents/skills/rust-coder/references/mech-critic.md"
FALLBACK_RUBRIC = "skills/rust-coder/references/mech-critic.md"
MAX_TOTAL_CHARS = 60_000
DEFAULT_TIMEOUT_S = 240

PUB_GLOB_RE = re.compile(r"^\s*pub\s+use\s+[^;]*::\*\s*;", re.MULTILINE)
NO_RUN_DOCTEST_RE = re.compile(r"^\s*//[/!]\s*`{3,}[^\n]*\bno_run\b", re.MULTILINE)
ERROR_DEBUG_FMT_RE = re.compile(r"#\[error\([^)]*\{[^}]*:\?[^}]*\}")
ERROR_SOURCE_FMT_RE = re.compile(r"#\[error\([^)]*\{source(?::[^}]*)?\}[^)]*\)\]")
PUB_ENUM_ERR_RE = re.compile(r"pub\s+enum\s+(\w*(?:Error|Rejection))\b")
STATIC_STR_VARIANT_RE = re.compile(r"\b(\w+)\s*\(\s*&'static\s+str\s*\)")


def _strip_cfg_test(text: str) -> str:
    return text.split("#[cfg(test)]", 1)[0]


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _find_repo_root(start: Path) -> Path:
    proc = _run_git(start, "rev-parse", "--show-toplevel")
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    return start.resolve()


def _default_base(repo: Path) -> str | None:
    if _run_git(repo, "rev-parse", "--verify", "-q", "origin/main").returncode == 0:
        proc = _run_git(repo, "merge-base", "origin/main", "HEAD")
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    proc = _run_git(repo, "rev-list", "--max-parents=0", "HEAD")
    return proc.stdout.strip().splitlines()[0] if proc.returncode == 0 and proc.stdout.strip() else None


def audit_precheck(crate_dir: Path, *, brownfield: bool = False) -> tuple[int, list[str]]:
    """Run 0-token deterministic post-implementation checks on `src/` and `tests/`."""
    src_dir = crate_dir / "src"
    if not src_dir.is_dir():
        sys.exit(f"mech-critic: no src/ directory found in {crate_dir}")
    files = sorted(p for p in src_dir.rglob("*.rs") if p.name != "tests.rs")
    if not files:
        sys.exit(f"mech-critic: no production .rs files under {src_dir}")

    total_loc = 0
    warnings: list[str] = []
    for path in files:
        rel = path.relative_to(crate_dir).as_posix()
        prod = _strip_cfg_test(path.read_text(encoding="utf-8", errors="replace"))
        total_loc += sum(1 for ln in prod.splitlines() if ln.strip() and not ln.strip().startswith("//"))

        if rel == "src/lib.rs" and NO_RUN_DOCTEST_RE.search(prod):
            warnings.append("src/lib.rs: leftover `no_run` in crate doctest — make crate doctest executable")
        for match in PUB_GLOB_RE.finditer(prod):
            warnings.append(f"{rel}:{_line_of(prod, match.start())}: pub glob re-export (`pub use ...::*`)")
        for match in ERROR_DEBUG_FMT_RE.finditer(prod):
            warnings.append(
                f"{rel}:{_line_of(prod, match.start())}: Debug format `{{...:?}}` inside #[error(...)] — implement Display instead"
            )
        for match in ERROR_SOURCE_FMT_RE.finditer(prod):
            warnings.append(
                f"{rel}:{_line_of(prod, match.start())}: `{{source}}` interpolated into outer #[error(...)] Display"
            )
        if not brownfield:
            for match in PUB_ENUM_ERR_RE.finditer(prod):
                enum_name = match.group(1)
                brace_open = prod.find("{", match.end())
                if brace_open != -1:
                    depth, end = 0, brace_open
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

    tests_dir = crate_dir / "tests"
    if tests_dir.is_dir():
        for nested in sorted(tests_dir.rglob("Cargo.toml")):
            rel = nested.relative_to(crate_dir).as_posix()
            warnings.append(f"{rel}: nested Cargo.toml inside tests/ is invisible to default `cargo test` and `revise`")

    return total_loc, warnings


def _format_numbered(rel: str, text: str) -> str:
    numbered = "\n".join(f"{i:4d}: {line}" for i, line in enumerate(text.splitlines(), 1))
    return f"### `{rel}`\n```rust\n{numbered}\n```\n"


def _read_prod_context(crate_dir: Path, repo: Path, *, brownfield: bool, base_ref: str | None) -> str:
    src_dir = crate_dir / "src"
    if brownfield and base_ref:
        try:
            rel_src = src_dir.relative_to(repo).as_posix()
        except ValueError:
            rel_src = None
        if rel_src:
            ns = _run_git(repo, "diff", "--name-status", base_ref, "--", rel_src).stdout
            new_paths: list[Path] = []
            mod_paths: list[Path] = []
            for line in ns.splitlines():
                if not line.strip():
                    continue
                cols = line.split("\t")
                status, rel_p = cols[0], cols[-1]
                if not rel_p.endswith(".rs") or rel_p.endswith("/tests.rs") or rel_p == "tests.rs":
                    continue
                full = repo / rel_p
                if full.is_file():
                    (new_paths if status.startswith("A") else mod_paths).append(full)

            untracked = _run_git(repo, "ls-files", "--others", "--exclude-standard", "--", rel_src).stdout
            for rel_p in untracked.splitlines():
                rel_p = rel_p.strip()
                if not rel_p.endswith(".rs") or rel_p.endswith("/tests.rs") or rel_p == "tests.rs":
                    continue
                full = repo / rel_p
                if full.is_file() and full not in new_paths:
                    new_paths.append(full)

            diff_txt = _run_git(repo, "diff", "-U6", base_ref, "--", rel_src).stdout.strip()
            parts: list[str] = []
            used = 0
            if diff_txt:
                diff_block = f"### Branch Diff (`git diff -U6 {base_ref[:12]} -- {rel_src}`)\n```diff\n{diff_txt}\n```\n"
                if len(diff_block) > MAX_TOTAL_CHARS // 2:
                    diff_block = diff_block[: MAX_TOTAL_CHARS // 2] + "\n... [diff truncated]\n```\n"
                parts.append(diff_block)
                used += len(diff_block)

            ordered: list[Path] = []
            lib_rs = src_dir / "lib.rs"
            if lib_rs.is_file():
                ordered.append(lib_rs)
            for path in sorted(new_paths) + sorted(mod_paths):
                if path not in ordered:
                    ordered.append(path)

            for path in ordered:
                rel = path.relative_to(crate_dir).as_posix()
                prod = _strip_cfg_test(path.read_text(encoding="utf-8", errors="replace")).rstrip()
                if not prod:
                    continue
                block = _format_numbered(rel, prod)
                if used + len(block) > MAX_TOTAL_CHARS:
                    remaining = max(0, MAX_TOTAL_CHARS - used)
                    if remaining > 600:
                        parts.append(block[:remaining] + "\n... [truncated]\n```\n")
                    break
                parts.append(block)
                used += len(block)
            if parts:
                return "\n".join(parts)

    files = sorted(p for p in src_dir.rglob("*.rs") if p.name != "tests.rs")
    files.sort(key=lambda p: (0 if p.name == "lib.rs" else 1, p.as_posix()))
    parts = []
    used = 0
    for path in files:
        rel = path.relative_to(crate_dir).as_posix()
        prod = _strip_cfg_test(path.read_text(encoding="utf-8", errors="replace")).rstrip()
        if not prod:
            continue
        block = _format_numbered(rel, prod)
        if used + len(block) > MAX_TOTAL_CHARS:
            remaining = max(0, MAX_TOTAL_CHARS - used)
            if remaining > 600:
                parts.append(block[:remaining] + "\n... [truncated]\n```\n")
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


def _resolve_rubric(repo: Path, crate_dir: Path, explicit: Path | None) -> Path:
    if explicit:
        return explicit.resolve()
    for root in (repo, crate_dir):
        for rel in (DEFAULT_RUBRIC, FALLBACK_RUBRIC):
            cand = root / rel
            if cand.is_file():
                return cand
    sys.exit(f"mech-critic: rubric not found at {DEFAULT_RUBRIC} or {FALLBACK_RUBRIC} (pass --rubric FILE)")


def _resolve_agent_cmd(effort: str, tmp_dir: Path) -> tuple[str, list[str], dict[str, str | None], Path | None]:
    if override := os.environ.get("MECH_CRITIC_CMD", "").strip():
        return "custom", shlex.split(override), {}, None

    session = os.environ.get("FREEHAND_SESSION")
    agent = os.environ.get("MECH_CRITIC_AGENT", "").strip().lower()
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
            sys.exit("mech-critic: no supported agent CLI found (set MECH_CRITIC_AGENT or MECH_CRITIC_CMD)")

    model = os.environ.get("MECH_CRITIC_MODEL", "").strip()
    if agent == "freehand":
        if not shutil.which("freehand"):
            sys.exit("mech-critic: `freehand` not found on PATH")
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
            sys.exit("mech-critic: `claude` not found on PATH")
        flags = ["-p", "--tools", "", "--no-session-persistence"]
        if model:
            flags += ["--model", model]
        if effort:
            flags += ["--effort", effort]
        return "claude", ["claude", *flags], {"CLAUDECODE": None, "CLAUDE_CODE_ENTRYPOINT": None}, None

    if agent == "codex":
        if not shutil.which("codex"):
            sys.exit("mech-critic: `codex` not found on PATH")
        reply_file = tmp_dir / "codex-reply.md"
        flags = ["exec", "-s", "read-only", "--ephemeral", "-o", str(reply_file)]
        if model:
            flags += ["-m", model]
        if effort:
            flags += ["-c", f'model_reasoning_effort="{effort}"']
        return "codex", ["codex", *flags, "-"], {}, reply_file

    sys.exit(f"mech-critic: unsupported MECH_CRITIC_AGENT={agent!r} (expected freehand|claude|codex or MECH_CRITIC_CMD)")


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
    parser = argparse.ArgumentParser(
        description="Run a 0-token pre-check + single-shot cold runtime, concurrency & boundary critique."
    )
    parser.add_argument("crate_dir", nargs="?", type=Path, default=Path.cwd(), help="Crate directory containing src/ (default: cwd)")
    parser.add_argument("--contract", type=Path, default=None, help="Optional task contract / spec file")
    parser.add_argument("--rubric", type=Path, default=None, help=f"Path to rubric (default: {DEFAULT_RUBRIC})")
    parser.add_argument("--effort", default=os.environ.get("MECH_CRITIC_EFFORT", "high"))
    parser.add_argument("--brownfield", action="store_true", help="Brownfield diff-scoped mode (reviews branch diff + touched src/)")
    parser.add_argument("--base", default=None, help="Base git ref for --brownfield diff (default: merge-base with origin/main)")
    parser.add_argument("--check-only", action="store_true", help="Run only the 0-token deterministic pre-check (no LLM call)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    args = parser.parse_args()

    crate_dir = args.crate_dir.resolve()
    loc, warnings = audit_precheck(crate_dir, brownfield=args.brownfield)
    if args.check_only:
        if not warnings:
            print(f"OK — 0 mechanical pre-check warnings ({loc} LOC).")
            return 0
        print(f"Pre-check ({loc} LOC): {len(warnings)} warning(s):")
        for warning in warnings:
            print(f"- {warning}")
        return 1

    repo = _find_repo_root(crate_dir)
    rubric_path = _resolve_rubric(repo, crate_dir, args.rubric)
    rubric = rubric_path.read_text(encoding="utf-8")
    task_text = args.contract.resolve().read_text(encoding="utf-8") if args.contract else ""
    cargo_toml = (crate_dir / "Cargo.toml").read_text(encoding="utf-8") if (crate_dir / "Cargo.toml").is_file() else ""
    base_ref = args.base or (_default_base(repo) if args.brownfield else None)
    sources = _read_prod_context(crate_dir, repo, brownfield=args.brownfield, base_ref=base_ref)
    mech_block = "\n".join(f"- {w}" for w in warnings) if warnings else "None (0 deterministic warnings)."
    bf_note = (
        "\nNote: Brownfield crate evolution. Review strictly the new/modified runtime paths in the branch diff and flag any unintended breakage of untouched pre-existing behavior or backward-compatibility constraints.\n"
        if args.brownfield
        else ""
    )

    payload = (
        f"{rubric}\n{bf_note}\n"
        f"## Task Contract\n\n{task_text or '(not provided — review from Cargo.toml, doc comments, and src/)'}\n\n"
        f"## Cargo.toml\n```toml\n{cargo_toml.strip()}\n```\n\n"
        f"## Deterministic Pre-Check Findings (0-token)\n{mech_block}\n\n"
        f"## Production Source (`src/`)\n\n{sources}\n\n"
        "Respond directly with at most 4 highest-leverage findings using the exact bullet format above "
        "(or literal `LGTM — no runtime, concurrency, or boundary defects.`). Do NOT call any tools or edit any files."
    )

    with tempfile.TemporaryDirectory(prefix="rust-mech-critic-") as tmp:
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
            sys.stderr.write(proc.stderr or proc.stdout or f"mech-critic ({agent}): exited {proc.returncode}\n")
            return proc.returncode
        if agent == "freehand":
            critique = _parse_freehand_jsonl(proc.stdout)
        elif reply_file and reply_file.is_file():
            critique = reply_file.read_text(encoding="utf-8").strip()
        else:
            critique = proc.stdout.strip()

    sys.stderr.write(f"mech-critic ({agent}, {elapsed_s}s, {loc} LOC, {len(warnings)} mech warning(s)):\n")
    sys.stdout.write(critique + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
