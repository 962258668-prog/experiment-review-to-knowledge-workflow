#!/usr/bin/env python3
"""Create a deterministic file diff between two skill directories."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
from pathlib import Path


def files(root: Path) -> dict[str, Path]:
    return {
        str(p.relative_to(root)).replace("\\", "/"): p
        for p in root.rglob("*")
        if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(current: Path, staged: Path) -> dict:
    old, new = files(current), files(staged)
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    modified = sorted(key for key in set(old) & set(new) if digest(old[key]) != digest(new[key]))
    return {"added": added, "removed": removed, "modified": modified}


def markdown(current: Path, staged: Path, result: dict) -> str:
    old, new = files(current), files(staged)
    lines = ["# Skill Diff", "", f"- Current: `{current.resolve()}`", f"- Staged: `{staged.resolve()}`", ""]
    for label in ("added", "removed", "modified"):
        lines.append(f"## {label.title()}")
        values = result[label] or ["(none)"]
        lines.extend(f"- `{value}`" for value in values)
        lines.append("")
    for key in result["modified"]:
        try:
            before = old[key].read_text(encoding="utf-8").splitlines()
            after = new[key].read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        lines.append(f"## Content diff: `{key}`")
        lines.append("```diff")
        lines.extend(difflib.unified_diff(before, after, fromfile=f"current/{key}", tofile=f"staged/{key}"))
        lines.extend(["```", ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("current", type=Path)
    parser.add_argument("staged", type=Path)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    result = build(args.current, args.staged)
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(markdown(args.current, args.staged, result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
