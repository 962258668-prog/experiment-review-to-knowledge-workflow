#!/usr/bin/env python3
"""Preflight and preview a metadata-only revision batch.

The manifest is the scope contract. This entry point reads only the explicitly
listed latest revision and asset sources; it never searches for older versions
and never writes source assets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


MANIFEST_SCHEMA = "ivd-metadata-revision-manifest-v1"
ALLOWED_TERM_STATUSES = {"approved", "deprecated", "merged", "rejected", "candidate"}
ALLOWED_REVISION_TYPES = {"metadata_only"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"无法读取 JSON: {path}: {exc}") from exc


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def checked_file(spec: dict[str, Any], label: str) -> dict[str, Any]:
    path = Path(str(spec.get("path", ""))).expanduser()
    require(path.is_file(), f"{label} 路径不存在或不是文件: {path}")
    actual = sha256(path)
    expected = str(spec.get("sha256", "")).upper()
    require(expected and actual == expected,
            f"{label} SHA-256 不一致: expected={expected}, actual={actual}, path={path}")
    return {"path": str(path), "sha256": actual, "version": spec.get("version")}


def validate_maintenance_log(path: Path) -> dict[str, Any]:
    data = read_json(path)
    require(data.get("schema") == "ivd-terminology-maintenance-log-v1",
            f"维护日志 schema 不正确: {path}")
    records = data.get("records")
    require(isinstance(records, list), "维护日志 records 必须是数组")
    ids: set[str] = set()
    for record in records:
        require(isinstance(record, dict), "维护日志每条记录必须是对象")
        record_id = str(record.get("change_id", "")).strip()
        require(record_id and record_id not in ids, f"维护日志 change_id 缺失或重复: {record_id}")
        ids.add(record_id)
        require(record.get("change_type") in {"add", "approve", "deprecate", "merge", "reject"},
                f"维护日志 change_type 不受控: {record_id}")
        terms = record.get("terms")
        require(isinstance(terms, list) and terms, f"维护日志 terms 必须为非空数组: {record_id}")
        for term in terms:
            require(isinstance(term, dict), f"维护日志 term 必须为对象: {record_id}")
            require(str(term.get("canonical", "")).strip(), f"维护日志缺少 canonical: {record_id}")
            require(term.get("status") in ALLOWED_TERM_STATUSES,
                    f"维护日志词条状态不受控: {record_id}")
        approval = record.get("approval")
        require(isinstance(approval, dict) and approval.get("approved") is True,
                f"维护日志缺少 approved=true: {record_id}")
    return {"path": str(path), "sha256": sha256(path), "record_count": len(records)}


def main() -> int:
    parser = argparse.ArgumentParser(description="元数据修订批次只读预检与差异预览")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    manifest = read_json(args.manifest)
    require(manifest.get("schema") == MANIFEST_SCHEMA,
            f"不支持的批次清单 schema: {manifest.get('schema')}")
    require(manifest.get("revision_type") in ALLOWED_REVISION_TYPES,
            "当前入口只接受 revision_type=metadata_only")
    require(str(manifest.get("batch_id", "")).strip(), "批次清单缺少 batch_id")
    require(str(manifest.get("project_id", "")).strip(), "批次清单缺少 project_id")

    latest = manifest.get("latest_revision")
    require(isinstance(latest, dict), "必须显式提供 latest_revision；不会自动搜索旧版本")
    latest_report = checked_file(latest, "latest_revision")
    require(str(latest.get("version", "")).strip(), "latest_revision 缺少 version")

    assets = manifest.get("assets")
    require(isinstance(assets, list) and assets, "assets 必须是非空数组")
    asset_reports: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, asset in enumerate(assets, 1):
        require(isinstance(asset, dict), f"assets[{index}] 必须是对象")
        asset_id = str(asset.get("asset_id", "")).strip()
        require(asset_id and asset_id not in seen, f"asset_id 缺失或重复: {asset_id}")
        seen.add(asset_id)
        require(str(asset.get("source_version", "")).strip(),
                f"{asset_id} 必须显式提供 source_version；不会按文件名推断")
        allowed = asset.get("allowed_fields")
        require(isinstance(allowed, list) and allowed,
                f"{asset_id} 必须显式列出 allowed_fields")
        require(set(allowed).issubset({"tags", "keywords", "business", "aliases"}),
                f"{asset_id} 含有元数据修订范围外字段: {allowed}")
        report = checked_file(asset, f"asset[{asset_id}]")
        report.update({"asset_id": asset_id, "asset_type": asset.get("asset_type"),
                       "source_version": asset.get("source_version"),
                       "allowed_fields": allowed,
                       "expected_status": asset.get("expected_status")})
        asset_reports.append(report)

    terminology = manifest.get("terminology")
    require(isinstance(terminology, dict), "必须提供 terminology 同步信息")
    skill_library = checked_file(terminology.get("skill_library", {}), "Skill 词库")
    vault_library = checked_file(terminology.get("vault_library", {}), "Vault 词库")
    require(skill_library["sha256"] == vault_library["sha256"],
            "Skill JSON 与 Vault JSON SHA-256 不一致，阻断元数据修订")
    log_spec = terminology.get("maintenance_log")
    require(isinstance(log_spec, dict), "必须提供 maintenance_log")
    maintenance_log = checked_file(log_spec, "词条维护日志")
    maintenance_log.update(validate_maintenance_log(Path(maintenance_log["path"])))

    requested = manifest.get("requested_changes", {})
    require(isinstance(requested, dict), "requested_changes 必须是对象")
    preview = {
        "schema": "ivd-metadata-revision-preview-v1",
        "status": "preflight_passed",
        "batch_id": manifest["batch_id"],
        "project_id": manifest["project_id"],
        "revision_type": manifest["revision_type"],
        "selected_latest_revision": latest_report,
        "assets": asset_reports,
        "requested_changes": requested,
        "terminology": {
            "skill_library": skill_library,
            "vault_library": vault_library,
            "maintenance_log": maintenance_log,
        },
        "write_policy": "只生成预览；正式资产须由用户批准后按新版本写入，禁止静默覆盖",
    }
    require(not args.output.exists(), f"预览输出已存在，拒绝覆盖: {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(preview, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "asset_count": len(asset_reports),
                      "maintenance_record_count": maintenance_log["record_count"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
