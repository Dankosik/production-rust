#!/usr/bin/env python3
"""Hand committed, green production Rust changes to one cold-context structural revision.

Runs a fresh agent session inside an isolated detached git worktree at HEAD (reusing
CARGO_TARGET_DIR for warm builds). Accepts edits as a clean separate commit only when:
  1. Only production *.rs files within branch scope changed (no test files, Cargo.toml, configs).
  2. Formatting, Clippy, and tests exit 0 with the exact same test names and outcomes as before.
Otherwise removes the temporary worktree without ever mutating the author's working tree.

Zero third-party dependencies (Python 3.10+ stdlib only). Supports Claude Code (`claude`),
OpenAI Codex (`codex`), Microsoft FreeHand (`freehand`), or any custom CLI via `REVISE_CMD`.

Exit codes:
  0 — Revision accepted cleanly (or skipped: below threshold / unchanged / small post-revise fix).
  1 — Harness failure (agent CLI error/timeout) or baseline verification failed on HEAD.
  2 — Author working tree is dirty (commit green first).
  3 — Revision worker still running (re-run to keep waiting).
  4 — Revision accepted, AND cold reviser reported Suspected defects requiring triage.

Usage: revise.py [--base REF] [--min-lines N] [--force] [--wait SEC] [--verify CMD] [--brief PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AGENT_TIMEOUT_S = 1800
DEFAULT_MIN_LINES = 40
DEFAULT_BRIEF_CANDIDATES = (
    ".agents/skills/rust-coder/references/revision-pass.md",
    ".claude/skills/rust-coder/references/revision-pass.md",
    "skills/rust-coder/references/revision-pass.md",
)

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_DIRTY = 2
EXIT_RUNNING = 3
EXIT_DEFECTS = 4

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
CARGO_TEST_RE = re.compile(r"^test\s+(.+?)\s+\.\.\.\s+(ok|FAILED|ignored)\s*$", re.MULTILINE)
DOCTEST_LINE_RE = re.compile(r"\(line \d+\)")
NEXTEST_RE = re.compile(
    r"^\s*(?:TRY\s+\d+\s+)?(PASS|FAIL|SKIP|LEAK)\s+\[\s*[0-9.]+s\]\s+(?:\(\s*\d+/\d+\)\s+)?(.+?)\s*$",
    re.MULTILINE,
)
DEFECTS_HEADER_RE = re.compile(
    r"^(?:#{1,6}\s+Suspected defects\b:?\s*(.*)|(?:\*\*)?Suspected defects(?:\*\*)?\s*:?\s*(?:\*\*)?\s*(.*))$",
    re.IGNORECASE | re.MULTILINE,
)
SECTION_STOP_RE = re.compile(r"^(?:#{1,6}\s+\S|\*\*[A-Z][^*]{1,40}:\*\*)")
NONE_DEFECT_RE = re.compile(r"^(?:none(?:\.|[\s(\u2013\u2014-].*)?|no\s+(?:suspected\s+)?defects.*|n/a\.?)$", re.IGNORECASE)

PROMPT_TEMPLATE = """\
The Rust code in this repository already implements its task: it compiles, passes all tests, passes lints, \
and is committed at `HEAD`. You did not write it.

Read `{brief}` first, alone, then revise the production Rust in scope for structural clarity, honest internal \
invariants, and calm cold reading — keeping observable behavior strictly frozen.
{commits_block}
Scope relative to `{base}`:
{scope_block}
External test files (`tests/`, `**/tests.rs`) are read-only reference for contracted behavior: you may read them \
to check whether a subtle rule is intentional vs a defect, never edit them.

Verification command (must pass with identical test names and outcomes):
`{verify_cmd}`

