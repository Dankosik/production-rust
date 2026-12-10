#!/usr/bin/env python3
"""Run a mechanical Cross-Test Oracle + cold read-only Design-It-Twice selector over two branches.

Given two green implementations (`branch_a` and `branch_b`) built against the same Session 0 API:
  1. Mechanically cross-tests `branch_b/tests/` against `branch_a` and `branch_a/tests/` against
     `branch_b` in isolated temporary copies (reusing `CARGO_TARGET_DIR` for fast warm builds).
  2. Launches a cold read-only selector agent via `scripts/_agent_cli.py` with a pointer-only brief
     (zero code stuffing or truncation), enforces read-only integrity of both branches via SHA-256
     tree digests, validates the JSON synthesis plan, and prints/writes `SYNTHESIS_PLAN.json`.

Usage:
    design_synth.py <BRANCH_A> <BRANCH_B> [CRATE_SUBDIR] [--contract FILE] [--package PKG]
                    [--rubric FILE] [--output FILE] [--effort LEVEL] [--timeout SEC]
                    [--no-cross-test]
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _agent_cli as cli

DEFAULT_RUBRIC = ".agents/skills/rust-coder/references/design-synthesizer.md"
FALLBACK_RUBRIC = "skills/rust-coder/references/design-synthesizer.md"
DEFAULT_TIMEOUT_S = 600


def _resolve_rubric(repo: Path, branch_a: Path, explicit: Path | None) -> Path:
    if explicit:
        resolved = explicit.resolve()
        if not resolved.is_file():
            sys.exit(f"design-synth: rubric file not found: {explicit}")
        return resolved
    for root in (repo, branch_a):
        for rel in (DEFAULT_RUBRIC, FALLBACK_RUBRIC):
            cand = root / rel
            if cand.is_file():
                return cand.resolve()
    sys.exit(f"design-synth: rubric not found at {DEFAULT_RUBRIC} (pass --rubric FILE)")


def _tree_digest(root: Path) -> str:
    hasher = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if any(part in (".git", "target") for part in p.relative_to(root).parts):
            continue
        if p.is_file():
            hasher.update(p.relative_to(root).as_posix().encode("utf-8"))
            hasher.update(b"\0")
            hasher.update(p.read_bytes())
            hasher.update(b"\0")
    return hasher.hexdigest()


def _crate_dir(branch_root: Path, crate_subdir: str) -> Path:
    return branch_root if crate_subdir in ("", ".") else (branch_root / crate_subdir)


def _export_crate(branch_root: Path, crate_subdir: str, dest: Path) -> None:
    cdir = _crate_dir(branch_root, crate_subdir)
    if not (cdir / "src").is_dir():
        sys.exit(f"design-synth: no src/ directory found in {cdir}")
    dest.mkdir(parents=True, exist_ok=True)
    for rel in ("Cargo.toml", "src", "tests"):
        src = cdir / rel
        if src.is_dir():
            shutil.copytree(src, dest / rel)
        elif src.is_file():
            shutil.copy2(src, dest / rel)


def _cross_test_one(
    *,
    src_branch: Path,
    test_branch: Path,
    crate_subdir: str,
    package: str | None,
    target_dir: Path | None,
) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="prod-rust-xtest-") as td:
        work = Path(td) / "repo"
        shutil.copytree(
            src_branch,
            work,
            ignore=shutil.ignore_patterns("target", ".git"),
        )
        src_tests = _crate_dir(test_branch, crate_subdir) / "tests"
        dst_tests = _crate_dir(work, crate_subdir) / "tests"
        shutil.rmtree(dst_tests, ignore_errors=True)
        if src_tests.is_dir():
            shutil.copytree(src_tests, dst_tests)

        cmd = ["cargo", "test", "--locked", "--tests"]
        if package:
            cmd += ["-p", package]
        env = os.environ.copy()
        env.pop("FREEHAND_SESSION", None)
        if target_dir is not None:
            env.setdefault("CARGO_TARGET_DIR", str(target_dir))
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=300, check=False)
        comb = proc.stdout + "\n" + proc.stderr
        passed = len(re.findall(r"^test .+ \.\.\. ok$", comb, re.MULTILINE))
        failed = re.findall(r"^test (.+) \.\.\. FAILED$", comb, re.MULTILINE)
        compile_error = proc.returncode != 0 and passed == 0 and len(failed) == 0
        return {
            "rc": proc.returncode,
            "passed": passed,
            "failed_count": len(failed),
            "failed_names": failed,
            "compile_error": compile_error,
        }


def _extract_json(reply: str) -> dict[str, object]:
    text = reply.strip()
    if text.startswith("```"):
        m = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
        if m:
            text = m.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("selector reply did not contain a JSON object") from None
        data = json.loads(text[start : end + 1])
    if not isinstance(data, dict) or data.get("winner") not in ("branch_a", "branch_b"):
        raise ValueError(f"selector JSON missing valid `winner` ('branch_a' | 'branch_b'): {data!r}")
    return data


def _build_prompt(*, rubric_path: Path, contract_path: Path | None) -> str:
    lines = [
        f"Read `{rubric_path}` first, then inspect `cross_tests.json`, `branch_a/`, and `branch_b/` directly in the current directory.",
    ]
    if contract_path is not None:
        lines.append(f"- Task contract: read `{contract_path}` directly.")
    lines.extend(
        [
            "",
            "Discipline (mandatory):",
            "- Strictly read-only: NEVER create, edit, or delete any file, or run `cargo` builds/tests.",
            "- Output ONLY the valid JSON object matching the schema in the rubric (no surrounding prose).",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Cross-test two parallel Rust implementations and run a cold read-only Design-It-Twice selector."
    )
    parser.add_argument("branch_a", type=Path, help="First implementation repo/worktree directory")
    parser.add_argument("branch_b", type=Path, help="Second implementation repo/worktree directory")
    parser.add_argument("crate_subdir", nargs="?", default=".", help="Crate subdirectory relative to branch root")
    parser.add_argument("--contract", type=Path, default=None, help="Optional task contract / spec file")
    parser.add_argument("--package", "-p", default=None, help="Cargo package name (for workspace crates)")
    parser.add_argument("--rubric", type=Path, default=None, help="Override design-synthesizer.md path")
    parser.add_argument("--output", "-o", type=Path, default=None, help="Write validated JSON synthesis plan here")
    parser.add_argument("--effort", default=None, help="Reasoning effort override (default: env / high)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="Selector timeout in seconds")
    parser.add_argument("--no-cross-test", action="store_true", help="Skip cargo cross-test oracle")
    args = parser.parse_args()

    branch_a = args.branch_a.resolve()
    branch_b = args.branch_b.resolve()
    if not branch_a.is_dir() or not branch_b.is_dir():
        sys.exit("design-synth: both branch_a and branch_b must be existing directories")
    if args.contract and not args.contract.resolve().is_file():
        sys.exit(f"design-synth: contract file not found: {args.contract}")

    repo = Path.cwd().resolve()
    rubric_path = _resolve_rubric(repo, branch_a, args.rubric)
    contract_path = args.contract.resolve() if args.contract else None
    target_dir = Path(os.environ["CARGO_TARGET_DIR"]).resolve() if os.environ.get("CARGO_TARGET_DIR") else (
        (branch_a / "target").resolve() if (branch_a / "target").is_dir() else None
    )

    if args.no_cross_test:
        cross_tests: dict[str, object] = {"skipped": True}
    else:
        cross_tests = {
            "branch_b_tests_on_branch_a": _cross_test_one(
                src_branch=branch_a,
                test_branch=branch_b,
                crate_subdir=args.crate_subdir,
                package=args.package,
                target_dir=target_dir,
            ),
            "branch_a_tests_on_branch_b": _cross_test_one(
                src_branch=branch_b,
                test_branch=branch_a,
                crate_subdir=args.crate_subdir,
                package=args.package,
                target_dir=target_dir,
            ),
        }

    with tempfile.TemporaryDirectory(prefix="prod-rust-design-synth-") as tmp:
        stage = Path(tmp)
        _export_crate(branch_a, args.crate_subdir, stage / "branch_a")
        _export_crate(branch_b, args.crate_subdir, stage / "branch_b")
        (stage / "cross_tests.json").write_text(json.dumps(cross_tests, indent=2) + "\n", encoding="utf-8")

        before_a = _tree_digest(stage / "branch_a")
        before_b = _tree_digest(stage / "branch_b")

        extra_dirs = [rubric_path.parent]
        if contract_path is not None:
            extra_dirs.append(contract_path.parent)
        prompt = _build_prompt(rubric_path=rubric_path, contract_path=contract_path)

        spec = cli.resolve_agent_cmd(
            mode="read-only",
            label="design-synth",
            env_prefixes=("DESIGN_SYNTH", "CRITIC"),
            cwd=stage,
            tmp_dir=stage,
            extra_dirs=extra_dirs,
            explicit_effort=args.effort,
            default_effort="high",
        )
        started = time.monotonic()
        try:
            rc, reply, stderr = cli.run_agent(
                spec,
                prompt,
                cwd=stage,
                base_env=os.environ.copy(),
                timeout_s=args.timeout,
            )
        except subprocess.TimeoutExpired:
            sys.stderr.write(f"design-synth ({spec.agent}): timed out after {args.timeout}s\n")
            return 124
        elapsed_s = round(time.monotonic() - started, 1)

        if _tree_digest(stage / "branch_a") != before_a or _tree_digest(stage / "branch_b") != before_b:
            sys.stderr.write(f"design-synth ({spec.agent}): ERROR — read-only selector mutated staged branch files!\n")
            return 2

    if rc != 0:
        sys.stderr.write(stderr or reply or f"design-synth ({spec.agent}): exited {rc}\n")
        return rc

    try:
        plan = _extract_json(reply)
    except ValueError as exc:
        sys.stderr.write(f"design-synth ({spec.agent}): invalid JSON reply: {exc}\n{reply[:800]}\n")
        return 1

    plan["cross_tests"] = cross_tests
    rendered = json.dumps(plan, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    sys.stderr.write(f"design-synth ({spec.agent}, {elapsed_s}s): winner={plan['winner']}\n")
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
