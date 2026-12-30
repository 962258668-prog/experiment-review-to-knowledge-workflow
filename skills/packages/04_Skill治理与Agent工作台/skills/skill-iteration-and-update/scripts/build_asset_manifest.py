#!/usr/bin/env python3
"""Inventory companion assets and require explicit disposition of changed assets."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inventory(skill: Path, external_config: Path | None = None) -> dict:
    skill = skill.resolve(strict=True)
    assets: dict[str, dict] = {}
    for path in skill.rglob("*"):
        if not path.is_file() or any(x in {".git", "__pycache__"} for x in path.parts):
            continue
        rel = path.relative_to(skill).as_posix()
        low = rel.lower()
        if not ("/templates/" in f"/{low}" or any(x in Path(low).name for x in ("schema", "standard", "golden", "lexicon", "vocab"))):
            continue
        assets[rel] = {"id": rel, "kind": "skill-file", "location": rel, "version": "content-addressed", "sha256": sha(path)}
    if external_config:
        config = json.loads(external_config.read_text(encoding="utf-8-sig"))
        for row in config.get("assets", []):
            key = row["id"]
            if key in assets:
                raise ValueError(f"duplicate asset id: {key}")
            path = Path(row["path"]).expanduser().resolve(strict=True)
            assets[key] = {"id": key, "kind": row["kind"], "location": str(path), "version": str(row["version"]), "sha256": sha(path)}
    return {"schema": "skill-companion-assets-v1", "skill": skill.name, "assets": assets}


def compare(before: dict, after: dict, decisions: dict) -> dict:
    changes = []
    errors = []
    left, right = before.get("assets", {}), after.get("assets", {})
    rows = decisions.get("assets", {})
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key), right.get(key)
        if a == b:
            continue
        row = rows.get(key)
        item = {"id": key, "baseline": a, "candidate": b, "disposition": row}
        changes.append(item)
        if not row or row.get("decision") not in {"synchronized", "compatible", "unchanged", "retired"}:
            errors.append(f"missing_or_invalid_decision:{key}")
            continue
        if not row.get("rationale", "").strip():
            errors.append(f"missing_rationale:{key}")
        if not (row.get("reviewed") and row.get("validated") and row.get("approved")):
            errors.append(f"asset_gate_incomplete:{key}")
        if row["decision"] == "unchanged" and a != b:
            errors.append(f"unchanged_asset_hash_differs:{key}")
    return {"passed": not errors, "errors": errors, "changes": changes}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skill", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--external", type=Path)
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("BASELINE", "CANDIDATE"))
    parser.add_argument("--decisions", type=Path)
    args = parser.parse_args()
    try:
        if args.compare:
            if not args.decisions:
                raise ValueError("--decisions is required with --compare")
            result = compare(*(json.loads(p.read_text(encoding="utf-8-sig")) for p in args.compare),
                             json.loads(args.decisions.read_text(encoding="utf-8-sig")))
        else:
            if not args.skill or not args.output:
                raise ValueError("--skill and --output are required")
            result = inventory(args.skill, args.external)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("passed", True) else 1
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"passed": False, "errors": [str(exc)]}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