Leave your edits uncommitted inside this worktree and start no other agent session. End your closing reply with \
these exact markdown headings: `## Changes`, `## Left alone`, and `## Suspected defects` (concrete bullets, or literal `None`).
"""


def run_git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=check,
    )


def git_out(cwd: Path, *args: str) -> str:
    return run_git(cwd, *args, check=True).stdout.strip()


def default_base(repo: Path) -> str:
    for ref in ("origin/main", "origin/master", "main", "master"):
        if run_git(repo, "rev-parse", "--verify", "-q", ref, check=False).returncode == 0:
            return git_out(repo, "merge-base", ref, "HEAD")
    return git_out(repo, "rev-list", "--max-parents=0", "HEAD")


def is_test_rs(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    return "tests" in parts or Path(rel_path).name == "tests.rs"


def branch_prod_rust(repo: Path, base: str) -> tuple[list[str], list[str], int, dict[str, tuple[int, int]]]:
    """Return (new_files, modified_files, total_changed_lines, numstat_map) for prod *.rs in base..HEAD."""
    raw = git_out(repo, "diff", "--name-status", "--find-renames", base, "HEAD", "--", "*.rs")
    new_files: list[str] = []
    mod_files: list[str] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        status, path = cols[0], cols[-1]
        if status == "D" or is_test_rs(path):
            continue
        (new_files if status == "A" else mod_files).append(path)

    all_prod = sorted(set(new_files + mod_files))
    if not all_prod:
        return [], [], 0, {}

    numstat = git_out(repo, "diff", "--numstat", base, "HEAD", "--", *all_prod)
    stats: dict[str, tuple[int, int]] = {}
    changed_lines = 0
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit():
            added, deleted, path = int(parts[0]), int(parts[1]), parts[-1]
            stats[path] = (added, deleted)
            changed_lines += added + deleted
    return sorted(new_files), sorted(mod_files), changed_lines, stats


def prod_tree_hash(repo: Path, files: list[str]) -> str:
    if not files:
        return "empty"
    ls = git_out(repo, "ls-tree", "HEAD", "--", *files)
    return hashlib.sha256(ls.encode("utf-8")).hexdigest()[:16]


def resolve_brief(repo: Path, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        return path if path.is_absolute() else (repo / path)
    for rel in DEFAULT_BRIEF_CANDIDATES:
        cand = repo / rel
        if cand.is_file():
            return cand
    sys.exit("revise: revision-pass.md not found (install production-rust rust-coder or pass --brief PATH)")


def resolve_verify_cmd(repo: Path, explicit: str | None) -> str:
    if explicit:
        return explicit
    if env_cmd := os.environ.get("REVISE_VERIFY_CMD"):
        return env_cmd
    if (repo / "scripts/verify.sh").is_file():
        return "bash scripts/verify.sh"
    locked = " --locked" if (repo / "Cargo.lock").is_file() else ""
    has_nextest = (
        shutil.which("cargo-nextest") is not None
        and subprocess.run(["cargo", "nextest", "--version"], cwd=repo, capture_output=True, check=False).returncode == 0
    )
    if has_nextest:
        test_cmd = f"cargo nextest run{locked} --status-level pass"
    else:
        test_cmd = f"cargo test{locked}"
    return f"cargo fmt --check && {test_cmd} && cargo clippy --all-targets{locked} -- -D warnings"


def parse_test_outcomes(output: str) -> list[str]:
    clean = ANSI_RE.sub("", output)
    outcomes: list[str] = []
    for name, status in CARGO_TEST_RE.findall(clean):
        norm_name = DOCTEST_LINE_RE.sub("(line *)", name) if " - " in name else name
        outcomes.append(f"cargo:{norm_name}={status}")
    for status, name in NEXTEST_RE.findall(clean):
        outcomes.append(f"nextest:{name}={status}")
    return sorted(outcomes)


def run_verify(cwd: Path, verify_cmd: str, env: dict[str, str]) -> tuple[int, list[str], str]:
    proc = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", verify_cmd],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    combined = proc.stdout + "\n" + proc.stderr
    return proc.returncode, parse_test_outcomes(combined), combined


def parse_suspected_defects(reply: str) -> list[str]:
    """Extract concrete Suspected defects items from the reviser's closing reply."""
    matches = list(DEFECTS_HEADER_RE.finditer(reply))
    if not matches:
        return []
    match = matches[-1]
    inline = (match.group(1) or match.group(2) or "").strip()
    tail_lines = reply[match.end() :].splitlines()

    body_lines: list[str] = []
    if inline:
        body_lines.append(inline)
    for line in tail_lines:
        stripped = line.strip()
        if SECTION_STOP_RE.match(stripped):
            break
        body_lines.append(line)

    items: list[str] = []
    current: list[str] = []
    for raw in body_lines:
        stripped = raw.strip()
        if not stripped:
            if current:
                items.append(" ".join(current))
                current = []
            continue
        if re.match(r"^(?:[-*\u2022]|\d+[.)])\s+", stripped):
            if current:
                items.append(" ".join(current))
            current = [re.sub(r"^(?:[-*\u2022]|\d+[.)])\s+", "", stripped)]
        elif current:
            current.append(stripped)
        else:
            current = [stripped]
    if current:
        items.append(" ".join(current))

    cleaned: list[str] = []
    for item in items:
        plain = item.strip().strip("*` ").strip()
        if not plain or NONE_DEFECT_RE.match(plain):
            continue
        cleaned.append(item.strip())
    return cleaned


