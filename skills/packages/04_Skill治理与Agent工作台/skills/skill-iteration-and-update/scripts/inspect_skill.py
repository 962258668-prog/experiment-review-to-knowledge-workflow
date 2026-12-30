#!/usr/bin/env python3
"""Read-only inventory and lightweight inspection for a target skill."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    result: dict[str, str] = {}
    for line in text[3:end].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            result[key.strip()] = value.strip().strip('"')
    return result


def inspect(path: Path) -> dict:
    skill_file = path / "SKILL.md"
    text = skill_file.read_text(encoding="utf-8") if skill_file.exists() else ""
    files = []
    for item in sorted(path.rglob("*")):
        if item.is_file() and ".git" not in item.parts and "__pycache__" not in item.parts and item.suffix != ".pyc":
            files.append(str(item.relative_to(path)).replace("\\", "/"))
    references = [p for p in files if p.startswith("references/")]
    scripts = [p for p in files if p.startswith("scripts/")]
    assets = [p for p in files if p.startswith("assets/")]
    return {
        "path": str(path.resolve()),
        "exists": path.is_dir(),
        "frontmatter": frontmatter(text),
        "skill_lines": len(text.splitlines()),
        "skill_characters": len(text),
        "has_todo": bool(re.search(r"TODO|\[TODO", text, re.I)),
        "files": files,
        "references": references,
        "scripts": scripts,
        "assets": assets,
        "has_agents_metadata": (path / "agents" / "openai.yaml").exists(),
        "has_tests": (path / "tests").exists(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("skill", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    result = inspect(args.skill)
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Skill: {result['path']}")
        print(f"Name: {result['frontmatter'].get('name', '')}")
        print(f"Files: {len(result['files'])}; lines: {result['skill_lines']}")
        print(f"TODO: {result['has_todo']}; tests: {result['has_tests']}")
    return 0 if result["exists"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
