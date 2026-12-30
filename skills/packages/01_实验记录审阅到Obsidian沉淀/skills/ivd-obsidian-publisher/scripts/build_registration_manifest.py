#!/usr/bin/env python3
"""Build a deterministic current-batch registration manifest.

The manifest is the single input for the optimized RAW/HND/knowledge-card
registration flow. It records source hashes and the exact Vault destinations;
it never writes to the Vault.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from portable_attachments import attachments


CARD_DIRS = {
    "OBS": "04_知识资产/现象卡_OBS",
    "ISS": "04_知识资产/开放问题_ISS",
    "FND": "04_知识资产/证据结论_FND",
    "RULE": "04_知识资产/经验规则_RULE",
    "REF": "04_知识资产/外部知识_REF",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frontmatter(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8-sig")
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    value = yaml.safe_load(parts[1]) if len(parts) >= 3 else {}
    return value if isinstance(value, dict) else {}


def asset(path: Path, asset_type: str, target: str, expected_status: str | None) -> dict[str, Any]:
    data = frontmatter(path) if path.suffix.lower() == ".md" else {}
    stable_id = data.get("package_id") or data.get("card_id") or data.get("source_id")
    return {
        "asset_type": asset_type,
        "source_path": str(path.resolve()),
        "canonical_path": target.replace("\\", "/"),
        "sha256": sha256(path),
        "stable_id": stable_id,
        "expected_status": expected_status,
        "required_tags_keywords": asset_type not in {"RAW"},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault-path", required=True, type=Path)
    parser.add_argument("--project-directory", required=True, type=Path)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--write-scope", required=True)
    parser.add_argument("--approved-by", required=True)
    parser.add_argument("--approval-scope", required=True)
    parser.add_argument("--package-json", required=True, type=Path)
    parser.add_argument("--handoff-markdown", required=True, type=Path)
    parser.add_argument("--raw-source", action="append", required=True, type=Path)
    parser.add_argument("--card", action="append", required=True, type=Path)
    parser.add_argument("--attachment", nargs=2, action="append", default=[],
                        metavar=("FILE", "NOTE_NAME"), help="Original file and referring note filename; repeat for each link")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    vault = args.vault_path.resolve()
    pkg = args.package_json.resolve()
    hnd = args.handoff_markdown.resolve()
    raw = [p.resolve() for p in args.raw_source]
    cards = [p.resolve() for p in args.card]

    for path in [pkg, hnd, *raw, *cards]:
        if not path.is_file():
            raise SystemExit(f"source file missing: {path}")

    package_name = pkg.name
    handoff_name = hnd.name
    assets = [
        asset(pkg, "HND_JSON", f"03_交付包_handoff/已确认发布/{package_name}", "published"),
        asset(hnd, "HND", f"03_交付包_handoff/已确认发布/{handoff_name}", "published"),
    ]
    for path in raw:
        assets.append(asset(path, "RAW", f"02_原始资料_raw/实验记录/{path.name}", None))
    for path in cards:
        data = frontmatter(path)
        card_type = str(data.get("card_type") or path.name.split("_", 1)[0]).upper()
        if card_type not in CARD_DIRS:
            raise SystemExit(f"unsupported card type for {path}: {card_type}")
        assets.append(asset(path, card_type, f"{CARD_DIRS[card_type]}/{path.name}", "approved"))

    assets.extend(attachments(args.attachment, assets))
    manifest = {
        "schema": "ivd-current-batch-registration-v1",
        "batch_id": args.batch_id,
        "vault_path": str(vault),
        "project_relative": args.project_directory.resolve().relative_to(vault).as_posix(),
        "project_directory": str(args.project_directory.resolve()),
        "write_scope": args.write_scope,
        "approved_by": args.approved_by,
        "approval_scope": args.approval_scope,
        "assets": assets,
        "source_files": {
            "package_json": str(pkg),
            "handoff_markdown": str(hnd),
            "raw_source_files": [str(p) for p in raw],
            "card_files": [str(p) for p in cards],
        },
        "target_directories": {
            "handoff": "03_交付包_handoff/已确认发布",
            "raw": "02_原始资料_raw/实验记录",
            "knowledge": "04_知识资产/{OBS,ISS,FND,RULE,REF}",
        },
        "created_by": "build_registration_manifest.py",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(manifest, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(json.dumps({"manifest": str(args.output.resolve()), "asset_count": len(assets), "status": "created"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