def resolve_agent_cmd(
    prompt: str,
    brief: Path,
    repo: Path,
    wt: Path,
    wt_root: Path,
    child_env: dict[str, str],
) -> tuple[str, list[str], str, dict[str, str | None], Path | None]:
    """Return (agent_name, argv, stdin_text, env_overrides, reply_file) for the cold reviser."""
    if custom := os.environ.get("REVISE_CMD"):
        return "custom", ["bash", "-lc", custom], prompt, {}, None

    session = os.environ.get("FREEHAND_SESSION")
    agent = os.environ.get("REVISE_AGENT", "").strip().lower()
    if not agent:
        if session:
            agent = "freehand"
        elif os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
            agent = "claude"
        elif os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SANDBOX"):
            agent = "codex"
        elif shutil.which("claude"):
            agent = "claude"
        elif shutil.which("codex"):
            agent = "codex"
        elif shutil.which("freehand"):
            agent = "freehand"
        else:
            sys.exit("revise: no supported agent CLI found (set REVISE_AGENT or REVISE_CMD)")

    if agent == "freehand":
        flags: list[str] = []
        model = os.environ.get("REVISE_MODEL")
        effort = os.environ.get("REVISE_EFFORT")
        if session and not (model and effort):
            cfg = Path(session) / "config.json"
            if cfg.is_file():
                settings = json.loads(cfg.read_text(encoding="utf-8"))
                model = model or settings.get("model")
                effort = effort or settings.get("reasoning_effort")
        if model:
            flags += ["--model", str(model)]
        if effort:
            flags += ["--effort", str(effort)]
        return "freehand", ["freehand", *flags, "-p", "-"], prompt, {}, None

    if agent == "claude":
        tools = "Read,Edit,Write,Glob,Grep,Bash"
        flags = [
            "-p",
            "--permission-mode",
            "acceptEdits",
            "--tools",
            tools,
            "--allowedTools",
            tools,
            "--no-session-persistence",
        ]
        if not brief.resolve().is_relative_to(repo.resolve()):
            flags += ["--add-dir", str(brief.resolve().parent)]
        if model := os.environ.get("REVISE_MODEL"):
            flags += ["--model", model]
        if effort := os.environ.get("REVISE_EFFORT"):
            flags += ["--effort", effort]
        env_overrides: dict[str, str | None] = {"CLAUDECODE": None, "CLAUDE_CODE_ENTRYPOINT": None}
        return "claude", ["claude", *flags], prompt, env_overrides, None

    if agent == "codex":
        target_dir = Path(child_env["CARGO_TARGET_DIR"]).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        wt_git_dir = Path(git_out(wt, "rev-parse", "--git-dir")).resolve()
        reply_file = wt_root / "codex-last-message.md"
        flags = [
            "exec",
            "-s",
            "workspace-write",
            "--ephemeral",
            "--add-dir",
            str(target_dir),
            "--add-dir",
            str(wt_git_dir),
            "-o",
            str(reply_file),
        ]
        if model := os.environ.get("REVISE_MODEL"):
            flags += ["-m", model]
        if effort := os.environ.get("REVISE_EFFORT"):
            flags += ["-c", f'model_reasoning_effort="{effort}"']
        return "codex", ["codex", *flags, "-"], prompt, {}, reply_file

    sys.exit(f"revise: unsupported REVISE_AGENT={agent!r} (expected claude|codex|freehand or REVISE_CMD)")


