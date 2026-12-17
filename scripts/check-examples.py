#!/usr/bin/env python3
"""Extract and compile every Rust code block in skills/ and docs on Edition 2024.

- Every ```rust block across skills/*/SKILL.md, skills/*/references/*.md, README.md,
  and CONTRIBUTING.md is compiled on Rust Edition 2024 against real tokio 1.x.
- Anti-pattern blocks (preceded by a "**Counterexample...**" or "Weak —" paragraph,
  or starting with `// Without the skill`) are compiled with `cargo check`
  to prove they are valid Rust without tripping the lints they deliberately violate.
- All idiomatic/Strong blocks are compiled AND checked with strict
  `cargo clippy --all-targets -- -D warnings -W clippy::pedantic` (allowing only
  `dead_code` because standalone reference items are not called from `main`) plus
  `cargo test`.

Stdlib only, Python 3.9+. Exits 1 on any error, 2 if cargo is unavailable.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path

DOC_GLOBS = (
    "README.md",
    "CONTRIBUTING.md",
    "skills/*/SKILL.md",
    "skills/*/references/*.md",
)
FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^`\s]*)")
WEAK_MARKER_RE = re.compile(r"^\s*(?:\*\*Counterexample\b|Weak\s*[—:-]|//\s*Without the skill)")


@dataclass(frozen=True)
class Block:
    path: str
    line: int
    index: int
    code: str
    is_weak: bool


def rel(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def find_blocks(root: Path, path: Path) -> list[Block]:
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks: list[Block] = []
    fence: str | None = None
    is_rust = False
    is_weak = False
    start = 0
    body: list[str] = []

    for line_no, text in enumerate(lines, start=1):
        match = FENCE_RE.match(text)
        if fence is None:
            if match:
                fence = match.group(2)
                lang = match.group(3).split(",")[0].lower()
                is_rust = lang == "rust"
                start = line_no + 1
                body = []
                # Look back across the prose section since the previous heading/fence for anti-pattern markers.
                is_weak = False
                for back in range(line_no - 2, -1, -1):
                    prev_line = lines[back]
                    if FENCE_RE.match(prev_line) or prev_line.lstrip().startswith("#"):
                        break
                    if WEAK_MARKER_RE.match(prev_line):
                        is_weak = True
                        break
            continue
        if (
            match
            and match.group(2).startswith(fence[0])
            and len(match.group(2)) >= len(fence)
            and not match.group(3)
        ):
            if is_rust:
                dedented = textwrap.dedent("\n".join(body))
                first_non_blank = next((ln for ln in dedented.splitlines() if ln.strip()), "")
                block_weak = is_weak or bool(WEAK_MARKER_RE.match(first_non_blank))
                blocks.append(
                    Block(
                        path=rel(root, path),
                        line=start,
                        index=len(blocks) + 1,
                        code=dedented,
                        is_weak=block_weak,
                    )
                )
            fence = None
            continue
        body.append(text)
    return blocks


def build_crate(crate_dir: Path, blocks: list[Block], strict_clippy: bool) -> dict[str, Block]:
    src_dir = crate_dir / "src"
    src_dir.mkdir(parents=True, exist_ok=True)

    uses_tokio = any("tokio::" in b.code for b in blocks)
    deps = 'tokio = { version = "1", features = ["rt", "sync", "time", "macros"] }\n' if uses_tokio else ""

    (crate_dir / "Cargo.toml").write_text(
        "[package]\n"
        'name = "doc-examples-check"\n'
        'version = "0.0.0"\n'
        'edition = "2024"\n'
        "publish = false\n\n"
        "[dependencies]\n"
        f"{deps}",
        encoding="utf-8",
    )

    mod_map: dict[str, Block] = {}
    lib_lines: list[str] = []
    if strict_clippy:
        lib_lines.append("#![allow(dead_code)]")
    else:
        lib_lines.append("#![allow(dead_code, unused, clippy::all)]")

    for idx, block in enumerate(blocks, start=1):
        mod_name = f"example_{idx:03d}"
        mod_file = src_dir / f"{mod_name}.rs"
        mod_file.write_text(block.code + "\n", encoding="utf-8")
        mod_map[f"src/{mod_name}.rs"] = block
        lib_lines.append(f"pub mod {mod_name};")

    (src_dir / "lib.rs").write_text("\n".join(lib_lines) + "\n", encoding="utf-8")
    return mod_map


def run_cargo(
    crate_dir: Path,
    target_dir: Path,
    cargo_args: list[str],
    rustc_args: list[str],
    mod_map: dict[str, Block],
) -> list[str]:
    cmd = [
        "cargo",
        *cargo_args,
        "--manifest-path",
        str(crate_dir / "Cargo.toml"),
        "--target-dir",
        str(target_dir),
        "--message-format=json",
    ]
    if rustc_args:
        cmd.extend(["--", *rustc_args])
    proc = subprocess.run(cmd, cwd=crate_dir, capture_output=True, text=True, check=False)
    errors: list[str] = []
    seen: set[str] = set()
    for raw in proc.stdout.splitlines():
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if obj.get("reason") != "compiler-message":
            continue
        msg = obj.get("message") or {}
        level = msg.get("level")
        if level not in ("error", "warning"):
            continue
        spans = msg.get("spans") or []
        span = next((s for s in spans if s.get("is_primary")), spans[0] if spans else {})
        fname = (span.get("file_name") or "").replace("\\", "/")
        block = mod_map.get(fname)
        if block is not None:
            orig_line = block.line + int(span.get("line_start", 1)) - 1
            entry = f"{block.path}:{orig_line}: [{level}] {msg.get('message')}"
        elif level == "error":
            entry = f"{fname}:{span.get('line_start', 1)}: [{level}] {msg.get('message')}"
        else:
            continue
        if entry not in seen:
            seen.add(entry)
            errors.append(entry)
    if proc.returncode != 0 and not errors:
        errors.append(proc.stderr.strip() or f"cargo {' '.join(cargo_args)} exited {proc.returncode}")
    return errors


def main() -> int:
    if not shutil.which("cargo"):
        print("check-examples: cargo not found on PATH", file=sys.stderr)
        return 2

    root = Path(__file__).resolve().parents[1]
    files = sorted({p for pat in DOC_GLOBS for p in root.glob(pat) if p.is_file()})
    blocks: list[Block] = []
    for path in files:
        blocks.extend(find_blocks(root, path))

    if not blocks:
        print("check-examples: no Rust blocks found", file=sys.stderr)
        return 1

    strong_blocks = [b for b in blocks if not b.is_weak]
    weak_blocks = [b for b in blocks if b.is_weak]

    all_errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="production-rust-examples-") as tmp:
        tmp_path = Path(tmp)
        target_dir = tmp_path / "target"

        if strong_blocks:
            strong_dir = tmp_path / "strong"
            strong_map = build_crate(strong_dir, strong_blocks, strict_clippy=True)
            all_errors.extend(
                run_cargo(
                    strong_dir,
                    target_dir,
                    ["clippy", "--all-targets"],
                    ["-D", "warnings", "-W", "clippy::pedantic"],
                    strong_map,
                )
            )
            if not all_errors:
                test_proc = subprocess.run(
                    [
                        "cargo",
                        "test",
                        "--manifest-path",
                        str(strong_dir / "Cargo.toml"),
                        "--target-dir",
                        str(target_dir),
                    ],
                    cwd=strong_dir,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if test_proc.returncode != 0:
                    all_errors.append(test_proc.stdout + "\n" + test_proc.stderr)

        if weak_blocks:
            weak_dir = tmp_path / "weak"
            weak_map = build_crate(weak_dir, weak_blocks, strict_clippy=False)
            all_errors.extend(run_cargo(weak_dir, target_dir, ["check"], [], weak_map))

    if all_errors:
        for err in all_errors:
            print(err)
        print(f"\nFAILED: {len(all_errors)} diagnostic(s) across {len(blocks)} Rust blocks.")
        return 1

    print(
        f"OK: {len(blocks)} Rust blocks compiled on Edition 2024 "
        f"({len(strong_blocks)} strong blocks verified with strict clippy::pedantic + cargo test, "
        f"{len(weak_blocks)} anti-pattern blocks compiled with cargo check, 0 skipped)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
