#!/usr/bin/env python3
"""Hand committed, green production Rust changes to one cold-context reading revision.

Runs a fresh agent session inside an isolated detached git worktree at HEAD (reusing
CARGO_TARGET_DIR for warm builds). Accepts edits as a clean separate commit only when:
  1. Only production *.rs files within branch scope changed (no test files, Cargo.toml, configs).
  2. Formatting, Clippy, and tests exit 0 with the exact same test names and outcomes as before.
Otherwise removes the temporary worktree without ever mutating the author's working tree.

Zero third-party dependencies (Python 3.10+ stdlib only). Supports Claude Code (`claude`),
OpenAI Codex (`codex`), Microsoft FreeHand (`freehand`), or any custom CLI via `REVISE_CMD`.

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
DEFAULT_SKILL_CANDIDATES = (
    ".agents/skills/rust-coder/SKILL.md",
    ".claude/skills/rust-coder/SKILL.md",
    "skills/rust-coder/SKILL.md",
)

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
CARGO_TEST_RE = re.compile(r"^test\s+(.+?)\s+\.\.\.\s+(ok|FAILED|ignored)\s*$", re.MULTILINE)
NEXTEST_RE = re.compile(
    r"^\s*(PASS|FAIL|SKIP)\s+\[\s*[0-9.]+s\]\s+(?:\(\s*\d+/\d+\)\s+)?(.+?)\s*$",
    re.MULTILINE,
)

PROMPT_TEMPLATE = """\
The Rust code in this repository already implements its task: it compiles, passes all tests, passes lints, \
and is committed at `HEAD`. You did not write it.

Read `{brief}` first, alone, and revise only the production Rust in scope for reading clarity. \
The house style is in `{skill}`.

Scope relative to `{base}`:
{scope_block}
Verification command (must pass with identical test names and outcomes):
`{verify_cmd}`

Leave your edits uncommitted inside this worktree and start no other agent session. \
Your closing reply goes to the author: list changes by kind, what you left alone, and `Suspected defects` (or `None`).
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


def branch_prod_rust(repo: Path, base: str) -> tuple[list[str], list[str], int]:
    """Return (new_files, modified_files, total_changed_lines) for production *.rs in base..HEAD."""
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
        return [], [], 0

    numstat = git_out(repo, "diff", "--numstat", base, "HEAD", "--", *all_prod)
    changed_lines = sum(
        int(parts[0]) + int(parts[1])
        for line in numstat.splitlines()
        if len(parts := line.split("\t")) >= 2 and parts[0].isdigit() and parts[1].isdigit()
    )
    return sorted(new_files), sorted(mod_files), changed_lines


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


def resolve_skill_rel(repo: Path) -> str:
    for rel in DEFAULT_SKILL_CANDIDATES:
        if (repo / rel).is_file():
            return rel
    return DEFAULT_SKILL_CANDIDATES[0]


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
    outcomes = [f"cargo:{name}={status}" for name, status in CARGO_TEST_RE.findall(clean)]
    outcomes.extend(f"nextest:{name}={status}" for status, name in NEXTEST_RE.findall(clean))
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


def resolve_agent_cmd(prompt: str) -> tuple[list[str], str]:
    """Return (argv, stdin_text) for the fresh-context agent harness."""
    if custom := os.environ.get("REVISE_CMD"):
        return ["bash", "-lc", custom], prompt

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
        return ["freehand", *flags, "-p", "-"], prompt

    if agent == "claude":
        flags = ["-p", "--permission-mode", "acceptEdits", "--no-session-persistence"]
        if model := os.environ.get("REVISE_MODEL"):
            flags += ["--model", model]
        return ["claude", *flags], prompt

    if agent == "codex":
        flags = ["exec", "--full-auto"]
        if model := os.environ.get("REVISE_MODEL"):
            flags += ["-m", model]
        return ["codex", *flags, "-"], prompt

    sys.exit(f"revise: unsupported REVISE_AGENT={agent!r} (expected claude|codex|freehand or REVISE_CMD)")


def validate_reviser_edits(wt: Path, allowed_existing: set[str]) -> tuple[list[str], str | None]:
    """Ensure all edits in wt are production *.rs within branch scope. Returns (paths, error)."""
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

    if not entries:
        return [], None

    changed_paths = sorted({p for _, p in entries})
    added_dirs: set[Path] = set()
    for status, path in entries:
        if not path.endswith(".rs"):
            return changed_paths, f"Refused: edited non-Rust file `{path}`."
        if is_test_rs(path):
            return changed_paths, f"Refused: edited test file `{path}`."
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


def format_scope_block(new_files: list[str], mod_files: list[str], base: str) -> str:
    lines: list[str] = []
    if new_files:
        lines.append("- New production files (`A`, full-file layout freedom):")
        lines.extend(f"  - `{p}`" for p in new_files)
    if mod_files:
        lines.append(
            f"- Modified existing files (`M`, run `git diff -U5 {base}..HEAD -- <file>` first; "
            "touch only functions/types changed by this branch or submodules extracted from them):"
        )
        lines.extend(f"  - `{p}`" for p in mod_files)
    return "\n".join(lines) + "\n"


