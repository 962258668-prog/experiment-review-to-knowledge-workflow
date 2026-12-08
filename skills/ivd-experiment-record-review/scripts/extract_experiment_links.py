#!/usr/bin/env python3
"""Extract experiment-to-experiment links from Tencent sheet exports.

The Tencent sheet API may attach a hyperlink to a merged-cell owner instead of
the visible material row.  This script therefore resolves hyperlink labels back
to matching visible cell text before classifying the link as a purpose or
materials reference.  It only creates an extraction preview; it never writes
links into a package, card, index, or the online source document.
"""
from __future__ import annotations

import argparse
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
# Do not mistake decimal concentrations (3.3) or date-like values
# (2026.5.8) for numbered section headings.
HEADING_RE = re.compile(r"^\s*\d{1,2}\s*[.．、:：]\s*[^\d\s]")
SECTION_WORDS = {
    "purpose": ("实验目的", "试验目的", "背景和目的", "背景与目的", "目的"),
    "materials": ("实验材料", "试验材料", "材料表", "物料名称"),
}


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def cell_value(cell: dict[str, Any]) -> str:
    """Return the displayed value without treating an empty string as a number."""
    if cell.get("string_value") not in (None, ""):
        return _text(cell.get("string_value"))
    for key in ("number_value", "bool_value", "formula", "error"):
        value = cell.get(key)
        if value not in (None, ""):
            return _text(value)
    return ""


