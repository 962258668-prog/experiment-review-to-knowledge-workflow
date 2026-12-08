#!/usr/bin/env python3
"""Create a review manifest for files that must be shown to the user in Codex."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--review-version", required=True)
    parser.add_argument("--vault-path", required=True, type=Path)
    parser.add_argument("--project-directory", required=True)
    parser.add_argument("--write-scope", required=True)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--confirm-historical-vault", action="store_true")
    parser.add_argument("--mark-opened", action="append", default=[], help="path already opened in Codex; repeatable")
    parser.add_argument("files", nargs="+", help="entries formatted TYPE=PATH")
    args = parser.parse_args()
    vault = args.vault_path.resolve()
    lowered_vault = str(vault).replace("\\", "/").casefold()
    historical_markers = ("vault_final", "archive", "readability_migration", "snapshot", "迁移", "快照")
    if any(marker in lowered_vault for marker in historical_markers) and not args.confirm_historical_vault:
        raise SystemExit("vault_path 包含历史/迁移特征；如确需使用，请显式传入 --confirm-historical-vault")
    if not vault.is_dir():
        raise SystemExit(f"正式 Vault 不存在或不是目录: {vault}")
    project_path = Path(args.project_directory)
    if not project_path.is_absolute():
        project_path = (vault / project_path).resolve()
    else:
        project_path = project_path.resolve()
    try:
        project_directory = project_path.relative_to(vault).as_posix()
    except ValueError as exc:
        raise SystemExit("project_directory 必须位于 vault_path 内") from exc
    if not project_path.is_dir():
        raise SystemExit(f"project_directory 不存在: {project_path}")
    opened = {str(Path(p).resolve()).casefold() for p in args.mark_opened}
    records: list[dict[str, Any]] = []
    for entry in args.files:
        if "=" not in entry:
            raise SystemExit(f"invalid file entry: {entry}; expected TYPE=PATH")
        file_type, raw_path = entry.split("=", 1)
        path = Path(raw_path).resolve()
        exists = path.is_file()
        records.append({
            "type": file_type,
            "path": str(path),
            "exists": exists,
            "sha256": sha256(path) if exists else None,
            "opened_in_codex": str(path).casefold() in opened,
            "codex_open_required": True,
        })
    manifest = {
        "schema_version": "1.0",
        "scope": "current-batch",
        "batch_id": args.batch_id,
        "vault_path": str(vault),
        "historical_vault_confirmed": bool(args.confirm_historical_vault),
        "project_directory": project_directory,
        "write_scope": args.write_scope,
        "formal_write_allowed": False,
        "review_version": args.review_version,
        "files": records,
        "all_files_exist": all(item["exists"] for item in records),
        "all_files_opened": all(item["opened_in_codex"] for item in records),
        "instruction": "Call mcp__codex_app__open_in_codex for each file before reporting the batch as opened for review.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
