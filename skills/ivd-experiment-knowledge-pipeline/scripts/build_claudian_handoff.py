#!/usr/bin/env python3
"""Build a small, review-only Codex -> Claudian batch handoff.

The command deliberately does not modify the Vault.  It normalizes the assets
and candidate relations supplied for one batch, validates their identity and
paths, and writes the five files Claudian needs for later review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


ASSET_TYPES = {
    "RAW", "HND", "OBS", "ISS", "FND", "RULE", "REF", "DEC", "ACT", "RM", "STG", "CHG", "JR"
}
HANDOFF_SCRIPT_VERSION = "1.0"
TYPE_LABELS = {
    "RAW": "原始实验记录", "HND": "实验交付包", "OBS": "现象卡", "ISS": "开放问题卡",
    "FND": "证据结论卡", "RULE": "经验规则卡", "REF": "外部知识卡", "DEC": "决策记录",
    "ACT": "决策后实验行动", "RM": "阶段路线图", "STG": "阶段汇报", "CHG": "变更记录", "JR": "联合审阅",
}
ID_KEYS = {
    "RAW": ("asset_id", "source_id"), "HND": ("asset_id", "package_id"),
    "OBS": ("asset_id", "card_id"), "ISS": ("asset_id", "card_id"),
    "FND": ("asset_id", "card_id"), "RULE": ("asset_id", "card_id"),
    "REF": ("asset_id", "card_id", "source_id"), "DEC": ("asset_id", "decision_id"),
    "ACT": ("asset_id", "action_id"), "RM": ("asset_id", "roadmap_id"),
    "STG": ("asset_id", "report_id"), "CHG": ("asset_id", "change_id", "change_set_id"),
    "JR": ("asset_id", "review_id", "joint_review_id"),
}
TYPE_ALIASES = {
    "raw-source": "RAW", "source": "RAW", "handoff": "HND", "package": "HND",
    "knowledge-asset": None, "knowledge-source": "REF", "decision-record": "DEC",
    "decision-action": "ACT", "roadmap": "RM", "stage-report": "STG",
    "project-input-change": "CHG", "change-record": "CHG", "joint-review": "JR",
}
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
RELATION_LABELS = {
    "derived_from": "来源于", "source_of": "作为来源",
    "supports": "支持", "supported_by": "得到支持",
    "limits": "限制结论或适用范围", "limited_by": "受到限制",
    "contradicts": "形成矛盾或反证", "contradicted_by": "受到反证",
    "motivates": "推动后续行动或问题", "motivated_by": "由其推动",
    "tests": "验证问题或假设", "tested_by": "由其验证",
    "implements": "落实决策或路线", "implemented_by": "由其落实",
    "produces": "产生后续实验或资产", "produced_by": "由其产生",
    "resolves": "解决或关闭问题", "resolved_by": "由其解决",
    "reopens": "重新打开问题", "reopened_by": "由其重新打开",
    "supersedes": "替代旧版本", "superseded_by": "被新版本替代",
    "affected_by": "受到变更影响", "affects": "影响",
    "provides_background_for": "提供外部背景", "has_background_source": "有外部背景来源",
    "related_to": "一般关联",
}
EVIDENCE_ROLES = {
    "direct_internal_evidence", "indirect_internal_evidence", "external_background",
    "management_basis", "source_traceability", "version_relationship", "keyword_only_candidate",
}
ALLOWED_SCOPES = {"current_batch", "project", "vault"}
HISTORICAL_MARKERS = ("vault_final", "archive", "readability_migration", "snapshot", "迁移", "快照")
FORMAL_STATUSES = {"published", "approved", "effective"}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_id(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("asset_id", "source_id", "card_id", "package_id", "action_id", "decision_id", "roadmap_id", "change_id"):
            if value.get(key):
                return str(value[key]).strip()
        return ""
    return str(value or "").strip()


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def string_ids(value: Any) -> list[str]:
    result: list[str] = []
    for item in as_list(value):
        item_id = normalize_id(item)
        if item_id and item_id not in result:
            result.append(item_id)
    return result


def is_stable_id(value: str) -> bool:
    """Accept legacy stable IDs while excluding URLs, paths and prose."""
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-[A-Za-z0-9][A-Za-z0-9_.-]*", value.strip()))


def stable_ids(value: Any) -> tuple[list[str], list[str]]:
    values = string_ids(value)
    accepted = [item for item in values if is_stable_id(item)]
    rejected = [item for item in values if item not in accepted]
    return accepted, rejected


def read_frontmatter(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8-sig")
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    block = parts[1]
    try:
        import yaml  # type: ignore
        value = yaml.safe_load(block) or {}
        return value if isinstance(value, dict) else {}
    except ImportError:
        result: dict[str, Any] = {}
        for line in block.splitlines():
            match = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
            if match:
                key, raw = match.groups()
                raw = raw.strip().strip("'\"")
                if raw.startswith("[") or raw.startswith("{"):
                    try:
                        result[key] = json.loads(raw)
                        continue
                    except json.JSONDecodeError:
                        pass
                result[key] = raw
        return result


def load_data(path: Path) -> dict[str, Any]:
    if path.suffix.lower() == ".json":
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {"items": value}
    return read_frontmatter(path)


def heading_title(path: Path) -> str:
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


def infer_type(data: dict[str, Any], path: Path) -> str:
    explicit = str(data.get("asset_type") or data.get("card_type") or data.get("type") or "").strip()
    if explicit in ASSET_TYPES:
        return explicit
    if explicit in TYPE_ALIASES and TYPE_ALIASES[explicit]:
        return str(TYPE_ALIASES[explicit])
    name = path.name.upper()
    for code in ASSET_TYPES:
        if re.search(rf"(?:^|[_-]){code}(?:[_-]|\.|$)", name):
            return code
    return ""


def infer_id(data: dict[str, Any], asset_type: str) -> str:
    for key in ID_KEYS.get(asset_type, ("asset_id",)):
        if data.get(key):
            return normalize_id(data[key])
    return ""


def relative_path(path: Path, vault: Path) -> tuple[str | None, str]:
    try:
        return path.resolve().relative_to(vault.resolve()).as_posix(), "resolved"
    except ValueError:
        return None, "outside_vault"


def safe_project_directory(vault: Path, raw: str) -> tuple[str, Path]:
    candidate = Path(raw)
    absolute = candidate.resolve() if candidate.is_absolute() else (vault / candidate).resolve()
    try:
        relative = absolute.relative_to(vault.resolve()).as_posix()
    except ValueError as exc:
        raise SystemExit(f"project_directory 必须位于 vault_path 内: {raw}") from exc
    return relative, absolute


def assert_vault_path(vault: Path, confirm_historical: bool) -> None:
    lowered = str(vault).replace("\\", "/").casefold()
    if any(marker in lowered for marker in HISTORICAL_MARKERS) and not confirm_historical:
        raise SystemExit(
            "vault_path 包含历史/迁移特征（Vault_final、archive、readability_migration、snapshot 等）；"
            "如确需使用，请显式传入 --confirm-historical-vault。"
        )
    if not vault.is_dir():
        raise SystemExit(f"正式 Vault 不存在或不是目录: {vault}")


def asset_record(path: Path, data: dict[str, Any], vault: Path, batch_id: str, default_project_id: str) -> dict[str, Any]:
    asset_type = infer_type(data, path)
    asset_id = infer_id(data, asset_type)
    canonical, path_status = relative_path(path, vault)
    project_id = str(data.get("project_id") or data.get("project") or default_project_id or "").strip()
    explicit_related, unresolved_related = stable_ids(data.get("related_assets"))
    if not explicit_related:
        for key in ("related_cards", "related_actions", "related_decisions", "related_routes", "related_handoffs", "related_raw_records"):
            related_ids, related_rejected = stable_ids(data.get(key))
            unresolved_related.extend(related_rejected)
            for item_id in related_ids:
                if item_id not in explicit_related:
                    explicit_related.append(item_id)
    source_refs, unresolved_source_refs = stable_ids(data.get("source_refs"))
    if not source_refs and asset_type == "RAW" and data.get("source_id"):
        source_refs = [normalize_id(data["source_id"])]
    status = str(data.get("status") or "candidate").strip()
    review_version = str(data.get("review_version") or "v0.1").strip()
    title = str(data.get("title") or heading_title(path)).strip()
    change_state = str(data.get("change_state") or data.get("manifest_state") or "created").strip()
    if status == "superseded" and change_state == "created":
        change_state = "superseded"
    return {
        "asset_id": asset_id,
        "asset_type": asset_type,
        "title": title,
        "status": status,
        "status_label": data.get("status_label"),
        "review_version": review_version,
        "project_id": project_id,
        "stage_id": str(data.get("stage_id") or "").strip(),
        "batch_id": str(data.get("batch_id") or batch_id).strip(),
        "experiment_date": str(data.get("experiment_date") or "").strip(),
        "created_at": str(data.get("created_at") or data.get("created") or "").strip(),
        "updated_at": str(data.get("updated_at") or data.get("updated") or "").strip(),
        "canonical_path": canonical,
        "source_path": str(path.resolve()),
        "path_status": path_status,
        "source_refs": source_refs,
        "unresolved_source_refs": unresolved_source_refs,
        "related_assets": explicit_related,
        "unresolved_related_assets": unresolved_related,
        "supersedes": string_ids(data.get("supersedes")),
        "superseded_by": string_ids(data.get("superseded_by")),
        "approved_by": str(data.get("approved_by") or "").strip(),
        "approved_at": str(data.get("approved_at") or "").strip(),
        "approval_scope": str(data.get("approval_scope") or "").strip(),
        "change_state": change_state if change_state in {"created", "updated", "superseded", "unchanged"} else "created",
    }


def asset_index(assets: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(asset.get("asset_id")): asset for asset in assets if asset.get("asset_id")}


def target_ref(asset_id: str, index: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    return index.get(asset_id)


def hash_candidate(batch_id: str, source_id: str, relation: str, target_id: str) -> str:
    key = "|".join((batch_id, source_id, relation, target_id)).encode("utf-8")
    return f"RELC-{batch_id}-{hashlib.sha1(key).hexdigest()[:10]}"


def relation_paths(source_id: str, target_id: str, index: dict[str, dict[str, Any]]) -> tuple[str | None, str | None]:
    source = index.get(source_id) or {}
    target = index.get(target_id) or {}
    return source.get("canonical_path"), target.get("canonical_path")


def wikilink(asset_id: str, index: dict[str, dict[str, Any]]) -> str:
    asset = index.get(asset_id) or {}
    asset_type = str(asset.get("asset_type") or "ASSET")
    label = TYPE_LABELS.get(asset_type, asset_type)
    title = str(asset.get("title") or asset_id)
    return f"[[{asset_id}|{asset_type}｜{label}：{title}]]"


def canonical_relation(raw: dict[str, Any], batch_id: str, index: dict[str, dict[str, Any]]) -> dict[str, Any]:
    source_id = normalize_id(raw.get("source_id") or raw.get("source") or raw.get("from_id"))
    target_id = normalize_id(raw.get("target_id") or raw.get("target") or raw.get("to_id"))
    relation = str(raw.get("relation") or raw.get("relation_type") or "related_to").strip()
    legacy = {"uses_products_from": "related_to", "supplements": "related_to"}
    unresolved_reason = raw.get("unresolved_reason")
    if relation in legacy:
        unresolved_reason = unresolved_reason or "legacy_relation_type_requires_manual_mapping"
        relation = legacy[relation]
    if relation not in RELATION_INVERSES:
        unresolved_reason = unresolved_reason or "relation_type_not_in_controlled_vocabulary"
        relation = "related_to"
    inverse = str(raw.get("inverse_relation") or RELATION_INVERSES[relation]).strip()
    if inverse != RELATION_INVERSES[relation]:
        unresolved_reason = unresolved_reason or "inverse_relation_mismatch"
        inverse = RELATION_INVERSES[relation]
    source_asset = index.get(source_id) or {}
    target_asset = index.get(target_id) or {}
    evidence_role = str(raw.get("evidence_role") or "").strip()
    if not evidence_role:
        evidence_role = "external_background" if source_asset.get("asset_type") == "REF" or target_asset.get("asset_type") == "REF" else "indirect_internal_evidence"
    if evidence_role not in EVIDENCE_ROLES:
        evidence_role = "indirect_internal_evidence"
        unresolved_reason = unresolved_reason or "evidence_role_normalized"
    if relation in {"supports", "resolves", "contradicts"} and evidence_role == "keyword_only_candidate":
        unresolved_reason = unresolved_reason or "strong_relation_forbidden_from_keyword_only_match"
    source_path, target_path = relation_paths(source_id, target_id, index)
    if not source_id:
        unresolved_reason = unresolved_reason or "missing_source_id"
    if not target_id:
        unresolved_reason = unresolved_reason or "missing_target_id"
    if target_id and target_id not in index:
        unresolved_reason = unresolved_reason or "target_not_in_batch_manifest"
    if source_id and source_id not in index:
        unresolved_reason = unresolved_reason or "source_not_in_batch_manifest"
    basis = str(raw.get("basis") or "").strip()
    confidence = str(raw.get("confidence") or "low").strip().lower()
    if confidence not in {"high", "medium", "low", "contextual"}:
        confidence = "low"
    status = str(raw.get("status") or "proposed").strip()
    if status != "proposed":
        unresolved_reason = unresolved_reason or "candidate_status_normalized_to_proposed"
    refs = string_ids(raw.get("evidence_refs"))
    candidate_id = str(raw.get("candidate_id") or hash_candidate(batch_id, source_id, relation, target_id))
    return {
        "candidate_id": candidate_id,
        "source_id": source_id,
        "relation": relation,
        "inverse_relation": inverse,
        "target_id": target_id,
        "basis": basis,
        "evidence_refs": refs,
        "evidence_role": evidence_role,
        "confidence": confidence,
        "status": "proposed",
        "requires_human_approval": True,
        "source_path": raw.get("source_path") or source_path,
        "target_path": raw.get("target_path") or target_path,
        "unresolved_reason": unresolved_reason,
        "source_wikilink": wikilink(source_id, index) if source_id else None,
        "target_wikilink": wikilink(target_id, index) if target_id else None,
    }


def load_relation_items(path: Path) -> list[dict[str, Any]]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        return []
    items: list[dict[str, Any]] = []
    for key in ("relations", "relation_candidates", "candidate_relations"):
        if isinstance(value.get(key), list):
            items.extend(item for item in value[key] if isinstance(item, dict))
    for association in value.get("associations", []) if isinstance(value.get("associations"), list) else []:
        if not isinstance(association, dict):
            continue
        parent = {key: association.get(key) for key in ("source_id", "source_path", "target_id", "target_path") if association.get(key)}
        for item in association.get("candidate_relations", []) if isinstance(association.get("candidate_relations"), list) else []:
            if isinstance(item, dict):
                merged = dict(parent)
                merged.update(item)
                items.append(merged)
    return items


def generated_source_relations(assets: list[dict[str, Any]], index: dict[str, dict[str, Any]], batch_id: str) -> list[dict[str, Any]]:
    generated: list[dict[str, Any]] = []
    for asset in assets:
        source_id = str(asset.get("asset_id") or "")
        for target_id in asset.get("source_refs", []):
            if target_id == source_id:
                # RAW records often mirror their own source_id for traceability;
                # that is not a scientific self-relation.
                continue
            target = index.get(target_id) or {}
            if target.get("asset_type") == "REF":
                generated.append({
                    "source_id": target_id, "relation": "provides_background_for", "target_id": source_id,
                    "basis": "source_refs 结构化来源字段；外部知识默认仅作背景",
                    "evidence_refs": [target_id], "evidence_role": "external_background", "confidence": "medium",
                })
            else:
                generated.append({
                    "source_id": source_id, "relation": "derived_from", "target_id": target_id,
                    "basis": "source_refs 结构化来源字段", "evidence_refs": [target_id],
                    "evidence_role": "source_traceability", "confidence": "high",
                })
        for target_id in asset.get("related_assets", []):
            if target_id == source_id:
                continue
            generated.append({
                "source_id": source_id, "relation": "related_to", "target_id": target_id,
                "basis": "related_assets 一般关联字段；不代表科学支持关系",
                "evidence_refs": [], "evidence_role": "indirect_internal_evidence", "confidence": "low",
            })
    return generated


def dedupe_relations(relations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in relations:
        key = (str(item.get("source_id")), str(item.get("relation")), str(item.get("target_id")))
        if key not in merged:
            merged[key] = item
            continue
        current = merged[key]
        current["evidence_refs"] = sorted(set(string_ids(current.get("evidence_refs")) + string_ids(item.get("evidence_refs"))))
        current["basis"] = current.get("basis") or item.get("basis")
        if current.get("confidence") == "low" and item.get("confidence") in {"medium", "high"}:
            current["confidence"] = item["confidence"]
        if not current.get("unresolved_reason"):
            current["unresolved_reason"] = item.get("unresolved_reason")
    return sorted(merged.values(), key=lambda x: (str(x.get("source_id")), str(x.get("relation")), str(x.get("target_id"))))


def validate_context(
    vault: Path,
    project_directory: str,
    write_scope: str,
    scope: str,
    confirm_historical: bool = False,
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    if not vault.is_dir():
        issues.append({"severity": "error", "code": "vault_missing", "path": str(vault)})
    if scope not in ALLOWED_SCOPES:
        issues.append({"severity": "error", "code": "invalid_relation_discovery_scope", "value": scope})
    if not write_scope.strip():
        issues.append({"severity": "error", "code": "write_scope_required"})
    if not project_directory.strip():
        issues.append({"severity": "error", "code": "project_directory_required"})
    lowered = str(vault).replace("\\", "/").casefold()
    if any(marker in lowered for marker in HISTORICAL_MARKERS) and not confirm_historical:
        issues.append({"severity": "error", "code": "historical_vault_requires_explicit_confirmation", "path": str(vault)})
    return issues


def validate_assets(assets: list[dict[str, Any]], vault: Path) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    seen: set[str] = set()
    for asset in assets:
        asset_id = str(asset.get("asset_id") or "")
        if not asset_id:
            issues.append({"severity": "error", "code": "asset_id_required", "asset": asset})
        elif asset_id in seen:
            issues.append({"severity": "error", "code": "duplicate_asset_id", "asset_id": asset_id})
        seen.add(asset_id)
        if asset.get("asset_type") not in ASSET_TYPES:
            issues.append({"severity": "error", "code": "invalid_asset_type", "asset_id": asset_id, "asset_type": asset.get("asset_type")})
        if not asset.get("canonical_path"):
            issues.append({"severity": "error", "code": "canonical_path_required", "asset_id": asset_id})
        elif asset.get("path_status") == "resolved" and not (vault / str(asset["canonical_path"])).is_file():
            issues.append({"severity": "error", "code": "canonical_path_missing", "asset_id": asset_id, "path": asset["canonical_path"]})
        for field in ("source_refs", "related_assets", "supersedes", "superseded_by"):
            if not isinstance(asset.get(field), list):
                issues.append({"severity": "error", "code": "field_must_be_array", "asset_id": asset_id, "field": field})
        for field in ("unresolved_source_refs", "unresolved_related_assets"):
            if asset.get(field):
                issues.append({"severity": "warning", "code": "non_stable_reference_requires_manual_resolution", "asset_id": asset_id, "field": field, "values": asset[field]})
        if asset.get("status") in FORMAL_STATUSES:
            for field in ("approved_by", "approved_at", "approval_scope"):
                if not str(asset.get(field) or "").strip():
                    issues.append({"severity": "error", "code": "formal_asset_missing_approval", "asset_id": asset_id, "field": field})
    return issues


def validate_relations(relations: list[dict[str, Any]], assets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    index = asset_index(assets)
    seen: set[tuple[str, str, str]] = set()
    for relation in relations:
        source_id = str(relation.get("source_id") or "")
        target_id = str(relation.get("target_id") or "")
        rel = str(relation.get("relation") or "")
        key = (source_id, rel, target_id)
        if key in seen:
            issues.append({"severity": "error", "code": "duplicate_relation_candidate", "source_id": source_id, "relation": rel, "target_id": target_id})
        seen.add(key)
        if not source_id:
            issues.append({"severity": "error", "code": "source_id_required", "candidate_id": relation.get("candidate_id")})
        elif source_id not in index:
            # Existing formal assets may be outside this batch.  Keep the
            # stable ID and path for Claudian, but make the unresolved scope
            # explicit instead of pretending it was batch-resolved.
            if not relation.get("source_path") and not relation.get("unresolved_reason"):
                issues.append({"severity": "error", "code": "source_not_resolved", "candidate_id": relation.get("candidate_id"), "source_id": source_id})
            else:
                issues.append({"severity": "warning", "code": "source_outside_batch_manifest", "candidate_id": relation.get("candidate_id"), "source_id": source_id})
        if not target_id and not relation.get("unresolved_reason"):
            issues.append({"severity": "error", "code": "target_required_or_unresolved_reason", "candidate_id": relation.get("candidate_id")})
        if target_id and target_id not in index:
            if not relation.get("target_path") and not relation.get("unresolved_reason"):
                issues.append({"severity": "error", "code": "target_not_resolved", "candidate_id": relation.get("candidate_id"), "target_id": target_id})
            else:
                issues.append({"severity": "warning", "code": "target_outside_batch_manifest", "candidate_id": relation.get("candidate_id"), "target_id": target_id})
        if rel not in RELATION_INVERSES:
            issues.append({"severity": "error", "code": "relation_not_controlled", "candidate_id": relation.get("candidate_id"), "relation": rel})
        if relation.get("inverse_relation") != RELATION_INVERSES.get(rel):
            issues.append({"severity": "error", "code": "inverse_relation_mismatch", "candidate_id": relation.get("candidate_id")})
        if not str(relation.get("basis") or "").strip():
            issues.append({"severity": "error", "code": "basis_required", "candidate_id": relation.get("candidate_id")})
        if relation.get("evidence_role") not in EVIDENCE_ROLES:
            issues.append({"severity": "error", "code": "invalid_evidence_role", "candidate_id": relation.get("candidate_id")})
        if relation.get("status") != "proposed":
            issues.append({"severity": "error", "code": "candidate_status_must_be_proposed", "candidate_id": relation.get("candidate_id")})
        if rel in {"supports", "resolves", "contradicts"} and relation.get("evidence_role") == "keyword_only_candidate":
            issues.append({"severity": "error", "code": "strong_relation_from_keyword_only", "candidate_id": relation.get("candidate_id")})
        if source_id == target_id and source_id:
            issues.append({"severity": "error", "code": "self_relation", "candidate_id": relation.get("candidate_id"), "asset_id": source_id})
        target = index.get(target_id) or {}
        if target.get("status") == "superseded":
            issues.append({"severity": "warning", "code": "target_is_superseded", "candidate_id": relation.get("candidate_id"), "target_id": target_id})
    return issues


def render_review(relations: list[dict[str, Any]], batch_id: str, vault_path: str, scope: str) -> str:
    rows = [
        "# 关系候选人工审核表",
        "",
        f"- 批次：`{batch_id}`",
        f"- Vault：`{vault_path}`",
        f"- 发现范围：`{scope}`",
        "- 默认状态：拟议，待验证/待确认（proposed）",
        "- 说明：本表只展示候选关系，不授权正式双向写回。",
        "",
        "| 候选编号 | 来源 | 建议关系 | 目标 | 反向关系 | 依据 | 证据角色 | 置信度 | 审核状态 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for item in relations:
        def cell(value: Any) -> str:
            return str(value or "").replace("|", "\\|").replace("\n", "<br>")
        rows.append("| " + " | ".join([
            cell(item.get("candidate_id")), cell(item.get("source_wikilink") or item.get("source_id")),
            cell(f"{item.get('relation')}（{RELATION_LABELS.get(str(item.get('relation')), '')}）"),
            cell(item.get("target_wikilink") or item.get("target_id")), cell(item.get("inverse_relation")),
            cell(item.get("basis")), cell(item.get("evidence_role")), cell(item.get("confidence")),
            cell("待人工确认（proposed）"),
        ]) + " |")
    if not relations:
        rows.extend(["", "本批次未生成关系候选。"])
    return "\n".join(rows) + "\n"


def experiment_date_range(assets: list[dict[str, Any]]) -> str:
    dates = sorted({str(asset.get("experiment_date") or "").strip() for asset in assets if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(asset.get("experiment_date") or "").strip())})
    if not dates:
        return "未从本批次资产元数据解析到"
    return dates[0] if len(dates) == 1 else f"{dates[0]} 至 {dates[-1]}"


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault-path", required=True, type=Path)
    parser.add_argument("--project-directory", required=True)
    parser.add_argument("--write-scope", required=True, help="本次允许的写入范围；本脚本只生成交接包，不写 Vault")
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--asset", action="append", default=[], type=Path, help="本批次资产 Markdown/JSON；可重复")
    parser.add_argument("--relation-input", action="append", default=[], type=Path, help="已有关系候选 JSON；可重复")
    parser.add_argument("--relation-discovery-scope", choices=sorted(ALLOWED_SCOPES), default="current_batch")
    parser.add_argument("--project-id", default="")
    parser.add_argument("--stage-id", default="")
    parser.add_argument("--skill", action="append", default=[])
    parser.add_argument("--script", action="append", default=[])
    parser.add_argument("--confirm-historical-vault", action="store_true")
    args = parser.parse_args()

    vault = args.vault_path.resolve()
    assert_vault_path(vault, args.confirm_historical_vault)
    project_directory, project_path = safe_project_directory(vault, args.project_directory)
    if not project_path.exists():
        raise SystemExit(f"project_directory 不存在: {project_path}")
    context_issues = validate_context(
        vault,
        project_directory,
        args.write_scope,
        args.relation_discovery_scope,
        args.confirm_historical_vault,
    )
    if any(issue["severity"] == "error" for issue in context_issues):
        raise SystemExit(json.dumps({"passed": False, "issues": context_issues}, ensure_ascii=False))

    assets: list[dict[str, Any]] = []
    for raw_path in args.asset:
        path = raw_path.resolve()
        if not path.is_file():
            raise SystemExit(f"资产文件不存在: {path}")
        assets.append(asset_record(path, load_data(path), vault, args.batch_id, args.project_id))
    index = asset_index(assets)
    relations: list[dict[str, Any]] = []
    relations.extend(canonical_relation(item, args.batch_id, index) for item in generated_source_relations(assets, index, args.batch_id))
    for relation_path in args.relation_input:
        path = relation_path.resolve()
        if not path.is_file():
            raise SystemExit(f"关系候选输入不存在: {path}")
        relations.extend(canonical_relation(item, args.batch_id, index) for item in load_relation_items(path))
    relations = dedupe_relations(relations)
    for relation in relations:
        relation["candidate_id"] = hash_candidate(args.batch_id, str(relation.get("source_id")), str(relation.get("relation")), str(relation.get("target_id")))

    asset_manifest = {
        "schema_version": "ivd-batch-manifest-v1",
        "batch_id": args.batch_id,
        "vault_path": str(vault),
        "historical_vault_confirmed": bool(args.confirm_historical_vault),
        "project_directory": project_directory,
        "write_scope": args.write_scope,
        "formal_write_allowed": False,
        "relation_discovery_scope": args.relation_discovery_scope,
        "generated_at": now_iso(),
        "generator": {
            "workflow": "Codex IVD workflow",
            "skills": args.skill,
            "scripts": args.script,
            "script_versions": {"build_claudian_handoff.py": HANDOFF_SCRIPT_VERSION},
        },
        "assets": assets,
        "summary": {
            "asset_count": len(assets),
            "created": sum(asset["change_state"] == "created" for asset in assets),
            "updated": sum(asset["change_state"] == "updated" for asset in assets),
            "superseded": sum(asset["change_state"] == "superseded" for asset in assets),
            "unchanged": sum(asset["change_state"] == "unchanged" for asset in assets),
            "approved_assets": sum(asset["status"] in FORMAL_STATUSES for asset in assets),
            "candidate_assets": sum(asset["status"] not in FORMAL_STATUSES for asset in assets),
        },
    }
    relation_manifest = {
        "schema_version": "ivd-relation-candidates-v1",
        "batch_id": args.batch_id,
        "vault_path": str(vault),
        "historical_vault_confirmed": bool(args.confirm_historical_vault),
        "project_directory": project_directory,
        "formal_write_allowed": False,
        "relation_discovery_scope": args.relation_discovery_scope,
        "generated_at": now_iso(),
        "relations": relations,
        "write_policy": {
            "preview_only": True,
            "confirmed": False,
            "write_allowed": False,
            "note": "候选关系必须由人工逐条确认；本脚本不执行正式双向写回。",
        },
    }
    asset_issues = validate_assets(assets, vault)
    relation_issues = validate_relations(relations, assets)
    validation = {
        "schema_version": "ivd-batch-intake-validation-v1",
        "batch_id": args.batch_id,
        "vault_path": str(vault),
        "historical_vault_confirmed": bool(args.confirm_historical_vault),
        "project_directory": project_directory,
        "write_scope": args.write_scope,
        "formal_write_allowed": False,
        "relation_discovery_scope": args.relation_discovery_scope,
        "generated_at": now_iso(),
        "passed": not any(issue["severity"] == "error" for issue in context_issues + asset_issues + relation_issues),
        "asset_count": len(assets),
        "relation_count": len(relations),
        "issues": context_issues + asset_issues + relation_issues,
        "note": "只检查本批次输入和显式生成的候选关系，不扫描全库，不修改正式 Vault。",
    }
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "01_batch_asset_manifest.json", asset_manifest)
    write_json(out_dir / "02_relation_candidates.json", relation_manifest)
    (out_dir / "03_relation_review.md").write_text(render_review(relations, args.batch_id, str(vault), args.relation_discovery_scope), encoding="utf-8")
    write_json(out_dir / "04_batch_intake_validation.json", validation)
    validation_lines = [
        "# 批次交接包机械校验报告", "", f"- 批次：`{args.batch_id}`", f"- Vault：`{vault}`",
        f"- 项目目录：`{project_directory}`", f"- 写入范围：`{args.write_scope}`",
        f"- 关系发现范围：`{args.relation_discovery_scope}`", f"- 资产数量：`{len(assets)}`",
        f"- 候选关系数量：`{len(relations)}`", f"- 结果：`{'通过（passed）' if validation['passed'] else '未通过（failed）'}`", "",
    ]
    if validation["issues"]:
        validation_lines += ["| 严重性 | 代码 | 对象 | 说明 |", "|---|---|---|---|"]
        for issue in validation["issues"]:
            validation_lines.append("| {severity} | {code} | {object} | {detail} |".format(
                severity=issue.get("severity", ""), code=issue.get("code", ""),
                object=issue.get("asset_id") or issue.get("candidate_id") or "",
                detail=str(issue.get("path") or issue.get("target_id") or issue.get("field") or "").replace("|", "\\|"),
            ))
    else:
        validation_lines.append("未发现阻断问题。")
    validation_lines += ["", "候选关系不会自动进入正式 Vault；正式双向链接、关系索引和全库维护由 Claudian 在人工批准后执行。"]
    (out_dir / "05_batch_intake_validation.md").write_text("\n".join(validation_lines) + "\n", encoding="utf-8")
    readme = [
        "# Codex → Claudian 批次交接包", "", f"- 正式 Vault：`{vault}`", f"- 项目目录：`{project_directory}`",
        f"- 批次 ID：`{args.batch_id}`", f"- 生成时间：`{asset_manifest['generated_at']}`",
        f"- 生成资产数量：`{len(assets)}`", f"- 候选关系数量：`{len(relations)}`",
        f"- 已批准资产数量：`{asset_manifest['summary']['approved_assets']}`",
        f"- 待批准资产数量：`{asset_manifest['summary']['candidate_assets']}`",
        f"- 未解析关系数量：`{sum(bool(item.get('unresolved_reason')) for item in relations)}`",
        f"- 关系发现范围：`{args.relation_discovery_scope}`", "", "## 读取顺序", "",
        "1. 先读取 `01_batch_asset_manifest.json` 定位本批次资产。",
        "2. 再读取 `02_relation_candidates.json` 获取机器候选关系。",
        "3. 用 `03_relation_review.md` 逐条人工确认。",
        "4. 查看 `04/05_batch_intake_validation` 处理路径、ID、状态和关系格式问题。",
        "", "## 写入边界", "", "本目录是交接产物，不是正式知识资产，不应加入正式知识卡索引。候选关系默认状态为 `proposed`，不得直接写回 Vault。",
        "", "## 生成信息", "",
        f"- 使用 skills：`{', '.join(args.skill) if args.skill else '未在调用中声明'}`",
        f"- 使用脚本：`{', '.join(args.script) if args.script else 'build_claudian_handoff.py'}`",
        f"- 交接脚本版本：`{HANDOFF_SCRIPT_VERSION}`",
        f"- 覆盖实验日期：`{experiment_date_range(assets)}`",
    ]
    (out_dir / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    print(json.dumps({"out_dir": str(out_dir), "batch_id": args.batch_id, "asset_count": len(assets), "relation_count": len(relations), "passed": validation["passed"]}, ensure_ascii=False))
    return 0 if validation["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
