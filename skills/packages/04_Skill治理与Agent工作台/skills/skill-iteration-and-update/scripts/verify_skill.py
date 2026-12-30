#!/usr/bin/env python3
"""Perform lightweight release checks on a target skill."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def parse_frontmatter(text: str) -> tuple[dict[str, str], list[str]]:
    errors: list[str] = []
    if not text.startswith("---"):
        return {}, ["SKILL.md must start with YAML frontmatter"]
    marker = text.find("\n---", 3)
    if marker < 0:
        return {}, ["YAML frontmatter is not closed"]
    data: dict[str, str] = {}
    for line in text[3:marker].splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            errors.append(f"invalid frontmatter line: {line}")
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip('"')
    return data, errors


def verify(path: Path) -> dict:
    errors: list[str] = []
    skill_file = path / "SKILL.md"
    if not skill_file.exists():
        errors.append("missing SKILL.md")
        return {"ok": False, "errors": errors}
    text = skill_file.read_text(encoding="utf-8")
    frontmatter, fm_errors = parse_frontmatter(text)
    errors.extend(fm_errors)
    if set(frontmatter) != {"name", "description"}:
        errors.append("frontmatter must contain only name and description")
    name = frontmatter.get("name", "")
    if not re.fullmatch(r"[a-z0-9-]{1,64}", name):
        errors.append("name must use lowercase letters, digits, and hyphens")
    if not frontmatter.get("description") or len(frontmatter["description"]) < 20:
        errors.append("description is missing or too short")
    if re.search(r"TODO|\[TODO", text, re.I):
        errors.append("SKILL.md contains TODO placeholders")
    for ref in re.findall(r"`(references/[^`]+)`", text):
        if not (path / ref).exists():
            errors.append(f"referenced file does not exist: {ref}")
    metadata = path / "agents" / "openai.yaml"
    if not metadata.exists():
        errors.append("missing agents/openai.yaml")
    return {
        "ok": not errors,
        "errors": errors,
        "skill_name": name,
        "skill_lines": len(text.splitlines()),
        "file_count": sum(1 for p in path.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts and p.suffix != ".pyc"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("skill", type=Path)
    args = parser.parse_args()
    result = verify(args.skill)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
