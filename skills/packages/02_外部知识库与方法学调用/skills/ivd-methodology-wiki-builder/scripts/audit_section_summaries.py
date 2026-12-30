#!/usr/bin/env python3
"""Audit summary headings and non-empty bodies against a reviewed ledger."""

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_TITLE = "内容总结与相关知识"
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
WIKI_LINK_RE = re.compile(r"!?\[\[.*?\]\]")
MARKDOWN_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->")
MARKDOWN_MARKUP_RE = re.compile(r"[`*_~>|]|\u00a0")


def readable_text(lines):
    text = "\n".join(lines)
    text = HTML_COMMENT_RE.sub("", text)
    text = WIKI_LINK_RE.sub("", text)
    text = MARKDOWN_LINK_RE.sub(r"\1", text)
    text = MARKDOWN_MARKUP_RE.sub("", text)
    text = re.sub(r"^\s*[-+]\s*$|^\s*\d+[.)、]\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-=]{3,}\s*$", "", text, flags=re.MULTILINE)
    return re.sub(r"\s+", "", text)


def load_ledger(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取 JSON 核验账：{error}") from error
    if not isinstance(data, list) or not data:
        raise ValueError("核验账必须是非空数组")
    return data


def audit(vault, ledger, title, expected_count):
    issues = []
    checks = []
    seen = set()
    if expected_count is not None and expected_count != len(ledger):
        issues.append({"code": "count-mismatch", "expected": expected_count, "actual": len(ledger)})

    for index, item in enumerate(ledger, start=1):
        if not isinstance(item, dict):
            issues.append({"code": "row-invalid", "row": index, "message": "账目必须是对象"})
            continue
        relative = item.get("path")
        line_number = item.get("formal_summary_line")
        unit_line = item.get("formal_unit_line")
        level = item.get("summary_level")
        label = item.get("section", f"row {index}")
        if not isinstance(relative, str) or not relative.strip():
            issues.append({"code": "path-invalid", "row": index, "section": label})
            continue
        if not isinstance(line_number, int) or line_number < 1 or not isinstance(level, int) or not 2 <= level <= 6:
            issues.append({"code": "location-invalid", "row": index, "path": relative, "section": label})
            continue
        key = (relative.replace("\\", "/"), str(label), level)
        if key in seen:
            issues.append({"code": "duplicate-entry", "row": index, "path": relative, "section": label})
            continue
        seen.add(key)

        note_path = (vault / relative).resolve()
        try:
            note_path.relative_to(vault.resolve())
        except ValueError:
            issues.append({"code": "path-outside-vault", "row": index, "path": relative, "section": label})
            continue
        try:
            lines = note_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as error:
            issues.append({"code": "note-unreadable", "row": index, "path": relative, "section": label, "message": str(error)})
            continue
        section_prefix = str(label).split(" p.", 1)[0].rstrip()
        unit_level = level - 1
        if unit_line == 0 or str(label).find("/") >= 0:
            unit_heading_line = 0
            candidates = [offset for offset, text in enumerate(lines)
                          if (match := HEADING_RE.match(text)) and len(match.group(1)) == 1]
            if candidates:
                unit_heading_line = candidates[0]
        else:
            unit_heading_line = None
            for offset, text in enumerate(lines):
                match = HEADING_RE.match(text)
                if match and len(match.group(1)) == unit_level and match.group(2).strip().startswith(section_prefix):
                    unit_heading_line = offset
                    break
        summary_heading_line = None
        if unit_heading_line is not None:
            unit_end = len(lines)
            for offset in range(unit_heading_line + 1, len(lines)):
                next_heading = HEADING_RE.match(lines[offset])
                if next_heading and len(next_heading.group(1)) <= unit_level:
                    unit_end = offset
                    break
            for offset in range(unit_heading_line + 1, unit_end):
                candidate = HEADING_RE.match(lines[offset])
                if candidate and len(candidate.group(1)) == level and candidate.group(2).strip() == title:
                    summary_heading_line = offset
                    break
        elif level == 2:
            matches = [offset for offset, text in enumerate(lines)
                       if (candidate := HEADING_RE.match(text)) and len(candidate.group(1)) == level and candidate.group(2).strip() == title]
            summary_heading_line = matches[-1] if matches else None
        elif isinstance(unit_line, int) and 1 <= unit_line <= len(lines):
            unit_start = unit_line - 1
            unit_end = len(lines)
            for offset in range(unit_start + 1, len(lines)):
                next_heading = HEADING_RE.match(lines[offset])
                if next_heading and len(next_heading.group(1)) <= unit_level:
                    unit_end = offset
                    break
            for offset in range(unit_start, unit_end):
                candidate = HEADING_RE.match(lines[offset])
                if candidate and len(candidate.group(1)) == level and candidate.group(2).strip() == title:
                    summary_heading_line = offset
                    break
            if summary_heading_line is None:
                issues.append({"code": "summary-heading", "row": index, "path": relative, "section": label,
                               "expected_title": title, "expected_level": level, "unit_line": unit_line})
                continue
        else:
            issues.append({"code": "unit-heading", "row": index, "path": relative, "section": label,
                           "expected_prefix": section_prefix, "expected_level": unit_level})
            continue
        if summary_heading_line is None:
            issues.append({"code": "summary-heading", "row": index, "path": relative, "section": label,
                           "expected_title": title, "expected_level": level})
            continue

        end = len(lines)
        for offset in range(summary_heading_line + 1, len(lines)):
            next_heading = HEADING_RE.match(lines[offset])
            if next_heading and len(next_heading.group(1)) <= level:
                end = offset
                break
        body = lines[summary_heading_line + 1:end]
        if not readable_text(body):
            issues.append({"code": "summary-empty", "row": index, "path": relative, "line": line_number, "section": label})
            continue
        checks.append({"row": index, "path": relative, "section": label, "recorded_summary_line": line_number,
                        "actual_heading_line": summary_heading_line + 1, "level": level, "status": "passed"})

    return {"ledger_rows": len(ledger), "checked": len(checks), "issues": issues, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description="对照已审核的小节总结账，检查账目文件、行号、标题和非空正文。")
    parser.add_argument("vault", type=Path, help="Obsidian 知识库根目录")
    parser.add_argument("--ledger", required=True, type=Path, help="独立盘点的小节总结 JSON 核验账")
    parser.add_argument("--title", default=DEFAULT_TITLE, help=f"固定模块标题，默认 {DEFAULT_TITLE}")
    parser.add_argument("--expected-count", type=int, help="已独立核对的应核账目数")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    args = parser.parse_args()
    if not args.vault.is_dir():
        parser.error(f"知识库目录不存在：{args.vault}")
    try:
        ledger = load_ledger(args.ledger)
    except ValueError as error:
        parser.error(str(error))
    result = audit(args.vault.resolve(), ledger, args.title, args.expected_count)
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"账目 {result['ledger_rows']} 条，核对 {result['checked']} 条，问题 {len(result['issues'])} 条")
        for issue in result["issues"]:
            print(json.dumps(issue, ensure_ascii=False))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    sys.exit(main())