def porcelain_entries(wt: Path) -> list[tuple[str, str]]:
    porcelain = run_git(wt, "status", "--porcelain", "-uall").stdout
    entries: list[tuple[str, str]] = []
    for line in porcelain.splitlines():
        if not line:
            continue
        status, path = line[:2], line[3:]
        if " -> " in path:
            old_p, new_p = path.split(" -> ", 1)
            entries.extend(((status, old_p), (status, new_p)))
        else:
            entries.append((status, path))
    return entries


def validate_reviser_edits(
    wt: Path,
    allowed_existing: set[str],
    allowed_deletable: set[str],
) -> tuple[list[str], str | None]:
    """Ensure all edits in wt are production *.rs within branch scope. Returns (paths, error)."""
    entries = porcelain_entries(wt)
    if not entries:
        return [], None

    changed_paths = sorted({p for _, p in entries})
    added_dirs: set[Path] = set()
    for status, path in entries:
        if not path.endswith(".rs"):
            return changed_paths, f"Refused: edited non-Rust file `{path}`."
        if is_test_rs(path):
            return changed_paths, f"Refused: edited test file `{path}`."
        if "D" in status and path not in allowed_deletable:
            return changed_paths, f"Refused: deleted pre-existing file `{path}`."
        if "?" in status or "A" in status:
            added_dirs.add(Path(path).parent)

    for status, path in entries:
        if "?" in status or "A" in status or path in allowed_existing:
            continue
        p = Path(path)
        is_parent_wiring = any(
            (p.name in ("mod.rs", "lib.rs") and p.parent in (d, d.parent)) or p.with_suffix("") == d
            for d in added_dirs
        )
        if not is_parent_wiring:
            return changed_paths, f"Refused: edited untouched existing file outside branch scope `{path}`."

    return changed_paths, None


def format_touched_rust(wt: Path, changed_paths: list[str], env: dict[str, str]) -> None:
    """Auto-format reviser-touched Rust files without touching any file outside changed_paths."""
    if not changed_paths:
        return
    allowed = set(changed_paths)
    subprocess.run(["cargo", "fmt"], cwd=wt, env=env, capture_output=True, text=True, check=False)
    for status, path in porcelain_entries(wt):
        if path not in allowed and "?" not in status:
            run_git(wt, "checkout", "--", path, check=False)


def format_commits_block(repo: Path, base: str) -> str:
    proc = run_git(repo, "log", "--no-merges", "--oneline", "-n", "10", f"{base}..HEAD", check=False)
    commits = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not commits:
        return ""
    lines = ["", f"Branch commits (`{base[:12]}..HEAD`, intent only):"]
    lines.extend(f"- {c}" for c in commits)
    return "\n".join(lines) + "\n"


def format_scope_block(
    repo: Path,
    new_files: list[str],
    mod_files: list[str],
    stats: dict[str, tuple[int, int]],
    base: str,
) -> str:
    lines: list[str] = []
    if new_files:
        lines.append("- New production files (`A`, full-file layout freedom):")
        for path in new_files:
            full = repo / path
            count = len(full.read_text(encoding="utf-8", errors="replace").splitlines()) if full.is_file() else 0
            lines.append(f"  - `{path}` ({count} lines)")
    if mod_files:
        lines.append(
            f"- Modified existing files (`M`, run `git diff -U5 {base}..HEAD -- <file>` first; "
            "touch only functions/types changed by this branch or submodules extracted from them):"
        )
        for path in mod_files:
            added, deleted = stats.get(path, (0, 0))
            lines.append(f"  - `{path}` (+{added}/-{deleted} lines)")
    return "\n".join(lines) + "\n"


