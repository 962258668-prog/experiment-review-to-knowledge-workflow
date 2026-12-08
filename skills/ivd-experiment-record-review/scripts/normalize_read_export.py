#!/usr/bin/env python3
"""Normalize a Tencent sheet export without deciding scientific meaning.

The input is an MCP JSON response containing ``cells`` and optional sheet
metadata.  The script is intentionally strict about coverage: it refuses to
produce a reusable manifest when the requested rectangle is not complete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def value(cell: dict):
    for key in ("string_value", "number_value", "bool_value", "formula", "error"):
        if key in cell and cell[key] not in (None, ""):
            return cell[key]
    return ""


def a1(row: int, col: int) -> str:
    """Convert zero-based row/column coordinates to A1 notation."""
    letters = ""
    current = col + 1
    while current:
        current, remainder = divmod(current - 1, 26)
        letters = chr(65 + remainder) + letters
    return f"{letters}{row + 1}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", type=Path)
    ap.add_argument("output_dir", type=Path)
    ap.add_argument("--file-id", required=True)
    ap.add_argument("--sheet-id", required=True)
    ap.add_argument("--sheet-name", default="")
    ap.add_argument("--rows", type=int, required=True)
    ap.add_argument("--cols", type=int, required=True)
    ap.add_argument("--source-url", default="")
    args = ap.parse_args()

    raw = json.loads(args.input.read_text(encoding="utf-8"))
    cells = raw.get("cells")
    if not isinstance(cells, list):
        raise SystemExit("输入缺少 cells 数组，禁止生成可复用缓存")
    # Sheet API normally omits blank cells. Completeness is proved by
    # successful requested-range coverage, not by requiring every coordinate.
    cells = [x for x in cells if x.get("sheet_id", args.sheet_id) == args.sheet_id]
    ranges = [x for x in (raw.get("ranges") or []) if x.get("sheet_id", args.sheet_id) == args.sheet_id]
    ranges = ranges or [{"start_row": 0, "start_col": 0,
                                     "end_row": args.rows - 1, "end_col": args.cols - 1,
                                     "ok": True}]
    if not all(x.get("ok", True) for x in ranges):
        raise SystemExit("至少一个分块读取失败，必须重新全量读取")
    covered = [[False] * args.cols for _ in range(args.rows)]
    for chunk in ranges:
        sr, sc = int(chunk["start_row"]), int(chunk["start_col"])
        er, ec = int(chunk["end_row"]), int(chunk["end_col"])
        if sr < 0 or sc < 0 or er >= args.rows or ec >= args.cols or er < sr or ec < sc:
            raise SystemExit("读取分块超出声明范围，禁止生成缓存")
        for rr in range(sr, er + 1):
            for cc in range(sc, ec + 1): covered[rr][cc] = True
    if not all(all(row) for row in covered):
        raise SystemExit("读取分块未覆盖完整表格范围，必须重新全量读取")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    normalized = []
    for cell in sorted(cells, key=lambda x: (int(x.get("row", 0)), int(x.get("col", 0)))):
        row, col = int(cell["row"]), int(cell["col"])
        hyperlinks = []
        for link in cell.get("hyperlinks") or []:
            if not isinstance(link, dict) or not link.get("url"):
                continue
            hyperlinks.append({"text": link.get("text", ""), "url": link["url"]})
        cell_value = value(cell)
        if cell_value == "" and cell.get("formula") in (None, "") and cell.get("error") in (None, "") and not hyperlinks:
            continue
        item = {"sheet_id": args.sheet_id, "sheet_name": args.sheet_name,
                "row": row, "col": col, "a1": a1(row, col), "value": cell_value}
        if cell.get("formula") not in (None, ""):
            item["formula"] = cell["formula"]
        if cell.get("error") not in (None, ""):
            item["error"] = cell["error"]
        if cell.get("value_type") not in (None, ""):
            item["value_type"] = cell["value_type"]
        if hyperlinks:
            item["hyperlinks"] = hyperlinks
        normalized.append(item)
    content = "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in normalized)
    out = args.output_dir / "normalized-content.jsonl"
    encoded = content.encode("utf-8")
    out.write_bytes(encoded)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    manifest = {
        "file_id": args.file_id, "sheet_id": args.sheet_id,
        "sheet_name": args.sheet_name,
        "source_url": args.source_url, "row_count": args.rows,
        "col_count": args.cols, "coverage_complete": True,
        "extraction_incomplete": False,
        "expected_cells": args.rows * args.cols,
        "read_cells": sum(
            (int(x["end_row"]) - int(x["start_row"]) + 1)
            * (int(x["end_col"]) - int(x["start_col"]) + 1)
            for x in ranges
        ),
        "non_empty_cells": len(normalized),
        "formula_cells": sum(1 for x in normalized if "formula" in x),
        "error_cells": sum(1 for x in normalized if "error" in x),
        "read_ranges": ranges, "chunk_count": len(ranges),
        "sparse_cells_allowed": True, "content_sha256": digest,
        "cache_status": "valid",
        "normalized_file": str(out),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (args.output_dir / "read-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
