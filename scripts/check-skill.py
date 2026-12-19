#!/usr/bin/env python3
"""Validate Agent Skills frontmatter, relative links, reference coverage, and plugin manifests.

Stdlib only, Python 3.9+. Exits 1 on any error.
"""
from __future__ import annotations

import json
import re
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ALLOWED_FRONTMATTER = {
    "name",
    "description",
    "disable-model-invocation",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
PORTABLE_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
PORTABLE_KEYS = {
    "$schema",
    "name",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}
OPENAI_TEXT_LIMITS = (
    ("displayName", 30),
    ("shortDescription", 30),
    ("longDescription", 4000),
    ("developerName", 80),
    ("category", 80),
)
OPENAI_URL_KEYS = ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL")
OPENAI_ICON_KEYS = ("composerIcon", "logo", "composerIconDark", "logoDark")
OPENAI_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

MAX_NAME = 64
MAX_DESC = 1024
MAX_BODY_LINES = 500


@dataclass(frozen=True)
class Problem:
    path: str
    line: int
    message: str


def rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def parse_frontmatter(text: str) -> tuple[dict[str, str] | None, str, int]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, 1
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, text, 1

    meta: dict[str, str] = {}
    current_key: str | None = None
    for line in lines[1:end_idx]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if (line.startswith("  ") or line.startswith("\t")) and current_key is not None:
            meta[current_key] = (meta[current_key] + " " + line.strip()).strip()
            continue
        key, sep, val = line.partition(":")
        if not sep:
            continue
        k = key.strip()
        v = val.strip()
        current_key = k
        if v in (">", ">-", "|", "|-"):
            meta[k] = ""
        else:
            meta[k] = v.strip("\"'")
    body = "\n".join(lines[end_idx + 1 :])
    return meta, body, end_idx + 2


def strip_fenced_code(lines: list[str]) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines, start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append((idx, line))
    return out


def check_markdown_links(
    root: Path, md_path: Path, problems: list[Problem], *, contain_in: Path | None = None
) -> set[Path]:
    linked_files: set[Path] = set()
    lines = md_path.read_text(encoding="utf-8").splitlines()
    boundary = contain_in.resolve() if contain_in is not None else None
    for line_no, line in strip_fenced_code(lines):
        for match in MD_LINK_RE.finditer(line):
            raw = match.group(1).strip().split()[0].strip("<>")
            if not raw or raw.startswith("#") or SCHEME_RE.match(raw):
                continue
            target_part = raw.split("#", 1)[0]
            if not target_part:
                continue
            resolved = (md_path.parent / target_part).resolve()
            if not resolved.exists():
                problems.append(
                    Problem(rel(root, md_path), line_no, f"broken relative link: {raw}")
                )
            elif boundary is not None and not resolved.is_relative_to(boundary):
                problems.append(
                    Problem(
                        rel(root, md_path),
                        line_no,
                        f"relative link escapes {rel(root, boundary)}/: {raw}",
                    )
                )
            else:
                linked_files.add(resolved)
    return linked_files


def parse_openai_yaml(path: Path) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    current: str | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw[0].isspace():
            key, sep, val = raw.partition(":")
            if sep and not val.strip():
                current = key.strip()
                sections.setdefault(current, {})
            else:
                current = None
        elif current is not None:
            key, sep, val = raw.strip().partition(":")
            if sep:
                sections[current][key.strip()] = val.strip().strip("\"'")
    return sections


def check_openai_yaml(root: Path, sdir: Path, is_user_invoked: bool, problems: list[Problem]) -> None:
    yaml_path = sdir / "agents" / "openai.yaml"
    if not yaml_path.is_file():
        problems.append(Problem(rel(root, yaml_path), 1, "missing agents/openai.yaml"))
        return

    sections = parse_openai_yaml(yaml_path)
    iface = sections.get("interface", {})
    if not iface.get("display_name"):
        problems.append(Problem(rel(root, yaml_path), 1, "missing interface.display_name"))
    if not iface.get("short_description"):
        problems.append(Problem(rel(root, yaml_path), 1, "missing interface.short_description"))

    policy = sections.get("policy", {})
    allow_implicit = policy.get("allow_implicit_invocation")
    if is_user_invoked and allow_implicit != "false":
        problems.append(
            Problem(
                rel(root, yaml_path),
                1,
                "user-invoked skill (disable-model-invocation: true) must set policy.allow_implicit_invocation: false",
            )
        )
    elif not is_user_invoked and allow_implicit == "false":
        problems.append(
            Problem(
                rel(root, yaml_path),
                1,
                "policy.allow_implicit_invocation: false requires disable-model-invocation: true in SKILL.md",
            )
        )


def check_skills(root: Path, problems: list[Problem]) -> None:
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        problems.append(Problem("skills", 1, "missing skills/ directory"))
        return

    skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
    if not skill_dirs:
        problems.append(Problem("skills", 1, "no skill directories found"))
        return

    for sdir in skill_dirs:
        skill_md = sdir / "SKILL.md"
        if not skill_md.is_file():
            problems.append(Problem(rel(root, sdir), 1, "missing SKILL.md"))
            continue

        text = skill_md.read_text(encoding="utf-8")
        meta, body, _ = parse_frontmatter(text)
        if meta is None:
            problems.append(Problem(rel(root, skill_md), 1, "missing or unterminated YAML frontmatter"))
            continue

        unknown = set(meta) - ALLOWED_FRONTMATTER
        for k in sorted(unknown):
            problems.append(Problem(rel(root, skill_md), 1, f"disallowed frontmatter key: {k}"))

        name = meta.get("name", "")
        if not name:
            problems.append(Problem(rel(root, skill_md), 1, "missing frontmatter 'name'"))
        elif not NAME_RE.match(name) or len(name) > MAX_NAME:
            problems.append(Problem(rel(root, skill_md), 1, f"invalid skill name: {name!r}"))
        elif name != sdir.name:
            problems.append(
                Problem(rel(root, skill_md), 1, f"frontmatter name {name!r} != directory {sdir.name!r}")
            )

        desc = meta.get("description", "")
        if not desc:
            problems.append(Problem(rel(root, skill_md), 1, "missing frontmatter 'description'"))
        elif len(desc) > MAX_DESC:
            problems.append(Problem(rel(root, skill_md), 1, f"description exceeds {MAX_DESC} chars"))

        if not meta.get("license"):
            problems.append(Problem(rel(root, skill_md), 1, "missing frontmatter 'license'"))

        raw_disable = meta.get("disable-model-invocation")
        is_user_invoked = False
        if raw_disable is not None:
            if raw_disable not in ("true", "false"):
                problems.append(
                    Problem(
                        rel(root, skill_md),
                        1,
                        f"disable-model-invocation must be 'true' or 'false', got {raw_disable!r}",
                    )
                )
            else:
                is_user_invoked = raw_disable == "true"

        check_openai_yaml(root, sdir, is_user_invoked, problems)

        body_lines = body.splitlines()
        if len(body_lines) > MAX_BODY_LINES:
            problems.append(
                Problem(rel(root, skill_md), 1, f"SKILL.md body has {len(body_lines)} lines (> {MAX_BODY_LINES})")
            )

        linked = check_markdown_links(root, skill_md, problems, contain_in=sdir)

        refs_dir = sdir / "references"
        if refs_dir.is_dir():
            refs_root = refs_dir.resolve()
            reachable: set[Path] = set()
            queue: deque[Path] = deque(p for p in linked if p.is_relative_to(refs_root))
            visited_refs: set[Path] = set()
            while queue:
                cur = queue.popleft()
                if cur in reachable:
                    continue
                reachable.add(cur)
                if cur.is_file() and cur.suffix == ".md":
                    visited_refs.add(cur)
                    for target in check_markdown_links(root, cur, problems, contain_in=sdir):
                        if target.is_relative_to(refs_root) and target not in reachable:
                            queue.append(target)

            for ref in sorted(refs_dir.glob("*.md")):
                resolved_ref = ref.resolve()
                if resolved_ref not in visited_refs:
                    check_markdown_links(root, ref, problems, contain_in=sdir)
                if resolved_ref not in reachable:
                    problems.append(
                        Problem(
                            rel(root, skill_md),
                            1,
                            f"unreferenced file in references/: {ref.name} (unreachable from SKILL.md)",
                        )
                    )


def load_json(root: Path, path: Path, problems: list[Problem]) -> dict[str, Any] | None:
    if not path.is_file():
        problems.append(Problem(rel(root, path), 1, "missing manifest file"))
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        problems.append(Problem(rel(root, path), exc.lineno, f"invalid JSON: {exc.msg}"))
        return None
    if not isinstance(data, dict):
        problems.append(Problem(rel(root, path), 1, "manifest root must be a JSON object"))
        return None
    return data


def check_manifests(root: Path, problems: list[Problem]) -> None:
    claude_plugin = load_json(root, root / ".claude-plugin" / "plugin.json", problems)
    claude_market = load_json(root, root / ".claude-plugin" / "marketplace.json", problems)
    agents_market = load_json(root, root / ".agents" / "plugins" / "marketplace.json", problems)
    portable = load_json(root, root / "plugin.json", problems)

    name = ""
    version = ""
    license_id = ""
    if claude_plugin:
        p = ".claude-plugin/plugin.json"
        name = str(claude_plugin.get("name", ""))
        version = str(claude_plugin.get("version", ""))
        license_id = str(claude_plugin.get("license", ""))
        if not NAME_RE.match(name):
            problems.append(Problem(p, 1, f"invalid plugin name: {name!r}"))
        if not SEMVER_RE.match(version):
            problems.append(Problem(p, 1, f"invalid semver version: {version!r}"))
        if not claude_plugin.get("description"):
            problems.append(Problem(p, 1, "missing description"))
        if not license_id:
            problems.append(Problem(p, 1, "missing license"))

    if claude_market:
        p = ".claude-plugin/marketplace.json"
        plugins = claude_market.get("plugins")
        if not isinstance(plugins, list) or not plugins:
            problems.append(Problem(p, 1, "marketplace must declare at least one plugin"))
        else:
            first = plugins[0]
            if name and first.get("name") != name:
                problems.append(Problem(p, 1, f"plugin name {first.get('name')!r} != {name!r}"))
            if first.get("source") != "./":
                problems.append(Problem(p, 1, f"expected plugin source './', found {first.get('source')!r}"))

    if agents_market:
        p = ".agents/plugins/marketplace.json"
        plugins = agents_market.get("plugins")
        if not isinstance(plugins, list) or not plugins:
            problems.append(Problem(p, 1, "marketplace must declare at least one plugin"))
        else:
            first = plugins[0]
            if name and first.get("name") != name:
                problems.append(Problem(p, 1, f"plugin name {first.get('name')!r} != {name!r}"))
            src = first.get("source")
            if not isinstance(src, dict) or src.get("source") != "local" or src.get("path") != "./":
                problems.append(Problem(p, 1, "source must be {\"source\": \"local\", \"path\": \"./\"}"))

    if portable:
        p = "plugin.json"
        extra = set(portable) - PORTABLE_KEYS
        for k in sorted(extra):
            problems.append(Problem(p, 1, f"unknown top-level key in portable plugin.json: {k}"))
        if portable.get("$schema") != PORTABLE_SCHEMA:
            problems.append(Problem(p, 1, f"$schema must be {PORTABLE_SCHEMA}"))
        if name and portable.get("name") != name:
            problems.append(Problem(p, 1, f"name {portable.get('name')!r} != {name!r}"))
        if version and portable.get("version") != version:
            problems.append(Problem(p, 1, f"version {portable.get('version')!r} != {version!r}"))
        if license_id and portable.get("license") != license_id:
            problems.append(Problem(p, 1, f"license {portable.get('license')!r} != {license_id!r}"))

        ext = portable.get("extensions")
        openai = ext.get("com.openai") if isinstance(ext, dict) else None
        interface = openai.get("interface") if isinstance(openai, dict) else None
        if not isinstance(interface, dict):
            problems.append(Problem(p, 1, "missing extensions.com.openai.interface"))
        else:
            for key, limit in OPENAI_TEXT_LIMITS:
                val = interface.get(key)
                if not isinstance(val, str) or not val.strip():
                    problems.append(Problem(p, 1, f"missing interface.{key}"))
                elif len(val) > limit:
                    problems.append(Problem(p, 1, f"interface.{key} length {len(val)} exceeds {limit}"))
            for key in OPENAI_URL_KEYS:
                val = interface.get(key)
                if not isinstance(val, str) or not val.startswith("https://"):
                    problems.append(Problem(p, 1, f"interface.{key} must be an https:// URL"))
            color = interface.get("brandColor")
            if color is not None and (not isinstance(color, str) or not HEX_COLOR_RE.match(color)):
                problems.append(Problem(p, 1, f"invalid brandColor: {color!r}"))
            prompts = interface.get("defaultPrompt")
            if isinstance(prompts, list):
                if len(prompts) > 3:
                    problems.append(Problem(p, 1, "interface.defaultPrompt may have at most 3 items"))
                for item in prompts:
                    if not isinstance(item, str) or len(item) > 128:
                        problems.append(Problem(p, 1, "each defaultPrompt item must be a string <= 128 chars"))
            for key in OPENAI_ICON_KEYS:
                val = interface.get(key)
                if val is None:
                    continue
                icon_path = (root / str(val)).resolve()
                if not icon_path.is_file():
                    problems.append(Problem(p, 1, f"interface.{key} file not found: {val}"))
                elif icon_path.suffix.lower() not in OPENAI_IMAGE_SUFFIXES:
                    problems.append(Problem(p, 1, f"interface.{key} unsupported suffix: {icon_path.suffix}"))


def check_docs(root: Path, problems: list[Problem]) -> None:
    patterns = (
        "README.md",
        "CONTRIBUTING.md",
        "PRIVACY.md",
        "recipes/**/*.md",
    )
    for pat in patterns:
        for path in sorted(root.glob(pat)):
            if path.is_file():
                check_markdown_links(root, path, problems)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    problems: list[Problem] = []
    check_skills(root, problems)
    check_manifests(root, problems)
    check_docs(root, problems)

    for prob in problems:
        print(f"{prob.path}:{prob.line}: {prob.message}")

    skill_count = sum(1 for p in (root / "skills").iterdir() if p.is_dir()) if (root / "skills").is_dir() else 0
    if problems:
        print(f"\nFAILED: {len(problems)} error(s) across {skill_count} skills and manifests.")
        return 1
    print(f"OK: {skill_count} skills, all references, relative links, and 4 plugin manifests validated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
