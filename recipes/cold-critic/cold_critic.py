#!/usr/bin/env python3
"""Launch a cold read-only Rust critic (`api` or `mech`) with a pointer-only brief.

Instead of parsing Rust in Python or stuffing truncated files into stdin, this launcher gives
the fresh read-only model direct read access to the repository (rubric, branch diff, crate
`src/`, workspace callers, and dependency types) and enforces that the working tree and `HEAD`
stay untouched. Use native read-only `reviewer` subagents directly in Claude Code / Codex /
OpenCode; use this CLI as the uniform fallback for FreeHand and terminal runs.

Usage:
    cold_critic.py {api,mech} [CRATE_DIR] [--contract FILE] [--brownfield] [--base REF]
                   [--files PATH ...] [--rubric FILE] [--effort LEVEL] [--timeout SEC]
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _agent_cli as cli

CRITIC_CONFIG: dict[str, dict[str, object]] = {
    "api": {
        "rubric": ".agents/skills/rust-coder/references/api-critic.md",
        "fallback_rubric": "skills/rust-coder/references/api-critic.md",
        "timeout_s": 240,
        "env_prefixes": ("API_CRITIC", "CRITIC"),
        "brownfield_note": (
            "Brownfield public-seam evolution: start with `{diff_cmd}` and `{status_cmd}`; "
            "flag unintended breakage to untouched public APIs or callers."
        ),
    },
    "mech": {
        "rubric": ".agents/skills/rust-coder/references/mech-critic.md",
        "fallback_rubric": "skills/rust-coder/references/mech-critic.md",
        "timeout_s": 300,
        "env_prefixes": ("MECH_CRITIC", "CRITIC"),
        "brownfield_note": (
            "Brownfield crate evolution: start with `{diff_cmd}` and `{status_cmd}`; "
            "focus strictly on new/modified runtime paths and unintended breakage of untouched pre-existing behavior."
        ),
    },
}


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


def _default_base(repo: Path) -> str:
    if _run_git(repo, "rev-parse", "--verify", "-q", "origin/main").returncode == 0:
        proc = _run_git(repo, "merge-base", "origin/main", "HEAD")
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    proc = _run_git(repo, "rev-list", "--max-parents=0", "HEAD")
    return proc.stdout.strip().splitlines()[0] if proc.returncode == 0 and proc.stdout.strip() else "HEAD"


def _resolve_rubric(repo: Path, target_dir: Path, kind: str, explicit: Path | None) -> Path:
    if explicit:
        resolved = explicit.resolve()
        if not resolved.is_file():
            sys.exit(f"{kind}-critic: rubric file not found: {explicit}")
        return resolved
    cfg = CRITIC_CONFIG[kind]
    for root in (repo, target_dir):
        for rel in (str(cfg["rubric"]), str(cfg["fallback_rubric"])):
            cand = root / rel
            if cand.is_file():
                return cand.resolve()
    sys.exit(f"{kind}-critic: rubric not found at {cfg['rubric']} (pass --rubric FILE)")


def _working_tree_digest(repo: Path) -> str:
    """Hash `HEAD`, branch ref, tracked diffs, and untracked files so read-only safety is verified even on FreeHand."""
    if _run_git(repo, "rev-parse", "--is-inside-work-tree").returncode != 0:
        return ""
    hasher = hashlib.sha256()
    for git_args in (
        ("rev-parse", "--verify", "-q", "HEAD"),
        ("symbolic-ref", "-q", "HEAD"),
        ("status", "--porcelain", "-uall"),
        ("diff", "--no-ext-diff", "--binary"),
        ("diff", "--cached", "--no-ext-diff", "--binary"),
    ):
        proc = _run_git(repo, *git_args)
        hasher.update(proc.stdout.encode("utf-8", errors="surrogateescape"))
        hasher.update(b"\0")
    untracked = _run_git(repo, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
    for rel in sorted(p.strip() for p in untracked if p.strip()):
        full = repo / rel
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        if full.is_file():
            hasher.update(full.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _rel_or_abs(path: Path, repo: Path) -> str:
    if path == repo:
        return "."
    return path.relative_to(repo).as_posix() if path.is_relative_to(repo) else str(path)


def _build_prompt(
    *,
    kind: str,
    repo: Path,
    target_dir: Path,
    workspace_diff_mode: bool,
    rubric_path: Path,
    contract_path: Path | None,
    brownfield: bool,
    base_ref: str | None,
    focus_files: list[Path] | None,
) -> tuple[str, list[Path]]:
    cfg = CRITIC_CONFIG[kind]
    target_rel = _rel_or_abs(target_dir, repo)
    rubric_rel = _rel_or_abs(rubric_path, repo)
    extra_dirs: list[Path] = []
    if not rubric_path.is_relative_to(repo):
        extra_dirs.append(rubric_path.parent)

    scope_label = "the workspace branch diff" if workspace_diff_mode else f"`{target_rel}`"
    diff_cmd = f"git diff {base_ref}" if workspace_diff_mode else f"git diff {base_ref} -- {target_rel}"
    status_cmd = "git status -s" if workspace_diff_mode else f"git status -s -- {target_rel}"

    lines = [
        f"Read `{rubric_rel}` first, then perform a cold read-only `{kind}` critique of {scope_label}.",
        "",
        "Scope & navigation:",
    ]
    if workspace_diff_mode:
        lines.append(
            "- Target scope: virtual workspace root — inspect the changed crates and their `Cargo.toml`/`src/` directly."
        )
    else:
        lines.append(f"- Target crate directory: `{target_rel}` (inspect `Cargo.toml` and `src/` directly).")
    if brownfield and base_ref:
        lines.append(f"- {str(cfg['brownfield_note']).format(diff_cmd=diff_cmd, status_cmd=status_cmd)}")
    else:
        lines.append(
            f"- Check `{status_cmd}` to see uncommitted edits if any, and read the crate's "
            "`Cargo.toml`, `src/lib.rs`, and modules directly."
        )
    if focus_files:
        resolved_focus: list[str] = []
        for raw in focus_files:
            cand = raw if raw.is_absolute() else (target_dir / raw)
            if not cand.exists() and not raw.is_absolute():
                cand = Path.cwd() / raw
            resolved_focus.append(f"`{_rel_or_abs(cand.resolve(), repo)}`")
        lines.append(f"- Focus paths: {', '.join(resolved_focus)}")
    if contract_path:
        resolved_contract = contract_path.resolve()
        if resolved_contract.is_relative_to(repo):
            lines.append(f"- Task contract: read `{_rel_or_abs(resolved_contract, repo)}`.")
        else:
            extra_dirs.append(resolved_contract.parent)
            lines.append(f"- Task contract: read `{resolved_contract}`.")

    lines.extend(
        [
            "",
            "Discipline (mandatory):",
            "- Strictly read-only: NEVER create, edit, or delete any file, run git-mutating commands, or run `cargo` builds/tests.",
            (
                "- Inspect only the target crate/diff plus whichever workspace callers, dependency types, or tests are "
                "needed to verify a suspected defect (ignore test-only code as a critique target)."
            ),
            f"- Follow `{rubric_rel}`'s exact output format and verdict literal.",
        ]
    )
    return "\n".join(lines) + "\n", extra_dirs


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Launch a cold read-only Rust critic (`api` or `mech`) with direct repo read access."
    )
    parser.add_argument("kind", choices=("api", "mech"), help="Critique lens: `api` (Session 0) or `mech` (pre-freeze)")
    parser.add_argument(
        "crate_dir",
        nargs="?",
        type=Path,
        default=None,
        help="Crate directory containing src/ (optional in --brownfield mode at workspace root)",
    )
    parser.add_argument("--contract", type=Path, default=None, help="Optional task contract / spec file")
    parser.add_argument("--rubric", type=Path, default=None, help="Override rubric Markdown path")
    parser.add_argument("--effort", default=None, help="Reasoning effort override (default: env / FreeHand / high)")
    parser.add_argument("--brownfield", action="store_true", help="Focus on branch diff against --base")
    parser.add_argument("--base", default=None, help="Base git ref for diff scope (implies --brownfield)")
    parser.add_argument("--files", nargs="+", type=Path, default=None, help="Optional focus file/dir hints")
    parser.add_argument("--timeout", type=int, default=None, help="Agent timeout in seconds")
    args = parser.parse_args()

    brownfield = bool(args.brownfield or args.base)
    target_dir = (args.crate_dir or Path.cwd()).resolve()
    repo = _find_repo_root(target_dir)
    workspace_diff_mode = False
    if not (target_dir / "src").is_dir():
        if brownfield and target_dir == repo and (repo / "Cargo.toml").is_file():
            workspace_diff_mode = True
        else:
            sys.exit(
                f"{args.kind}-critic: no src/ directory found in {target_dir} "
                "(pass a crate directory, or pass --brownfield at the workspace root)"
            )
    if args.contract and not args.contract.resolve().is_file():
        sys.exit(f"{args.kind}-critic: contract file not found: {args.contract}")

    rubric_path = _resolve_rubric(repo, target_dir, args.kind, args.rubric)
    base_ref = args.base or (_default_base(repo) if brownfield else None)
    cfg = CRITIC_CONFIG[args.kind]
    timeout_s = args.timeout if args.timeout is not None else int(cfg["timeout_s"])
    prompt, extra_dirs = _build_prompt(
        kind=args.kind,
        repo=repo,
        target_dir=target_dir,
        workspace_diff_mode=workspace_diff_mode,
        rubric_path=rubric_path,
        contract_path=args.contract,
        brownfield=brownfield,
        base_ref=base_ref,
        focus_files=args.files,
    )

    before_digest = _working_tree_digest(repo)
    timed_out = False
    rc = 0
    reply = ""
    stderr = ""
    with tempfile.TemporaryDirectory(prefix=f"prod-rust-{args.kind}-critic-") as tmp:
        spec = cli.resolve_agent_cmd(
            mode="read-only",
            label=f"{args.kind}-critic",
            env_prefixes=cfg["env_prefixes"],  # type: ignore[arg-type]
            cwd=repo,
            tmp_dir=Path(tmp),
            extra_dirs=extra_dirs,
            explicit_effort=args.effort,
            default_effort="high",
        )
        started = time.monotonic()
        try:
            rc, reply, stderr = cli.run_agent(
                spec,
                prompt,
                cwd=repo,
                base_env=os.environ.copy(),
                timeout_s=timeout_s,
            )
        except subprocess.TimeoutExpired:
            timed_out = True
        elapsed_s = round(time.monotonic() - started, 1)

    after_digest = _working_tree_digest(repo)
    if after_digest != before_digest:
        suffix = f" (before timing out after {timeout_s}s)" if timed_out else ""
        sys.stderr.write(
            f"{args.kind}-critic ({spec.agent}): ERROR — read-only critic mutated repository state{suffix}! "
            "Inspect `git status` and `git log -1` and revert unintended changes.\n"
        )
        return 2

    if timed_out:
        sys.stderr.write(f"{args.kind}-critic ({spec.agent}): timed out after {timeout_s}s\n")
        return 124

    if rc != 0:
        sys.stderr.write(stderr or reply or f"{args.kind}-critic ({spec.agent}): exited {rc}\n")
        return rc

    sys.stderr.write(f"{args.kind}-critic ({spec.agent}, {elapsed_s}s):\n")
    sys.stdout.write(reply + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
