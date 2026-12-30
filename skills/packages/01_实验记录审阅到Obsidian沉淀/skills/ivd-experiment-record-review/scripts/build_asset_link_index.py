#!/usr/bin/env python3
"""Build a lightweight local index for reusing existing IVD assets.

The index is deliberately derived data.  It records where an existing source,
handoff package, or knowledge card lives and which Tencent document identities
it references, so a new experiment can link to it instead of copying it.  No
asset file is modified.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qs, unquote, urlsplit


URL_RE = re.compile(
    r"https?://docs\.qq\.com/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+(?:\?[^\s<>\"')\]]*)?",
    re.IGNORECASE,
)

TYPE_DISPLAY = {
    "source": ("RAW", "原始实验记录"),
    "knowledge-source": ("SRC", "外部知识来源"),
    "package": ("HND", "实验交付包"),
    "OBS": ("OBS", "现象卡"), "ISS": ("ISS", "开放问题卡"),
    "FND": ("FND", "证据结论卡"), "RULE": ("RULE", "经验规则卡"),
    "REF": ("REF", "外部知识卡"),
    "decision": ("DEC", "决策记录"), "action": ("ACT", "决策后实验行动"),
    "roadmap": ("RM", "阶段路线图"), "stage_report": ("STG", "阶段汇报"),
    "change": ("CHG", "变更记录"), "joint_review": ("JR", "联合审阅"),
}


def text(value: Any) -> str:
    return "" if value is None else str(value)


def normalize_title(value: str) -> str:
    value = re.sub(r"\s+", "", value or "").casefold()
    return re.sub(r"[。！？，、；：\-—_()（）\[\]{}<>《》\"'`]+", "", value)


def normalize_url(raw_url: str) -> dict[str, str] | None:
    raw_url = html.unescape(raw_url or "").replace("\\&", "&").strip().rstrip("，。；：,.;)")
    parsed = urlsplit(raw_url)
    if parsed.netloc.lower() != "docs.qq.com":
        return None
    parts = [unquote(x) for x in parsed.path.split("/") if x]
    if len(parts) < 2 or not re.fullmatch(r"[A-Za-z0-9_-]+", parts[1]):
        return None
    query = parse_qs(parsed.query, keep_blank_values=True)
    tab = query.get("tab", [None])[0]
    canonical = f"https://docs.qq.com/{parts[0]}/{parts[1]}"
    return {
        "canonical_url": canonical,
        "doc_type": parts[0],
        "candidate_file_id": parts[1],
        "tab": tab or "",
        "link_key": f"{parts[0]}:{parts[1]}:{tab or ''}",
    }


def iter_urls(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield from URL_RE.findall(value)
    elif isinstance(value, list):
        for item in value:
            yield from iter_urls(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_urls(item)


def walk_dicts(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_dicts(child)


def parse_frontmatter(raw: str) -> dict[str, Any]:
    if not raw.startswith("---"):
        return {}
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}
    block = parts[1]
    try:
        import yaml  # type: ignore

        parsed = yaml.safe_load(block)
        return parsed if isinstance(parsed, dict) else {}
    except ImportError:
        # Keep the index usable on a minimal Python installation.  This parser
        # intentionally handles only scalar/inline JSON values; nested source
        # references remain discoverable from the document body URLs.
        result: dict[str, Any] = {}
        for line in block.splitlines():
            match = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
            if not match:
                continue
            key, value = match.groups()
            value = value.strip()
            try:
                result[key] = json.loads(value)
            except json.JSONDecodeError:
                result[key] = value.strip("'\"")
        return result


def classify(path: Path, data: Any) -> tuple[str, str | None]:
    name = path.name.casefold()
    dicts = list(walk_dicts(data)) if isinstance(data, (dict, list)) else []
    for item in dicts:
        if item.get("package_id"):
            return "package", text(item["package_id"])
        if item.get("card_id"):
            return "card", text(item["card_id"])
        if item.get("type") == "knowledge-source":
            return "knowledge-source", text(item.get("source_id") or item.get("id")) or None
        if item.get("source_id") or item.get("type") == "raw-source":
            return "source", text(item.get("source_id") or item.get("id")) or None
        for field, asset_type in (
            ("decision_id", "decision"), ("action_id", "action"),
            ("roadmap_id", "roadmap"), ("report_id", "stage_report"),
            ("change_id", "change"), ("review_id", "joint_review"),
            ("joint_review_id", "joint_review"),
        ):
            if item.get(field):
                return asset_type, text(item[field])
    if path.suffix.lower() in {".md", ".markdown"}:
        front = data if isinstance(data, dict) else {}
        if front.get("package_id"):
            return "package", text(front["package_id"])
        if front.get("card_id"):
            return "card", text(front["card_id"])
        if front.get("type") == "knowledge-source":
            return "knowledge-source", text(front.get("source_id") or front.get("id")) or None
        if front.get("source_id") or front.get("type") == "raw-source":
            return "source", text(front.get("source_id") or front.get("id")) or None
    # JSON exports containing only cells are raw evidence, not an asset record.
    # Skip them unless the filename itself clearly declares a source record.
    if "raw" in name and path.suffix.lower() in {".json", ".yaml", ".yml"}:
        return "source", path.stem
    return "", None


def collect_fields(data: Any, raw_text: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for item in walk_dicts(data):
        for key in (
            "package_id", "card_id", "candidate_id", "source_id", "title", "status",
            "project", "project_id", "experiment_date", "experiment_date_start",
            "experiment_date_end", "file_id", "verified_file_id", "source_refs",
            "related_cards", "related_packages", "related_experiments", "source_url",
            "related_actions", "aliases", "card_type", "status_label",
            "decision_id", "action_id", "roadmap_id", "report_id", "change_id", "review_id",
            "joint_review_id",
            "tencent_doc_url", "url", "type", "review_version",
        ):
            if key in item and item[key] not in (None, "", [], {}):
                fields.setdefault(key, item[key])
    if not fields:
        fields["title"] = ""
    return fields


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [text(item).strip() for item in value if text(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _heading_title(raw_text: str) -> str:
    match = re.search(r"(?m)^#\s+(.+?)\s*$", raw_text)
    return match.group(1).strip() if match else ""


def _display_meta(asset_type: str, fields: dict[str, Any]) -> tuple[str, str]:
    if asset_type == "card":
        return TYPE_DISPLAY.get(text(fields.get("card_type")).upper(), ("", ""))
    return TYPE_DISPLAY.get(asset_type, ("", ""))


def asset_record(path: Path, root: Path, data: Any, raw_text: str) -> dict[str, Any] | None:
    asset_type, asset_id = classify(path, data)
    if not asset_type:
        return None
    fields = collect_fields(data, raw_text)
    title = text(fields.get("title") or _heading_title(raw_text) or path.stem)
    urls = []
    for raw_url in iter_urls(raw_text):
        normalized = normalize_url(raw_url)
        if normalized and normalized not in urls:
            urls.append(normalized)
    for raw_url in iter_urls(fields):
        normalized = normalize_url(raw_url)
        if normalized and normalized not in urls:
            urls.append(normalized)
    source_ids = set()
    for item in walk_dicts(fields.get("source_refs", [])):
        if item.get("source_id"):
            source_ids.add(text(item["source_id"]))
        if item.get("file_id"):
            fields.setdefault("file_ids", []).append(text(item["file_id"]))
    if fields.get("source_id"):
        source_ids.add(text(fields["source_id"]))
    file_ids = {text(x) for x in fields.get("file_ids", []) if x}
    for key in ("file_id", "verified_file_id"):
        if fields.get(key):
            file_ids.add(text(fields[key]))
    candidate_ids = {url["candidate_file_id"] for url in urls}
    link_keys = {url["link_key"] for url in urls}
    title_key = normalize_title(title)
    stable_id = asset_id or hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:16]
    display_type, display_type_label = _display_meta(asset_type, fields)
    try:
        relative = path.relative_to(root)
    except ValueError:
        relative = path
    return {
        "asset_type": asset_type,
        "asset_id": stable_id,
        "path": str(path),
        "paths": [str(path)],
        "link_target": relative.with_suffix("").as_posix(),
        "title": title,
        "title_key": title_key,
        "aliases": _string_list(fields.get("aliases")),
        "display_type": display_type,
        "display_type_label": display_type_label,
        "display_summary": title,
        "status": fields.get("status"),
        "source_ids": sorted(source_ids),
        "file_ids": sorted(file_ids),
        "candidate_file_ids": sorted(candidate_ids),
        "link_keys": sorted(link_keys),
        "urls": urls,
        "related_cards": fields.get("related_cards", []),
        "related_packages": fields.get("related_packages", []),
        "related_actions": fields.get("related_actions", []),
        "review_version": fields.get("review_version"),
        "experiment_dates": [
            x for x in (
                fields.get("experiment_date"), fields.get("experiment_date_start"),
                fields.get("experiment_date_end"),
            ) if x not in (None, "")
        ],
    }


def merge_assets(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge only JSON/Markdown companions with the same path stem.

    Reused stable IDs in another directory, status or version remain separate
    instances so callers cannot silently select the wrong historical asset.
    """
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for record in records:
        path = Path(record["path"])
        key = (record["asset_type"], record["asset_id"], str(path.with_suffix("")))
        old = merged.get(key)
        if old is None:
            merged[key] = record
            continue
        for field in ("source_ids", "file_ids", "candidate_file_ids", "link_keys", "experiment_dates", "aliases"):
            values = list(old.get(field, [])) + list(record.get(field, []))
            old[field] = sorted({text(x) for x in values if text(x)})
        old["paths"] = sorted(set(old.get("paths", []) + record.get("paths", [])))
        markdown_paths = [item for item in old["paths"] if Path(item).suffix.lower() in {".md", ".markdown"}]
        old["path"] = markdown_paths[0] if markdown_paths else old["paths"][0]
        if markdown_paths:
            old["link_target"] = record["link_target"] if record["path"] == old["path"] else old["link_target"]
        old["urls"] = sorted(old.get("urls", []) + record.get("urls", []), key=lambda x: x.get("link_key", ""))
        # Keep one canonical title/status while retaining any meaningful value.
        if old.get("title", "").startswith("202") and record.get("title"):
            old["title"] = record["title"]
            old["title_key"] = normalize_title(record["title"])
        if not old.get("status") and record.get("status"):
            old["status"] = record["status"]
        status_values = sorted({text(x) for x in (old.get("status_values", []) + [old.get("status"), record.get("status")]) if text(x)})
        old["status_values"] = status_values
        if len(status_values) > 1:
            old["representation_conflict"] = "companion files have different status values"
    return sorted(merged.values(), key=lambda x: (x["asset_type"], x["asset_id"], x["path"]))