def load_export(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load a raw MCP JSON export or a normalized JSONL export."""
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".jsonl":
        cells = [json.loads(line) for line in text.splitlines() if line.strip()]
        return cells, {}
    payload = json.loads(text)
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)], {}
    if not isinstance(payload, dict):
        raise SystemExit("输入必须是 MCP JSON、JSON 数组或规范化 JSONL")
    cells = payload.get("cells")
    if not isinstance(cells, list):
        raise SystemExit("输入缺少 cells 数组，无法提取实验链接")
    metadata = payload.get("metadata")
    return [x for x in cells if isinstance(x, dict)], metadata if isinstance(metadata, dict) else {}


def normalize_title(value: str) -> str:
    value = re.sub(r"\s+", "", value or "").casefold()
    return re.sub(r"[。！？，、；：\-—_()（）\[\]{}<>《》\"'`]+", "", value)


def normalize_link(raw_url: str) -> dict[str, Any] | None:
    raw_url = html.unescape(raw_url or "").replace("\\&", "&").strip().rstrip("，。；：,.;)")
    parsed = urlsplit(raw_url)
    if parsed.scheme.lower() not in {"http", "https"} or parsed.netloc.lower() != "docs.qq.com":
        return None
    path = [unquote(x) for x in parsed.path.split("/") if x]
    if len(path) < 2:
        return None
    doc_type, candidate_file_id = path[0], path[1]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", candidate_file_id):
        return None
    query = parse_qs(parsed.query, keep_blank_values=True)
    tab = query.get("tab", [None])[0]
    canonical = f"https://docs.qq.com/{doc_type}/{candidate_file_id}"
    key = f"{doc_type}:{candidate_file_id}:{tab or ''}"
    return {
        "raw_url": raw_url,
        "canonical_url": canonical,
        "doc_type": doc_type,
        "candidate_file_id": candidate_file_id,
        "tab": tab,
        "link_key": key,
    }


def col_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        name = chr(65 + rem) + name
    return name


def cell_ref(cell: dict[str, Any]) -> str:
    try:
        return f"{col_name(int(cell.get('col', 0)))}{int(cell.get('row', 0)) + 1}"
    except (TypeError, ValueError):
        return ""


def row_values(cells: Iterable[dict[str, Any]]) -> dict[int, list[str]]:
    result: dict[int, list[str]] = defaultdict(list)
    for cell in cells:
        try:
            row = int(cell.get("row", 0))
        except (TypeError, ValueError):
            continue
        value = cell_value(cell).strip()
        if value:
            result[row].append(value)
    return result


def locate_sections(cells: list[dict[str, Any]]) -> dict[str, tuple[int, int | None, str]]:
    """Return section start/end rows and the evidence used for classification."""
    rows = row_values(cells)
    section_rows: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for row, values in rows.items():
        joined = " ".join(values)
        for section, words in SECTION_WORDS.items():
            for word in words:
                if word in joined:
                    section_rows[section].append((row, word))
                    break
    starts: list[tuple[int, str, str]] = []
    for section, matches in section_rows.items():
        row, evidence = min(matches)
        starts.append((row, section, evidence))
    starts.sort()
    sections: dict[str, tuple[int, int | None, str]] = {}
    for index, (start, section, evidence) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else None
        sections[section] = (start, end, evidence)
    # A heading such as “6.实验设计” closes the material section even if the
    # purpose/material labels were found in a merged header in an unexpected row.
    major_rows = sorted(row for row, values in rows.items() if any(HEADING_RE.match(v) for v in values))
    for section, (start, end, evidence) in list(sections.items()):
        next_major = next((row for row in major_rows if row > start), None)
        if next_major is not None and (end is None or next_major < end):
            sections[section] = (start, next_major, evidence)
    return sections


def in_section(row: int, sections: dict[str, tuple[int, int | None, str]]) -> tuple[str, str]:
    for section in ("purpose", "materials"):
        bounds = sections.get(section)
        if not bounds:
            continue
        start, end, evidence = bounds
        if row >= start and (end is None or row < end):
            return section, evidence
    return "other", ""


def visible_locations(cells: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    locations: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for cell in cells:
        value = cell_value(cell).strip()
        if not value or value in {"\\", "/"}:
            continue
        locations[normalize_title(value)].append(cell)
    return locations


def iter_links(cell: dict[str, Any]) -> Iterable[tuple[str, str, str]]:
    """Yield URL, label, and extraction method for one cell."""
    hyperlinks = cell.get("hyperlinks") or []
    if isinstance(hyperlinks, dict):
        hyperlinks = [hyperlinks]
    for item in hyperlinks:
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        if url:
            yield _text(url), _text(item.get("text")), "hyperlink"
    for url in URL_RE.findall(cell_value(cell)):
        yield url, cell_value(cell), "embedded_text"


def extract(cells: list[dict[str, Any]], metadata: dict[str, Any], source_url: str | None,
            source_file_id: str | None) -> dict[str, Any]:
    sections = locate_sections(cells)
    locations = visible_locations(cells)
    grouped: dict[str, dict[str, Any]] = {}
    occurrence_count = 0
    for cell in cells:
        for raw_url, label, method in iter_links(cell):
            normalized = normalize_link(raw_url)
            if not normalized:
                continue
            occurrence_count += 1
            # Hyperlinks on merged cells are often reported at the owner cell.
            # Resolve by label to the visible material/purpose cell when possible.
            matched = locations.get(normalize_title(label), []) if label.strip() else []
            targets = matched or [cell]
            for target in targets:
                row = int(target.get("row", 0))
                section, section_evidence = in_section(row, sections)
                item = grouped.setdefault(normalized["link_key"], {
                    **normalized,
                    "link_texts": [],
                    "contexts": [],
                    "extraction_methods": [],
                    "occurrences": [],
                    "self_reference": False,
                })
                if label and label not in item["link_texts"]:
                    item["link_texts"].append(label)
                if section not in item["contexts"]:
                    item["contexts"].append(section)
                if method not in item["extraction_methods"]:
                    item["extraction_methods"].append(method)
                occurrence = {
                    "sheet_id": target.get("sheet_id") or cell.get("sheet_id"),
                    "row": row,
                    "col": int(target.get("col", 0)),
                    "cell": cell_ref(target),
                    "section": section,
                    "section_evidence": section_evidence,
                    "source_cell": cell_ref(cell),
                    "link_text": label,
                    "raw_url": normalized["raw_url"],
                    "resolution": "matched_visible_text" if matched else "hyperlink_cell",
                }
                # Do not emit the same merged-cell duplicate twice.
                if occurrence not in item["occurrences"]:
                    item["occurrences"].append(occurrence)

    source_ids = {str(source_file_id)} if source_file_id else set()
    source_candidates = set()
    if source_url:
        source = normalize_link(source_url)
        if source:
            source_candidates.add(source["candidate_file_id"])
    for item in grouped.values():
        item["self_reference"] = item["candidate_file_id"] in source_ids or item["candidate_file_id"] in source_candidates
        # Stable ordering makes output suitable for hashing and review diffs.
        item["contexts"] = sorted(item["contexts"])
        item["extraction_methods"] = sorted(item["extraction_methods"])
        item["occurrences"].sort(key=lambda x: (x["row"], x["col"], x["cell"]))

    source = {
        "source_url": source_url or metadata.get("source_url"),
        "verified_file_id": source_file_id or metadata.get("file_id") or metadata.get("verified_file_id"),
        "title": metadata.get("title"),
        "file_type": metadata.get("file_type") or metadata.get("type"),
        "last_modify_time": metadata.get("last_modify_time"),
    }
    links = sorted(grouped.values(), key=lambda x: x["link_key"])
    summary = {
        "occurrence_count": occurrence_count,
        "unique_link_count": len(links),
        "purpose_link_count": sum("purpose" in x["contexts"] for x in links),
        "materials_link_count": sum("materials" in x["contexts"] for x in links),
        "other_link_count": sum("other" in x["contexts"] for x in links),
        "self_reference_count": sum(bool(x["self_reference"]) for x in links),
        "unresolved_context_count": sum(any(o["section"] == "other" for o in x["occurrences"]) for x in links),
    }
    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "sections": {
            key: {"start_row": value[0], "end_row": value[1], "evidence": value[2]}
            for key, value in sections.items()
        },
        "links": links,
        "summary": summary,
        "write_policy": {
            "preview_only": True,
            "confirmed": False,
            "write_allowed": False,
            "note": "关联关系须经用户确认后，才可写入交付包、知识卡和索引。",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="提取实验目的和材料表中的腾讯文档实验链接")
    ap.add_argument("input", type=Path, help="MCP mcp-export.json 或 normalized-content.jsonl")
    ap.add_argument("output", type=Path, help="输出 link-extraction-preview.json")
    ap.add_argument("--source-url", default=None, help="当前实验来源 URL")
    ap.add_argument("--source-file-id", default=None, help="当前实验已核验 file_id")
    args = ap.parse_args()
    cells, metadata = load_export(args.input)
    result = extract(cells, metadata, args.source_url, args.source_file_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "summary": result["summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
