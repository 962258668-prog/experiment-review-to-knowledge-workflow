#!/usr/bin/env python3
"""Resolve extracted experiment links against a local asset index.

The output is a review-only candidate association list.  Existing source
registrations, handoff packages, and cards are referenced by path/ID and are
never copied or modified by this command.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


RELATION_LABELS = {
    "uses_products_from": "使用该实验产物",
    "supplements": "补充该实验",
    "related_to": "与该实验相关",
}


def normalize_title(value: str) -> str:
    value = re.sub(r"\s+", "", value or "").casefold()
    return re.sub(r"[。！？，、；：\-—_()（）\[\]{}<>《》\"'`]+", "", value)


def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SystemExit(f"输入必须是 JSON 对象: {path}")
    return value


def asset_ref(asset: dict[str, Any]) -> dict[str, Any]:
    ref = {
        "asset_type": asset.get("asset_type"),
        "asset_id": asset.get("asset_id"),
        "title": asset.get("title"),
        "status": asset.get("status"),
        "review_version": asset.get("review_version"),
        "path": asset.get("path"),
        "link_target": asset.get("link_target"),
        "display_type": asset.get("display_type"),
        "display_type_label": asset.get("display_type_label"),
        "display_summary": asset.get("display_summary") or asset.get("title"),
    }
    if all(ref.get(key) for key in ("link_target", "display_type", "display_type_label", "display_summary")):
        ref["wikilink_preview"] = (
            f"[[{ref['link_target']}|{ref['display_type']}｜"
            f"{ref['display_type_label']}：{ref['display_summary']}]]"
        )
    return ref


def build_lookups(index: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = defaultdict(list)
    assets = index.get("assets") or []
    if not isinstance(assets, list):
        return result
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        ref = asset_ref(asset)
        for key in asset.get("source_ids", []) or []:
            result[f"source_id:{key}"].append(ref)
        for key in (asset.get("file_ids", []) or []) + (asset.get("candidate_file_ids", []) or []):
            result[f"file_id:{key}"].append(ref)
        for key in asset.get("link_keys", []) or []:
            result[f"link_key:{key}"].append(ref)
        title_key = asset.get("title_key") or normalize_title(str(asset.get("title", "")))
        if title_key:
            result[f"title:{title_key}"].append(ref)
    return result


def unique_refs(refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    output = []
    for ref in refs:
        key = (str(ref.get("asset_type")), str(ref.get("asset_id")), str(ref.get("path")))
        if key not in seen:
            seen.add(key)
            output.append(ref)
    return sorted(output, key=lambda x: (str(x.get("asset_type")), str(x.get("asset_id"))))


def resolve_link(link: dict[str, Any], lookups: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    candidate_id = str(link.get("candidate_file_id", ""))
    link_key = str(link.get("link_key", ""))
    exact = unique_refs(lookups.get(f"link_key:{link_key}", []) + lookups.get(f"file_id:{candidate_id}", []))
    title_refs = []
    for title in link.get("link_texts", []) or []:
        title_refs.extend(lookups.get(f"title:{normalize_title(str(title))}", []))
    title_refs = unique_refs(title_refs)
    exact_ids = {(r.get("asset_type"), r.get("asset_id")) for r in exact}
    title_refs = [r for r in title_refs if (r.get("asset_type"), r.get("asset_id")) not in exact_ids]
    matches = []
    for ref in exact:
        matches.append({"match_type": "exact_document_identity", "confidence": "high", "asset": ref})
    for ref in title_refs:
        matches.append({"match_type": "link_text_title", "confidence": "medium", "asset": ref})
    matches = matches[:5]
    sources = [x["asset"] for x in matches if x["asset"].get("asset_type") == "source"]
    packages = [x["asset"] for x in matches if x["asset"].get("asset_type") == "package"]
    cards = [x["asset"] for x in matches if x["asset"].get("asset_type") == "card"]
    contexts = set(link.get("contexts", []) or [])
    relation_candidates = []
    if "materials" in contexts:
        relation_candidates.append({
            "relation_type": "uses_products_from",
            "relation_label": RELATION_LABELS["uses_products_from"],
            "basis": "材料表中的关联实验链接",
            "confidence": "contextual",
            "confirmed": False,
            "write_allowed": False,
        })
    if "purpose" in contexts:
        relation_candidates.append({
            "relation_type": "supplements",
            "relation_label": RELATION_LABELS["supplements"],
            "basis": "实验目的/背景中的关联实验链接",
            "confidence": "contextual",
            "confirmed": False,
            "write_allowed": False,
        })
    if not relation_candidates and "other" in contexts:
        relation_candidates.append({
            "relation_type": "related_to",
            "relation_label": RELATION_LABELS["related_to"],
            "basis": "链接位置尚未解析到目的或材料区域",
            "confidence": "low",
            "confirmed": False,
            "write_allowed": False,
        })
    distinct_instances = {
        (str(item["asset"].get("asset_type")), str(item["asset"].get("asset_id")), str(item["asset"].get("path")))
        for item in matches
    }
    if len(distinct_instances) > 1:
        resolution = "ambiguous_existing_assets_requires_selection"
    elif len(matches) == 1 and matches[0]["match_type"] == "link_text_title":
        resolution = "reuse_existing_asset_by_title_after_identity_check"
    elif matches:
        resolution = "reuse_existing_assets"
    else:
        resolution = "register_target_source_after_online_query"
    return {
        "link_key": link.get("link_key"),
        "canonical_url": link.get("canonical_url"),
        "candidate_file_id": link.get("candidate_file_id"),
        "tab": link.get("tab"),
        "link_texts": link.get("link_texts", []),
        "contexts": link.get("contexts", []),
        "occurrences": link.get("occurrences", []),
        "self_reference": bool(link.get("self_reference")),
        "matches": matches,
        "reuse": {
            "resolution": "ignore_self_reference" if link.get("self_reference") else resolution,
            "source_records": sources,
            "handoff_packages": packages,
            "knowledge_cards": cards,
            "copy_existing_assets": False,
        },
        "candidate_relations": [] if link.get("self_reference") else relation_candidates,
        "needs_user_confirmation": bool(matches and not link.get("self_reference")) or bool(relation_candidates),
        "ambiguous_match": len(distinct_instances) > 1,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="将实验链接与本地资产索引匹配，生成待确认关联清单")
    ap.add_argument("extraction", type=Path, help="extract_experiment_links.py 的输出")
    ap.add_argument("asset_index", type=Path, help="build_asset_link_index.py 的输出")
    ap.add_argument("output", type=Path, help="输出 link-association-preview.json")
    args = ap.parse_args()
    extraction = load(args.extraction)
    index = load(args.asset_index)
    lookups = build_lookups(index)
    links = [x for x in (extraction.get("links") or []) if isinstance(x, dict)]
    associations = [resolve_link(link, lookups) for link in links]
    source = extraction.get("source") if isinstance(extraction.get("source"), dict) else {}
    result = {
        "schema_version": "1.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "extraction_file": str(args.extraction),
        "asset_index": str(args.asset_index),
        "associations": associations,
        "summary": {
            "link_count": len(associations),
            "matched_link_count": sum(bool(x["matches"]) for x in associations),
            "unmatched_link_count": sum(not x["matches"] for x in associations),
            "self_reference_count": sum(bool(x["self_reference"]) for x in associations),
            "candidate_relation_count": sum(len(x["candidate_relations"]) for x in associations),
            "asset_reuse_count": sum(x["reuse"]["resolution"] == "reuse_existing_assets" for x in associations),
            "ambiguous_match_count": sum(bool(x["ambiguous_match"]) for x in associations),
        },
        "write_policy": {
            "preview_only": True,
            "confirmed": False,
            "write_allowed": False,
            "confirmation_required": "用户需按 link_key 或候选关系逐项确认，确认后才可写入交付包、知识卡和索引。",
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "summary": result["summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
