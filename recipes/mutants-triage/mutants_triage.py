#!/usr/bin/env python3
"""Run `cargo-mutants` scoped to a branch diff or package and filter boilerplate survivors.

Outputs surviving high-signal logic, boundary, cleanup, and security/redaction mutants for
triage under `.agents/skills/rust-coder/references/mutation-triage.md` (no Rust AST parsing
in Python — parses only `cargo-mutants`'s standard `mutants.out/*.txt` reports).

Usage:
    mutants_triage.py [--package PKG] [--file PATH] [--base REF] [--all-package]
                      [--jobs N] [--timeout SEC] [--out FILE] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_CARGO_MUTANTS_VERSION = "27.1.0"
BOILERPLATE_EXPECTING_RE = re.compile(r"Visitor.*>::expecting\b")
FMT_IMPL_RE = re.compile(r"replace <impl (?:std::)?fmt::(Debug|Display) for ([^>]+)>::fmt\b")
LINE_LOC_RE = re.compile(r"^([^:\s]+):(\d+):(\d+):\s*(.+)$")
SECURITY_HINT_RE = re.compile(
    r"redact|secret|token|password|credential|pickupcode|payload|apikey|api_key|bearer|private",
    re.IGNORECASE,
)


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


def _resolve_mutants_cmd() -> list[str]:
    version = os.environ.get("CARGO_MUTANTS_VERSION", DEFAULT_CARGO_MUTANTS_VERSION).strip() or DEFAULT_CARGO_MUTANTS_VERSION
    if shutil.which("mise"):
        return ["mise", "exec", f"cargo:cargo-mutants@{version}", "--", "cargo-mutants", "mutants"]
    if shutil.which("cargo-mutants"):
        return ["cargo-mutants", "mutants"]
    if shutil.which("cargo"):
        return ["cargo", "mutants"]
    sys.exit("mutants-triage: neither `mise`, `cargo-mutants`, nor `cargo` found on PATH")


def classify_missed(repo_dir: Path, line: str) -> tuple[str, str]:
    """Return `('boilerplate' | 'high_signal', reason)` for one `missed.txt` survivor line."""
    text = line.strip()
    if BOILERPLATE_EXPECTING_RE.search(text):
        return "boilerplate", "serde Visitor::expecting string"
    m_fmt = FMT_IMPL_RE.search(text)
    if m_fmt:
        trait_name, type_name = m_fmt.group(1), m_fmt.group(2)
        if trait_name == "Display":
            if SECURITY_HINT_RE.search(type_name):
                return "high_signal", "security-sensitive Display"
            return "boilerplate", "non-security fmt::Display"
        if SECURITY_HINT_RE.search(type_name):
            return "high_signal", "redacted/secret fmt::Debug"
        m_loc = LINE_LOC_RE.match(text)
        if m_loc:
            rel_path, ln_no = m_loc.group(1), int(m_loc.group(2))
            src_path = repo_dir / rel_path
            if src_path.is_file():
                lines = src_path.read_text(encoding="utf-8", errors="replace").splitlines()
                window = "\n".join(lines[max(0, ln_no - 6) : min(len(lines), ln_no + 8)])
                if SECURITY_HINT_RE.search(window):
                    return "high_signal", "redacted fmt::Debug body"
        return "boilerplate", "non-security fmt::Debug"
    return "high_signal", "logic/boundary/contract mutant"


def _build_branch_diff(repo: Path, base: str, target_file: str | None) -> str:
    """Capture tracked branch + working-tree diff relative to `base` (plus untracked `.rs` files)."""
    diff_args = ["diff", "--no-ext-diff", base]
    if target_file:
        diff_args += ["--", target_file]
    else:
        diff_args += ["--", "*.rs"]
    diff_text = _run_git(repo, *diff_args).stdout

    untracked_args = ["ls-files", "--others", "--exclude-standard"]
    untracked_args += ["--", target_file] if target_file else ["--", "*.rs"]
    untracked = [p.strip() for p in _run_git(repo, *untracked_args).stdout.splitlines() if p.strip()]
    extra_parts: list[str] = []
    for rel in sorted(untracked):
        proc = _run_git(repo, "diff", "--no-index", "--no-ext-diff", "--", "/dev/null", rel)
        if proc.stdout:
            # Normalize `git diff --no-index /dev/null rel` header to standard `a/rel` / `b/rel`
            normalized = proc.stdout.replace("a//dev/null", "a/dev/null")
            extra_parts.append(normalized)
    if extra_parts:
        if diff_text and not diff_text.endswith("\n"):
            diff_text += "\n"
        diff_text += "\n".join(extra_parts)
    return diff_text


def _read_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run cargo-mutants on branch diff or package and emit high-signal survivors for mutation triage."
    )
    parser.add_argument("--package", "-p", default=None, help="Cargo package name to mutate")
    parser.add_argument("--file", default=None, help="Optional file glob/path filter passed to cargo-mutants")
    parser.add_argument("--base", default=None, help="Git base ref for --in-diff (default: merge-base with origin/main)")
    parser.add_argument(
        "--all-package",
        action="store_true",
        help="Mutate the entire --package instead of scoping via --in-diff",
    )
    parser.add_argument("-j", "--jobs", type=int, default=4, help="Parallel cargo-mutants jobs (default: 4)")
    parser.add_argument("--timeout", type=int, default=20, help="Per-mutant test timeout in seconds (default: 20)")
    parser.add_argument("--offline", action="store_true", help="Pass --cargo-arg=--offline instead of --locked")
    parser.add_argument("--out", type=Path, default=None, help="Write JSON triage report to this file path")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON report to stdout")
    args = parser.parse_args()

    repo = _find_repo_root(Path.cwd())
    if args.all_package and not args.package:
        sys.exit("mutants-triage: --all-package requires --package <PKG>")

    with tempfile.TemporaryDirectory(prefix="prod-rust-mutants-triage-") as tmp:
        tmp_dir = Path(tmp)
        mut_out = tmp_dir / "out"
        mut_out.mkdir()

        cmd = _resolve_mutants_cmd()
        if shutil.which("cargo-nextest"):
            cmd += ["--test-tool", "nextest"]
        cmd += [
            "--cargo-arg=--offline" if args.offline else "--cargo-arg=--locked",
            "-j",
            str(args.jobs),
            "--timeout",
            str(args.timeout),
            "--output",
            str(mut_out),
        ]
        if args.package:
            cmd += ["--package", args.package]
        if args.file:
            cmd += ["--file", args.file]

        base_ref: str | None = None
        if not args.all_package:
            base_ref = args.base or _default_base(repo)
            diff_text = _build_branch_diff(repo, base_ref, args.file)
            if not diff_text.strip():
                empty_report = {
                    "base": base_ref,
                    "package": args.package,
                    "skipped": True,
                    "reason": "no Rust diff in scope",
                    "killed": 0,
                    "viable": 0,
                    "missed_high_signal": 0,
                    "missed_boilerplate": 0,
                    "logic_kill_pct": 100.0,
                    "surviving_high_signal_mutants": [],
                }
                if args.out:
                    args.out.parent.mkdir(parents=True, exist_ok=True)
                    args.out.write_text(json.dumps(empty_report, indent=2) + "\n", encoding="utf-8")
                if args.as_json:
                    print(json.dumps(empty_report, indent=2))
                else:
                    print(f"mutants-triage: no Rust diff relative to {base_ref[:12]} — nothing to mutate.")
                return 0
            patch_path = tmp_dir / "scope.patch"
            patch_path.write_text(diff_text, encoding="utf-8")
            cmd += ["--in-diff", str(patch_path)]

        env = os.environ.copy()
        env.pop("FREEHAND_SESSION", None)
        started = time.monotonic()
        proc = subprocess.run(cmd, cwd=repo, env=env, capture_output=True, text=True, check=False)
        elapsed_s = round(time.monotonic() - started, 1)

        mdir = mut_out / "mutants.out"
        if not mdir.is_dir() and proc.returncode not in (0, 2, 3):
            detail = (proc.stderr or proc.stdout).strip()
            sys.stderr.write(f"mutants-triage: cargo-mutants failed (rc={proc.returncode}):\n{detail}\n")
            return proc.returncode or 1

        caught = _read_lines(mdir / "caught.txt")
        missed = _read_lines(mdir / "missed.txt")
        timeouts = _read_lines(mdir / "timeout.txt")
        unviable = _read_lines(mdir / "unviable.txt")

        high_signal: list[dict[str, str]] = []
        boilerplate: list[dict[str, str]] = []
        for item in missed:
            kind, reason = classify_missed(repo, item)
            entry = {"mutant": item, "reason": reason}
            if kind == "high_signal":
                high_signal.append(entry)
            else:
                boilerplate.append(entry)

        killed = len(caught) + len(timeouts)
        viable = killed + len(missed)
        logic_viable = killed + len(high_signal)
        raw_pct = round(100.0 * killed / viable, 1) if viable else 100.0
        logic_pct = round(100.0 * killed / logic_viable, 1) if logic_viable else 100.0

        report = {
            "base": base_ref,
            "package": args.package,
            "rc": proc.returncode,
            "elapsed_s": elapsed_s,
            "caught": len(caught),
            "timeout": len(timeouts),
            "missed_total": len(missed),
            "missed_high_signal": len(high_signal),
            "missed_boilerplate": len(boilerplate),
            "unviable": len(unviable),
            "viable": viable,
            "raw_kill_pct": raw_pct,
            "logic_kill_pct": logic_pct,
            "surviving_high_signal_mutants": high_signal,
        }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(
            f"mutants-triage ({elapsed_s}s): killed={killed}/{viable} "
            f"(raw={raw_pct}%, logic={logic_pct}%, high_signal_missed={len(high_signal)}, "
            f"boilerplate={len(boilerplate)})"
        )
        for item in high_signal:
            print(f"  - {item['mutant']} [{item['reason']}]")
        if args.out:
            print(f"Report written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
