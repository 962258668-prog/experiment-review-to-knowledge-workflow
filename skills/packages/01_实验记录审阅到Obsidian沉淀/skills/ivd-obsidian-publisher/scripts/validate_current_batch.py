#!/usr/bin/env python3
"""Validate only the files explicitly listed in a current-batch manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml


ASSET_TYPES = {"RAW", "HND", "OBS", "ISS", "FND", "RULE", "REF", "DEC", "ACT", "RM", "STG", "CHG", "JR", "DIR"}
FORMAL_STATUSES = {"published", "approved", "effective"}
RELATION_INVERSES = {
    "derived_from": "source_of", "source_of": "derived_from",
    "supports": "supported_by", "supported_by": "supports",
    "limits": "limited_by", "limited_by": "limits",
    "contradicts": "contradicted_by", "contradicted_by": "contradicts",
    "motivates": "motivated_by", "motivated_by": "motivates",
    "tests": "tested_by", "tested_by": "tests",
    "implements": "implemented_by", "implemented_by": "implements",
    "produces": "produced_by", "produced_by": "produces",
    "resolves": "resolved_by", "resolved_by": "resolves",
    "reopens": "reopened_by", "reopened_by": "reopens",
    "supersedes": "superseded_by", "superseded_by": "supersedes",
    "affected_by": "affects", "affects": "affected_by",
    "provides_background_for": "has_background_source",
    "has_background_source": "provides_background_for",
    "related_to": "related_to",
}
EVIDENCE_ROLES = {
    "direct_internal_evidence", "indirect_internal_evidence", "external_background",
    "management_basis", "source_traceability", "version_relationship", "keyword_only_candidate",
}
HISTORICAL_MARKERS = ("vault_final", "archive", "readability_migration", "snapshot", "迁移", "快照")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frontmatter(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8-sig")
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    value = yaml.safe_load(parts[1]) or {}
    return value if isinstance(value, dict) else {}


def validate_batch_manifest(manifest: dict[str, Any], manifest_path: Path, relation_path: Path | None) -> dict[str, Any]:
    """Validate the Codex -> Claudian v1 manifest without scanning the Vault."""
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    vault_raw = str(manifest.get("vault_path") or "").strip()
    vault = Path(vault_raw).resolve() if vault_raw else None
    if not vault_raw:
        issues.append({"code": "vault_path_required"})
    elif any(marker in vault_raw.replace("\\", "/").casefold() for marker in HISTORICAL_MARKERS) and not manifest.get("historical_vault_confirmed", False):
        issues.append({"code": "historical_vault_path_requires_confirmation", "path": vault_raw})
    elif not vault.is_dir():
        issues.append({"code": "vault_missing", "path": vault_raw})
    if not manifest.get("batch_id"):
        issues.append({"code": "batch_id_required"})
    if not manifest.get("project_directory"):
        issues.append({"code": "project_directory_required"})
    if not manifest.get("write_scope"):
        issues.append({"code": "write_scope_required"})
    if manifest.get("relation_discovery_scope", "current_batch") not in {"current_batch", "project", "vault"}:
        issues.append({"code": "invalid_relation_discovery_scope", "scope": manifest.get("relation_discovery_scope")})
    assets = manifest.get("assets")
    if not isinstance(assets, list) or not assets:
        issues.append({"code": "assets_required"})
        assets = []
    asset_ids: set[str] = set()
    for asset in assets:
        if not isinstance(asset, dict):
            issues.append({"code": "invalid_asset_entry", "entry": asset})
            continue
        asset_id = str(asset.get("asset_id") or "")
        if not asset_id:
            issues.append({"code": "asset_id_required", "entry": asset})
        elif asset_id in asset_ids:
            issues.append({"code": "duplicate_asset_id", "asset_id": asset_id})
        asset_ids.add(asset_id)
        if asset.get("asset_type") not in ASSET_TYPES:
            issues.append({"code": "invalid_asset_type", "asset_id": asset_id, "asset_type": asset.get("asset_type")})
        canonical = str(asset.get("canonical_path") or "")
        if not canonical:
            issues.append({"code": "canonical_path_required", "asset_id": asset_id})
        elif Path(canonical).is_absolute():
            issues.append({"code": "canonical_path_must_be_relative", "asset_id": asset_id, "path": canonical})
        elif vault:
            candidate = (vault / canonical).resolve()
            try:
                candidate.relative_to(vault)
            except ValueError:
                issues.append({"code": "canonical_path_outside_vault", "asset_id": asset_id, "path": canonical})
            if asset.get("path_status") == "resolved" and not candidate.is_file():
                issues.append({"code": "canonical_path_missing", "asset_id": asset_id, "path": canonical})
        for field in ("source_refs", "related_assets", "supersedes", "superseded_by"):
            if not isinstance(asset.get(field), list):
                issues.append({"code": "field_must_be_array", "asset_id": asset_id, "field": field})
        if asset.get("status") in FORMAL_STATUSES:
            for field in ("approved_by", "approved_at", "approval_scope"):
                if not str(asset.get(field) or "").strip():
                    issues.append({"code": "formal_asset_missing_approval", "asset_id": asset_id, "field": field})
    if relation_path:
        if not relation_path.is_file():
            issues.append({"code": "relation_file_missing", "path": str(relation_path)})
        else:
            relation_doc = json.loads(relation_path.read_text(encoding="utf-8-sig"))
            relations = relation_doc.get("relations", []) if isinstance(relation_doc, dict) else []
            if not isinstance(relations, list):
                issues.append({"code": "relations_must_be_array"})
                relations = []
            relation_keys: set[tuple[str, str, str]] = set()
            for relation in relations:
                if not isinstance(relation, dict):
                    issues.append({"code": "invalid_relation_entry", "entry": relation})
                    continue
                source_id = str(relation.get("source_id") or "")
                target_id = str(relation.get("target_id") or "")
                relation_type = str(relation.get("relation") or "")
                key = (source_id, relation_type, target_id)
                if key in relation_keys:
                    issues.append({"code": "duplicate_relation_candidate", "candidate_id": relation.get("candidate_id")})
                relation_keys.add(key)
                if not source_id:
                    issues.append({"code": "source_id_required", "candidate_id": relation.get("candidate_id")})
                elif source_id not in asset_ids:
                    if not relation.get("source_path") and not relation.get("unresolved_reason"):
                        issues.append({"code": "source_not_in_batch_manifest", "candidate_id": relation.get("candidate_id"), "source_id": source_id})
                    else:
                        warnings.append({"code": "source_outside_batch_manifest", "candidate_id": relation.get("candidate_id"), "source_id": source_id})
                if not target_id and not relation.get("unresolved_reason"):
                    issues.append({"code": "target_required_or_unresolved_reason", "candidate_id": relation.get("candidate_id")})
                if target_id and target_id not in asset_ids:
                    if not relation.get("target_path") and not relation.get("unresolved_reason"):
                        issues.append({"code": "target_not_in_batch_manifest", "candidate_id": relation.get("candidate_id"), "target_id": target_id})
                    else:
                        warnings.append({"code": "target_outside_batch_manifest", "candidate_id": relation.get("candidate_id"), "target_id": target_id})
                if relation_type not in RELATION_INVERSES:
                    issues.append({"code": "relation_not_controlled", "candidate_id": relation.get("candidate_id"), "relation": relation_type})
                elif relation.get("inverse_relation") != RELATION_INVERSES[relation_type]:
                    issues.append({"code": "inverse_relation_mismatch", "candidate_id": relation.get("candidate_id")})
                if not str(relation.get("basis") or "").strip():
                    issues.append({"code": "basis_required", "candidate_id": relation.get("candidate_id")})
                if relation.get("evidence_role") not in EVIDENCE_ROLES:
                    issues.append({"code": "invalid_evidence_role", "candidate_id": relation.get("candidate_id")})
                if relation.get("status") != "proposed":
                    issues.append({"code": "candidate_status_must_be_proposed", "candidate_id": relation.get("candidate_id")})
                if relation_type in {"supports", "resolves", "contradicts"} and relation.get("evidence_role") == "keyword_only_candidate":
                    issues.append({"code": "strong_relation_from_keyword_only", "candidate_id": relation.get("candidate_id")})
                if source_id and source_id == target_id:
                    issues.append({"code": "self_relation", "candidate_id": relation.get("candidate_id"), "asset_id": source_id})
    relation_count = 0
    if relation_path and relation_path.is_file():
        relation_doc = json.loads(relation_path.read_text(encoding="utf-8-sig"))
        relation_count = len(relation_doc.get("relations", [])) if isinstance(relation_doc, dict) and isinstance(relation_doc.get("relations"), list) else 0
    return {
        "schema_version": "ivd-batch-intake-validation-v1",
        "passed": not issues,
        "manifest": str(manifest_path.resolve()),
        "vault_path": vault_raw,
        "batch_id": manifest.get("batch_id"),
        "asset_count": len(assets),
        "relation_count": relation_count,
        "issue_count": len(issues),
        "issues": issues,
        "warning_count": len(warnings),
        "warnings": warnings,
        "note": "Only the explicit batch manifest and relation candidate file were checked; historical and unrelated Vault assets were not scanned.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--root", type=Path, help="optional root; paths must remain inside it")
    parser.add_argument("--relations", type=Path, help="optional ivd-relation-candidates-v1 JSON")
    parser.add_argument("--confirm-historical-vault", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    if isinstance(manifest, dict) and isinstance(manifest.get("assets"), list):
        if args.confirm_historical_vault:
            manifest["historical_vault_confirmed"] = True
        result = validate_batch_manifest(manifest, args.manifest, args.relations.resolve() if args.relations else None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["passed"] else 1
    issues: list[dict[str, Any]] = []
    if manifest.get("scope") != "current-batch":
        issues.append({"code": "scope_must_be_current_batch", "scope": manifest.get("scope")})
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        issues.append({"code": "files_required"})
        files = []

    seen: set[str] = set()
    for item in files:
        if not isinstance(item, dict) or not item.get("path"):
            issues.append({"code": "invalid_file_entry", "entry": item})
            continue
        path = Path(str(item["path"])).resolve()
        key = str(path).casefold()
        if key in seen:
            issues.append({"code": "duplicate_path", "path": str(path)})
        seen.add(key)
        if args.root:
            root = args.root.resolve()
            try:
                path.relative_to(root)
            except ValueError:
                issues.append({"code": "path_outside_root", "path": str(path), "root": str(root)})
        if not path.exists():
            issues.append({"code": "missing_file", "path": str(path), "type": item.get("type")})
            continue
        record: dict[str, Any] = {"path": str(path), "type": item.get("type"), "sha256": sha256(path)}
        expected_hash = item.get("sha256")
        if expected_hash and expected_hash.casefold() != record["sha256"].casefold():
            issues.append({"code": "sha256_mismatch", **record, "expected": expected_hash})
        data = frontmatter(path)
        if "review_version" in data and (not isinstance(data["review_version"], str) or not data["review_version"].strip()):
            issues.append({"code": "review_version_text_required", "path": str(path)})
        expected_status = item.get("expected_status")
        if expected_status and data.get("status") != expected_status:
            issues.append({"code": "status_mismatch", "path": str(path), "expected": expected_status, "actual": data.get("status")})
        if item.get("required_tags_keywords"):
            for field in ("tags", "keywords"):
                if not isinstance(data.get(field), list) or not data[field]:
                    issues.append({"code": "metadata_required", "path": str(path), "field": field})

    result = {
        "passed": not issues,
        "scope": "current-batch",
        "manifest": str(args.manifest),
        "file_count": len(files),
        "issue_count": len(issues),
        "issues": issues,
        "note": "Only manifest-listed files were checked; historical and unrelated Vault assets were not scanned.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())