def worker(
    repo: Path,
    base: str,
    state: Path,
    brief: Path,
    verify_cmd: str,
    new_files: list[str],
    mod_files: list[str],
) -> None:
    green = git_out(repo, "rev-parse", "HEAD")
    child_env = {**os.environ, "REVISE_ACTIVE": "1"}
    child_env.setdefault("CARGO_TARGET_DIR", str(repo / "target"))

    wt_root = Path(tempfile.mkdtemp(prefix="production-rust-revise-"))
    wt = wt_root / "wt"
    reply = ""
    final_head = green
    accepted = False
    try:
        run_git(repo, "worktree", "add", "--detach", str(wt), green)
        lock_tracked = run_git(wt, "ls-files", "--error-unmatch", "Cargo.lock", check=False).returncode == 0
        before_rc, before_tests, before_out = run_verify(wt, verify_cmd, child_env)
        if not lock_tracked:
            (wt / "Cargo.lock").unlink(missing_ok=True)
        if before_rc != 0:
            tail = "\n".join(before_out.strip().splitlines()[-20:])
            (state / "outcome").write_text(
                f"Not started: verification command failed on committed state `{green[:8]}`.\n\n{tail}\n",
                encoding="utf-8",
            )
            return

        brief_ref = str(brief.relative_to(repo)) if brief.is_relative_to(repo) else str(brief)
        prompt = PROMPT_TEMPLATE.format(
            brief=brief_ref,
            skill=resolve_skill_rel(repo),
            base=base,
            scope_block=format_scope_block(new_files, mod_files, base),
            verify_cmd=verify_cmd,
        )
        argv, stdin_text = resolve_agent_cmd(prompt)
        proc = subprocess.run(
            argv,
            cwd=wt,
            env=child_env,
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=AGENT_TIMEOUT_S,
            check=False,
        )
        reply = proc.stdout.strip()
        if proc.stderr.strip():
            (state / "agent.stderr.log").write_text(proc.stderr, encoding="utf-8")
        if not lock_tracked:
            (wt / "Cargo.lock").unlink(missing_ok=True)

        changed_paths, scope_err = validate_reviser_edits(wt, set(new_files + mod_files))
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
    finally:
        run_git(repo, "worktree", "remove", "--force", str(wt), check=False)
        shutil.rmtree(wt_root, ignore_errors=True)

    new_prod, mod_prod, _ = branch_prod_rust(repo, base)
    state_data = {
        "base": base,
        "green": green,
        "head": final_head,
        "accepted": accepted,
        "prod_tree_hash": prod_tree_hash(repo, sorted(set(new_prod + mod_prod))),
    }
    (state / "state.json").write_text(json.dumps(state_data, indent=2) + "\n", encoding="utf-8")
    (state / "outcome").write_text(f"{outcome}\n\nThe reviser's report:\n{reply}\n", encoding="utf-8")


def wait_for_outcome(state: Path, wait_s: int) -> int:
    started = time.monotonic()
    while True:
        if (state / "outcome").is_file():
            print((state / "outcome").read_text(encoding="utf-8"))
            return 0
        if wait_s > 0 and time.monotonic() - started >= wait_s:
            print("The revision is still running. Leave the tree untouched and run this command again to keep waiting.")
            return 3
        time.sleep(2)


def main() -> int:
    if os.environ.get("REVISE_ACTIVE"):
        print("You are the reviser: this command belongs to the author.")
        return 0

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
        new_files, mod_files, _ = branch_prod_rust(repo, base)
        try:
            worker(repo, base, state, brief, verify_cmd, new_files, mod_files)
        finally:
            if not (state / "outcome").is_file():
                (state / "outcome").write_text(f"The revision did not finish; see {state / 'log'}.\n", encoding="utf-8")
            (state / "running").unlink(missing_ok=True)
        return 0

    wait_s = args.wait if args.wait is not None else (100 if os.environ.get("FREEHAND_SESSION") else 0)

    if (state / "running").is_file() and not (state / "outcome").is_file():
        return wait_for_outcome(state, wait_s)
    if git_out(repo, "status", "--porcelain"):
        print("Commit the green state first: the revision starts from a clean tree and stands apart as its own commit.")
        return 2

    new_files, mod_files, changed_lines = branch_prod_rust(repo, base)
    all_prod = sorted(set(new_files + mod_files))
    if not all_prod:
        print("No production Rust changed on this branch: nothing to revise.")
        return 0

    cur_hash = prod_tree_hash(repo, all_prod)
    state_file = state / "state.json"
    if not args.force and state_file.is_file():
        prev = json.loads(state_file.read_text(encoding="utf-8"))
        if prev.get("prod_tree_hash") == cur_hash and (state / "outcome").is_file():
            print((state / "outcome").read_text(encoding="utf-8"))
            return 0

    if not args.force and changed_lines < args.min_lines:
        print(
            f"Only {changed_lines} production Rust lines changed (< {args.min_lines} threshold): "
            "skipping cold-context revision (pass --force to run anyway)."
        )
        return 0

    brief = resolve_brief(repo, args.brief)
    state.mkdir(exist_ok=True)
    (state / "outcome").unlink(missing_ok=True)
    (state / "running").write_text(git_out(repo, "rev-parse", "HEAD"), encoding="utf-8")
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
