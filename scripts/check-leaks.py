#!/usr/bin/env python3
"""Scan the repository for accidental private/workstation leaks, Cyrillic prose, and secrets.

Runs universal hygiene checks by default, optional local pattern files via
`--extra-patterns-file <path>`, and `gitleaks dir --redact .` when installed.

Stdlib only, Python 3.9+. Exits 1 on any violation.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {".git", "target", "__pycache__", ".venv", "dist", "node_modules"}
TEXT_EXTS = {
    ".md",
    ".toml",
    ".json",
    ".yml",
    ".yaml",
    ".py",
    ".rs",
    ".sh",
    ".txt",
    ".svg",
    ".gitignore",
    "",
}

BUILTIN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("local macOS/Linux user path", re.compile(r"(?:/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/)")),
    ("local Windows user path", re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\")),
    ("Cyrillic character (repo must be 100% English)", re.compile(r"[\u0400-\u04FF]")),
    ("private key header", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]


def is_text_file(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXTS:
        return True
    return path.name in {"LICENSE-MIT", "LICENSE-APACHE", ".gitignore"}


def scan_files(root: Path, extra_patterns: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    findings: list[str] = []
    self_path = Path(__file__).resolve()
    patterns = [*BUILTIN_PATTERNS, *extra_patterns]

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if not is_text_file(path):
            continue
        if path.resolve() == self_path:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel_path = path.relative_to(root).as_posix()
        for line_no, line in enumerate(text.splitlines(), start=1):
            for label, regex in patterns:
                if regex.search(line):
                    findings.append(f"{rel_path}:{line_no}: {label}: {line.strip()[:120]}")
    return findings


def load_extra_patterns(file_path: Path) -> list[tuple[str, re.Pattern[str]]]:
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for raw in file_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append((f"forbidden pattern ({line})", re.compile(line, re.IGNORECASE)))
    return patterns


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--extra-patterns-file", type=Path, default=None, help="optional newline-delimited regex denylist")
    parser.add_argument("--skip-gitleaks", action="store_true", help="skip invoking gitleaks CLI")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    extra = load_extra_patterns(args.extra_patterns_file) if args.extra_patterns_file else []
    findings = scan_files(root, extra)

    if not args.skip_gitleaks and shutil.which("gitleaks"):
        proc = subprocess.run(
            ["gitleaks", "dir", "--redact", "--no-banner", str(root)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            findings.append("gitleaks dir detected potential secrets:\n" + (proc.stderr or proc.stdout).strip())

    if findings:
        for item in findings:
            print(item)
        print(f"\nFAILED: {len(findings)} leak/hygiene violation(s) found.")
        return 1

    gitleaks_note = " + gitleaks dir" if (not args.skip_gitleaks and shutil.which("gitleaks")) else ""
    print(f"OK: zero leaks, zero private paths, zero non-English prose{gitleaks_note}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
