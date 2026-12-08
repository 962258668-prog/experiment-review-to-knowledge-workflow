#!/usr/bin/env python3
"""Build a versioned incremental revision from a structured source and a user patch.

The script performs deterministic JSON merging and change accounting. It does not
interpret scientific meaning, approve conclusions, or write to Obsidian.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def merge(base: Any, patch: Any) -> Any:
    if isinstance(base, dict) and isinstance(patch, dict):
        result = copy.deepcopy(base)
        for key, value in patch.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = merge(result[key], value)
            else:
                result[key] = copy.deepcopy(value)
        return result
    return copy.deepcopy(patch)


def diff_paths(before: Any, after: Any, prefix: str = "") -> list[str]:
    if isinstance(before, dict) and isinstance(after, dict):
        paths: list[str] = []
        for key in sorted(set(before) | set(after)):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in before or key not in after:
                paths.append(path)
            else:
                paths.extend(diff_paths(before[key], after[key], path))
        return paths
    if before != after:
        return [prefix or "$"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path, help="previous structured JSON source")
    parser.add_argument("--patch", required=True, type=Path, help="user-confirmed incremental patch JSON")
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--new-version", required=True, help="new review version, for example v0.2")
    args = parser.parse_args()

    base = load_json(args.base)
    patch = load_json(args.patch)
    if not isinstance(base, dict) or not isinstance(patch, dict):
        raise SystemExit("base and patch must both be JSON objects")

    merged = merge(base, patch.get("changes", patch))
    base_version = str(base.get("review_version") or base.get("version") or "")
    merged["review_version"] = args.new_version
    merged["supersedes"] = base_version or patch.get("supersedes")

    changed = diff_paths(base, merged)
    revision = {
        "schema_version": "1.0",
        "revision_type": "incremental_revision",
        "base_source": str(args.base),
        "base_sha256": sha256(args.base),
        "patch_source": str(args.patch),
        "new_version": args.new_version,
        "supersedes": base_version or patch.get("supersedes"),
        "changed_fields": changed,
        "closed_issues": patch.get("closed_issues", []),
        "deleted_assets": patch.get("deleted_assets", []),
        "user_fact_corrections": patch.get("user_fact_corrections", []),
        "notes": patch.get("notes", []),
        "merged_source": merged,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    dump_json(args.out_dir / "revision_source.json", merged)
    dump_json(args.out_dir / "revision_diff.json", revision)
    print(json.dumps({
        "passed": True,
        "new_version": args.new_version,
        "supersedes": revision["supersedes"],
        "changed_field_count": len(changed),
        "changed_fields": changed,
        "closed_issue_count": len(revision["closed_issues"]),
        "deleted_asset_count": len(revision["deleted_assets"]),
        "outputs": [str(args.out_dir / "revision_source.json"), str(args.out_dir / "revision_diff.json")],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