def format_defects_banner(defects: list[str]) -> str:
    bullets = "\n".join(f"  - {item}" for item in defects)
    return (
        f"\nACTION REQUIRED — Cold reviser reported {len(defects)} suspected defect(s):\n"
        f"{bullets}\n"
        "Triage each item against live code and contract:\n"
        "  - Confirmed bug -> add a failing regression test first, fix it, re-run verification, and commit the fix.\n"
        "  - False positive -> refute with exact code/contract evidence in your closing summary.\n"
    )


def write_result(state: Path, exit_code: int, text: str) -> None:
    (state / "exit_code").write_text(f"{exit_code}\n", encoding="utf-8")
    (state / "outcome").write_text(text, encoding="utf-8")


def worker(
    repo: Path,
    base: str,
    state: Path,
    brief: Path,
    verify_cmd: str,
    new_files: list[str],
    mod_files: list[str],
    stats: dict[str, tuple[int, int]],
) -> None:
    green = git_out(repo, "rev-parse", "HEAD")
    child_env = {**os.environ, "REVISE_ACTIVE": "1"}
    child_env.setdefault("CARGO_TARGET_DIR", str(repo / "target"))

    wt_root = Path(tempfile.mkdtemp(prefix="production-rust-revise-"))
    wt = wt_root / "wt"
    reply = ""
    final_head = green
    accepted = False
    exit_code = EXIT_OK
    suspected_defects: list[str] = []

    try:
        run_git(repo, "worktree", "add", "--detach", str(wt), green)
        lock_tracked = run_git(wt, "ls-files", "--error-unmatch", "Cargo.lock", check=False).returncode == 0
        before_rc, before_tests, before_out = run_verify(wt, verify_cmd, child_env)
        if not lock_tracked:
            (wt / "Cargo.lock").unlink(missing_ok=True)
        if before_rc != 0:
            tail = "\n".join(before_out.strip().splitlines()[-20:])
            write_result(
                state,
                EXIT_FAILED,
                f"Not started: verification command failed on committed state `{green[:8]}`.\n\n{tail}\n",
            )
            return

        brief_ref = str(brief.relative_to(repo)) if brief.is_relative_to(repo) else str(brief)
        prompt = PROMPT_TEMPLATE.format(
            brief=brief_ref,
            commits_block=format_commits_block(repo, base),
            base=base,
            scope_block=format_scope_block(repo, new_files, mod_files, stats, base),
            verify_cmd=verify_cmd,
        )
        agent, argv, stdin_text, env_overrides, reply_file = resolve_agent_cmd(
            prompt, brief, repo, wt, wt_root, child_env
        )
        agent_env = dict(child_env)
        for key, val in env_overrides.items():
            if val is None:
                agent_env.pop(key, None)
            else:
                agent_env[key] = val

        try:
            proc = subprocess.run(
                argv,
                cwd=wt,
                env=agent_env,
                input=stdin_text,
                capture_output=True,
                text=True,
                timeout=AGENT_TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            stderr_tail = (exc.stderr or "").strip() if isinstance(exc.stderr, str) else ""
            if stderr_tail:
                (state / "agent.stderr.log").write_text(stderr_tail, encoding="utf-8")
            outcome = (
                f"Failed: reviser agent (`{agent}`) timed out after {AGENT_TIMEOUT_S}s. "
                "Your working tree was not touched."
            )
            exit_code = EXIT_FAILED
        else:
            if proc.stderr.strip():
                (state / "agent.stderr.log").write_text(proc.stderr, encoding="utf-8")
            if reply_file is not None and reply_file.is_file():
                reply = reply_file.read_text(encoding="utf-8").strip()
            if not reply:
                reply = proc.stdout.strip()

            if proc.returncode != 0:
                diag_src = proc.stderr.strip() or proc.stdout.strip()
                diag_tail = "\n".join(diag_src.splitlines()[-15:])
                outcome = (
                    f"Failed: reviser agent (`{agent}`) exited with code {proc.returncode}. "
                    "Your working tree was not touched."
                )
                if diag_tail:
                    outcome += f"\n\nAgent diagnostics:\n{diag_tail}"
                exit_code = EXIT_FAILED
            else:
                wt_head = git_out(wt, "rev-parse", "HEAD")
                history_err: str | None = None
                if wt_head != green:
                    if run_git(wt, "merge-base", "--is-ancestor", green, wt_head, check=False).returncode == 0:
                        run_git(wt, "reset", "--mixed", green)
                    else:
                        history_err = "Refused: reviser rewrote commit history inside the temporary worktree."

                if not lock_tracked:
                    (wt / "Cargo.lock").unlink(missing_ok=True)

                allowed_existing = set(new_files + mod_files)
                allowed_deletable = set(new_files)
                if history_err is not None:
                    changed_paths, scope_err = [], history_err
                else:
                    changed_paths, scope_err = validate_reviser_edits(wt, allowed_existing, allowed_deletable)

                if scope_err is None and changed_paths:
                    format_touched_rust(wt, changed_paths, child_env)
                    changed_paths, scope_err = validate_reviser_edits(wt, allowed_existing, allowed_deletable)

                if scope_err is not None:
                    outcome = f"Discarded ({scope_err}) Your working tree was not touched."
                elif not changed_paths:
                    outcome = "Kept as written: the reviser changed nothing."
                    accepted = True
                else:
                    after_rc, after_tests, after_out = run_verify(wt, verify_cmd, child_env)
                    if not lock_tracked:
                        (wt / "Cargo.lock").unlink(missing_ok=True)
                    if after_rc != 0:
                        outcome = "Discarded: verification failed after revision. Your working tree was not touched."
                        (state / "verify_fail.log").write_text(after_out, encoding="utf-8")
                    elif after_tests != before_tests:
                        missing = sorted(set(before_tests) - set(after_tests))
                        added = sorted(set(after_tests) - set(before_tests))
                        outcome = (
                            "Discarded: test names/outcomes changed after revision "
                            f"(missing={len(missing)}, added={len(added)}). Your working tree was not touched."
                        )
                    elif git_out(repo, "rev-parse", "HEAD") != green or git_out(repo, "status", "--porcelain"):
                        outcome = "Discarded: author tree changed while revision was running. Re-run on clean HEAD."
                    else:
                        run_git(wt, "add", "--", *changed_paths)
                        run_git(wt, "commit", "-qm", f"Revise for reading: clean-context reread of {green[:8]}")
                        rev_sha = git_out(wt, "rev-parse", "HEAD")
                        run_git(repo, "cherry-pick", rev_sha)
                        final_head = git_out(repo, "rev-parse", "HEAD")
                        outcome = (
                            f"Accepted as commit {final_head[:8]} ({len(changed_paths)} Rust files): "
                            f"verification matched green state ({len(after_tests)} test outcomes identical)."
                        )
                        accepted = True

                if accepted:
                    suspected_defects = parse_suspected_defects(reply)
                    if suspected_defects:
                        exit_code = EXIT_DEFECTS
                        outcome += format_defects_banner(suspected_defects)
    finally:
        run_git(repo, "worktree", "remove", "--force", str(wt), check=False)
        shutil.rmtree(wt_root, ignore_errors=True)

    new_prod, mod_prod, _, _ = branch_prod_rust(repo, base)
    state_data = {
        "base": base,
        "green": green,
        "head": final_head,
        "accepted": accepted,
        "exit_code": exit_code,
        "suspected_defects": suspected_defects,
        "prod_tree_hash": prod_tree_hash(repo, sorted(set(new_prod + mod_prod))),
    }
    (state / "state.json").write_text(json.dumps(state_data, indent=2) + "\n", encoding="utf-8")
    write_result(state, exit_code, f"{outcome}\n\nThe reviser's report:\n{reply}\n")


def wait_for_outcome(state: Path, wait_s: int) -> int:
    started = time.monotonic()
    while True:
        if (state / "outcome").is_file():
            print((state / "outcome").read_text(encoding="utf-8"))
            rc_file = state / "exit_code"
            if rc_file.is_file():
                raw = rc_file.read_text(encoding="utf-8").strip()
                if raw.isdigit():
                    return int(raw)
            return EXIT_OK
        if wait_s > 0 and time.monotonic() - started >= wait_s:
            print("The revision is still running. Leave the tree untouched and run this command again to keep waiting.")
            return EXIT_RUNNING
        time.sleep(2)


def main() -> int:
    if os.environ.get("REVISE_ACTIVE"):
        print("You are the reviser: this command belongs to the author.")
        return EXIT_OK

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=None, help="Base git ref (default: merge-base with origin/main)")
    parser.add_argument("--min-lines", type=int, default=DEFAULT_MIN_LINES, help="Skip if fewer prod Rust lines changed")
    parser.add_argument("--force", action="store_true", help="Run even if tree hash matches or diff is below --min-lines")
    parser.add_argument("--wait", type=int, default=None, help="Seconds to wait before returning (0 = wait until done)")
    parser.add_argument("--verify", default=None, help="Override verification shell command")
    parser.add_argument("--brief", default=None, help="Path to revision-pass.md brief")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    repo = Path(git_out(Path.cwd(), "rev-parse", "--show-toplevel"))
    os.chdir(repo)
    state = Path(git_out(repo, "rev-parse", "--git-dir")) / "revise"
    base = args.base or default_base(repo)
    verify_cmd = resolve_verify_cmd(repo, args.verify)

    if args.worker:
        brief = resolve_brief(repo, args.brief)
        new_files, mod_files, _, stats = branch_prod_rust(repo, base)
        try:
            worker(repo, base, state, brief, verify_cmd, new_files, mod_files, stats)
        finally:
            if not (state / "outcome").is_file():
                write_result(state, EXIT_FAILED, f"The revision did not finish; see {state / 'log'}.\n")
            (state / "running").unlink(missing_ok=True)
        return EXIT_OK

    wait_s = args.wait if args.wait is not None else (100 if os.environ.get("FREEHAND_SESSION") else 0)

    if (state / "running").is_file() and not (state / "outcome").is_file():
        return wait_for_outcome(state, wait_s)
    if git_out(repo, "status", "--porcelain"):
        print("Commit the green state first: the revision starts from a clean tree and stands apart as its own commit.")
        return EXIT_DIRTY

    new_files, mod_files, changed_lines, _ = branch_prod_rust(repo, base)
    all_prod = sorted(set(new_files + mod_files))
    if not all_prod:
        print("No production Rust changed on this branch: nothing to revise.")
        return EXIT_OK

    cur_head = git_out(repo, "rev-parse", "HEAD")
    cur_hash = prod_tree_hash(repo, all_prod)
    state_file = state / "state.json"
    if not args.force and state_file.is_file():
        prev = json.loads(state_file.read_text(encoding="utf-8"))
        if prev.get("accepted"):
            if prev.get("prod_tree_hash") == cur_hash and (state / "outcome").is_file():
                print((state / "outcome").read_text(encoding="utf-8"))
                return EXIT_OK
            prev_head = prev.get("head")
            if (
                prev_head
                and prev_head != cur_head
                and run_git(repo, "merge-base", "--is-ancestor", prev_head, "HEAD", check=False).returncode == 0
            ):
                _, _, delta_lines, _ = branch_prod_rust(repo, prev_head)
                if delta_lines < args.min_lines:
                    print(
                        f"Already revised at {prev_head[:8]} (only {delta_lines} production Rust lines changed since "
                        f"< {args.min_lines} threshold): skipping repeat revision (pass --force to run anyway)."
                    )
                    return EXIT_OK

    if not args.force and changed_lines < args.min_lines:
        print(
            f"Only {changed_lines} production Rust lines changed (< {args.min_lines} threshold): "
            "skipping cold-context revision (pass --force to run anyway)."
        )
        return EXIT_OK

    brief = resolve_brief(repo, args.brief)
    state.mkdir(exist_ok=True)
    (state / "outcome").unlink(missing_ok=True)
    (state / "exit_code").unlink(missing_ok=True)
    (state / "running").write_text(cur_head, encoding="utf-8")
    worker_cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--base",
        base,
        "--verify",
        verify_cmd,
        "--brief",
        str(brief),
    ]
    with open(state / "log", "w", encoding="utf-8") as log:
        subprocess.Popen(
            worker_cmd,
            cwd=repo,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    return wait_for_outcome(state, wait_s)


if __name__ == "__main__":
    sys.exit(main())