def build_index(root: Path) -> dict[str, Any]:
    records = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() not in {".json", ".md", ".markdown", ".yaml", ".yml"}:
            continue
        try:
            raw_text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        try:
            if path.suffix.lower() == ".json":
                data: Any = json.loads(raw_text)
            elif path.suffix.lower() in {".yaml", ".yml"}:
                try:
                    import yaml  # type: ignore

                    data = yaml.safe_load(raw_text)
                except ImportError:
                    data = {}
            else:
                data = parse_frontmatter(raw_text)
        except (OSError, json.JSONDecodeError):
            continue
        record = asset_record(path, root, data, raw_text)
        if record:
            records.append(record)
    assets = merge_assets(records)
    by_stable_id: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for asset in assets:
        by_stable_id[(asset["asset_type"], asset["asset_id"])].append(asset)
    ambiguous_ids = [
        {
            "asset_type": key[0], "asset_id": key[1],
            "instances": [
                {"path": item["path"], "status": item.get("status"), "review_version": item.get("review_version")}
                for item in instances
            ],
        }
        for key, instances in sorted(by_stable_id.items()) if len(instances) > 1
    ]
    alias_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for asset in assets:
        # Hash-derived IDs are path fallbacks, not stable IDs and should not
        # participate in canonical alias selection.
        if asset["asset_id"] and not re.fullmatch(r"[0-9a-f]{16}", asset["asset_id"]):
            alias_groups[(asset["asset_type"], asset["asset_id"])].append(asset)
    alias_ambiguities = []
    for key, instances in sorted(alias_groups.items()):
        canonical = [item for item in instances if key[1] in item.get("aliases", [])]
        if len(canonical) != 1:
            alias_ambiguities.append({
                "asset_type": key[0],
                "asset_id": key[1],
                "canonical_alias_count": len(canonical),
                "instances": [
                    {
                        "path": item["path"],
                        "aliases": item.get("aliases", []),
                        "status": item.get("status"),
                        "review_version": item.get("review_version"),
                    }
                    for item in instances
                ],
            })
    lookups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for asset in assets:
        ref = {
            "asset_type": asset["asset_type"], "asset_id": asset["asset_id"],
            "title": asset["title"], "path": asset["path"], "link_target": asset["link_target"],
            "display_type": asset["display_type"], "display_type_label": asset["display_type_label"],
        }
        for key in asset["source_ids"]:
            lookups[f"source_id:{key}"].append(ref)
        for key in asset["file_ids"] + asset["candidate_file_ids"]:
            lookups[f"file_id:{key}"].append(ref)
        for key in asset["link_keys"]:
            lookups[f"link_key:{key}"].append(ref)
        if asset["title_key"]:
            lookups[f"title:{asset['title_key']}"] .append(ref)
        for alias in asset.get("aliases", []):
            alias_key = normalize_title(alias)
            if alias_key:
                lookups[f"title:{alias_key}"].append(ref)
    return {
        "schema_version": "1.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "asset_count": len(assets),
        "assets": assets,
        "ambiguous_stable_ids": ambiguous_ids,
        "ambiguity_count": len(ambiguous_ids),
        "alias_ambiguities": alias_ambiguities,
        "alias_ambiguity_count": len(alias_ambiguities),
        "lookups": {key: value for key, value in sorted(lookups.items())},
        "reuse_policy": {
            "index_only": True,
            "copy_existing_assets": False,
            "note": "匹配结果用于复用既有来源/交付包/知识卡；不复制正文、不自动建立正式链接。",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="建立本地 IVD 资产复用索引")
    ap.add_argument("root", type=Path, help="包含原始登记、交付包、知识卡的本地目录")
    ap.add_argument("output", type=Path, help="输出 asset-link-index.json")
    args = ap.parse_args()
    if not args.root.exists():
        raise SystemExit(f"索引根目录不存在: {args.root}")
    result = build_index(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "asset_count": result["asset_count"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
