#!/usr/bin/env python3
"""Optional FreeHand pre_bash / post_bash skill-reference pre-flight hook.

Ensures a bash-first agent reads the matching production-rust SKILL.md and
references/*.md files once per session before its first .rs or .sql edit.
Zero hardcoded machine or repository paths; stdlib only (Python 3.9+).
"""
from __future__ import annotations

import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

FREEHAND_HOME = Path(os.environ.get("FREEHAND_HOME") or (Path.home() / ".freehand"))
STATE_DIR = FREEHAND_HOME / "hook-state"
STATE_TTL_SECS = 14 * 86400
CODER_TOPICS = frozenset({
    "api-and-traits",
    "deep-seams",
    "error-chains",
    "ownership",
    "representation",
    "responsibility",
})
TOKIO_REFS = frozenset({"cancel-and-leases", "execution-lifetime"})
EXAMPLES = {f"{topic}-examples": topic for topic in CODER_TOPICS}


def selected_references() -> set[str] | None:
    """Only an explicit, valid task scope can narrow the default reads."""
    names = {s.strip() for s in os.environ.get("PRODUCTION_RUST_REFS", "").split(",")}
    if names == {"mechanical"}:
        return set()
    if not names.issubset(CODER_TOPICS | TOKIO_REFS | EXAMPLES.keys()):
        return None
    return names | {EXAMPLES[name] for name in names if name in EXAMPLES}


HEREDOC_START_RE = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?")
READER_CMD_RE = re.compile(
    r"\b(?:cat|head|tail|sed|awk|bat|less|more|nl|python3?|perl|ruby|grep|rg|view|fmt|fold|tr|wc)\b"
)
LIST_ONLY_RE = re.compile(r"^\s*(?:ls|find|tree|stat|git\s+ls-files|rg\s+--files)\b")
WRITE_EXT_RE = re.compile(
    r"(?:>>?\s*['\"]?[^\s'\"`;&|]+\.(?P<ext1>rs|sql)\b"
    r"|\btee(?:\s+-a)?\s+['\"]?[^\s'\"`;&|]+\.(?P<ext2>rs|sql)\b"
    r"|\b(?:sed|perl)\s+[^\n;&|]*-i[^\n;&|]*\.(?P<ext3>rs|sql)\b"
    r"|\bsd\b[^\n;&|]*\.(?P<ext4>rs|sql)\b"
    r"|\b(?:cp|mv)\s+[^\n;&|]*\.(?P<ext5>rs|sql)\b"
    r"|(?:\bopen\s*\(|\bwrite_text\s*\(|\bwrite_bytes\s*\()[\s\S]*?\.(?P<ext6>rs|sql)\b"
    r"|\.(?P<ext7>rs|sql)['\"][\s\S]*?(?:write_text|write_bytes|,\s*['\"][wa])"
    r")",
    re.MULTILINE,
)


def strip_heredoc_bodies(command: str) -> str:
    out: list[str] = []
    delimiter: str | None = None
    for line in command.splitlines():
        if delimiter is not None:
            if line.strip() == delimiter:
                delimiter = None
            continue
        out.append(line)
        match = HEREDOC_START_RE.search(line)
        if match:
            delimiter = match.group(1)
    return "\n".join(out)


def expand_braces(token: str) -> list[str]:
    match = re.search(r"\{([^{}]+)\}", token)
    if not match:
        return [token]
    prefix, suffix = token[: match.start()], token[match.end() :]
    out: list[str] = []
    for option in match.group(1).split(","):
        out.extend(expand_braces(prefix + option + suffix))
    return out


def find_repo_root(cwd: Path) -> Path:
    try:
        res = subprocess.run(
            ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return Path(res.stdout.strip()).resolve()
    except OSError:
        pass
    return cwd.resolve()


def discover_skill_roots(cwd: Path, repo_root: Path) -> list[Path]:
    """Return existing skill roots in precedence order (project overrides user)."""
    candidates = [
        cwd.resolve() / ".agents" / "skills",
        cwd.resolve() / ".freehand" / "skills",
        repo_root / ".agents" / "skills",
        repo_root / ".freehand" / "skills",
        FREEHAND_HOME / "skills",
    ]
    roots: list[Path] = []
    seen: set[Path] = set()
    for cand in candidates:
        resolved = cand.resolve()
        if resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            roots.append(resolved)
    return roots


def resolve_skill_dir(skill_name: str, roots: list[Path]) -> Path | None:
    for root in roots:
        cand = root / skill_name
        if (cand / "SKILL.md").is_file():
            return cand
    return None


def state_path(sid: str) -> Path:
    safe_sid = re.sub(r"[^A-Za-z0-9_.-]", "_", sid or "default")
    return STATE_DIR / f"{safe_sid}.json"


def load_read_files(sid: str) -> set[str]:
    path = state_path(sid)
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return set(data.get("read_files", []))
    except (OSError, json.JSONDecodeError):
        return set()


def save_read_files(sid: str, files: set[str]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    now = time.time()
    try:
        for old in STATE_DIR.glob("*.json"):
            if now - old.stat().st_mtime > STATE_TTL_SECS:
                old.unlink(missing_ok=True)
    except OSError:
        pass
    path = state_path(sid)
    tmp = path.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps({"read_files": sorted(files)}, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def extract_read_skill_files(command: str, cwd: Path, roots: list[Path]) -> set[str]:
    found: set[str] = set()
    segments = re.split(r"(?:&&|\|\||;|\n)", strip_heredoc_bodies(command))
    for seg in segments:
        seg_s = seg.strip()
        if not seg_s or LIST_ONLY_RE.match(seg_s) or not READER_CMD_RE.search(seg_s):
            continue
        if "skills/" not in seg_s:
            continue
        for raw_tok in re.findall(r"[^\s'\"`|&;()<>]*skills/[^\s'\"`|&;()<>]+", seg_s):
            expanded_tok = os.path.expanduser(raw_tok)
            for expanded in expand_braces(expanded_tok):
                cand_pat = expanded if os.path.isabs(expanded) else str(cwd / expanded)
                matches = glob.glob(cand_pat) if any(c in cand_pat for c in "*?[") else [cand_pat]
                for matched in matches:
                    try:
                        resolved = Path(matched).resolve()
                        if not resolved.is_file():
                            continue
                        for root in roots:
                            if resolved.is_relative_to(root):
                                found.add(resolved.relative_to(root).as_posix())
                                break
                    except OSError:
                        continue
    return found


def required_files_for_edit(
    exts: set[str], command: str, cwd: Path, repo_root: Path, roots: list[Path]
) -> list[tuple[str, Path]]:
    required: list[tuple[str, Path]] = []
    seen_keys: set[str] = set()

    def add_skill(skill: str, include_refs: bool = False, selected: set[str] | None = None) -> None:
        skill_dir = resolve_skill_dir(skill, roots)
        if skill_dir is None:
            return
        key = f"{skill}/SKILL.md"
        if key not in seen_keys:
            seen_keys.add(key)
            required.append((key, skill_dir / "SKILL.md"))
        if include_refs:
            refs_dir = skill_dir / "references"
            if refs_dir.is_dir():
                for ref in sorted(refs_dir.glob("*.md")):
                    if skill == "rust-coder" and ref.stem not in CODER_TOPICS and ref.stem not in EXAMPLES:
                        continue
                    if selected is not None and ref.stem not in selected:
                        continue
                    ref_key = f"{skill}/references/{ref.name}"
                    if ref_key not in seen_keys:
                        seen_keys.add(ref_key)
                        required.append((ref_key, ref))

    if "rs" in exts:
        selected = selected_references()
        add_skill("rust-coder", include_refs=True, selected=selected)
        if selected is None or selected:
            add_skill("engineering-craft")

        uses_tokio = "tokio" in command or bool(selected and selected & TOKIO_REFS)
        if selected is None and not uses_tokio:
            for base in (cwd, repo_root):
                cargo = base / "Cargo.toml"
                if cargo.is_file():
                    try:
                        if "tokio" in cargo.read_text(encoding="utf-8", errors="replace"):
                            uses_tokio = True
                            break
                    except OSError:
                        pass
        if uses_tokio:
            tokio_scope = selected if selected and selected & TOKIO_REFS else None
            add_skill("rust-tokio", include_refs=True, selected=tokio_scope)

        if re.search(r"(?:tests/|tests\.rs|_test\.rs|#\[(?:tokio::)?test)", command):
            add_skill("rust-testing")

    if "sql" in exts:
        add_skill("rust-postgres", include_refs=True)

    return required


def format_display_path(path: Path, cwd: Path) -> str:
    try:
        return path.relative_to(cwd.resolve()).as_posix()
    except ValueError:
        return str(path)


def main() -> int:
    if os.environ.get("PRODUCTION_RUST_SKIP_PREFLIGHT") == "1":
        return 0
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return 0

    event = payload.get("event", "")
    sid = str(payload.get("session", ""))
    cwd = Path(payload.get("cwd") or os.getcwd())
    command = str(payload.get("command", ""))
    if not command:
        return 0

    repo_root = find_repo_root(cwd)
    roots = discover_skill_roots(cwd, repo_root)
    if not roots:
        return 0

    if event == "post_bash":
        if payload.get("exit_code", 1) == 0:
            newly_read = extract_read_skill_files(command, cwd, roots)
            if newly_read:
                existing = load_read_files(sid)
                if not newly_read.issubset(existing):
                    save_read_files(sid, existing | newly_read)
        return 0

    if event == "pre_bash":
        shell_only = strip_heredoc_bodies(command)
        exts = {
            group
            for match in WRITE_EXT_RE.finditer(shell_only)
            for group in match.groups()
            if group is not None
        }
        if not exts:
            return 0
        required = required_files_for_edit(exts, command, cwd, repo_root, roots)
        if not required:
            return 0
        already_read = load_read_files(sid)
        missing = [(key, path) for key, path in required if key not in already_read]
        if missing:
            args = " ".join(shlex.quote(format_display_path(path, cwd)) for _, path in missing)
            sys.stderr.write(
                "Pre-flight skill gate: before editing source files, read these missing "
                "production-rust skills/references in one batched command:\n"
                f"  cat {args}\n"
            )
            return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
