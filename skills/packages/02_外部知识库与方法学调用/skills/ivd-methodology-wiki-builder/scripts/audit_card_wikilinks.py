"""只读扫描知识卡的显式节号、附录及字母编号对象，输出缺少就地链接的候选。"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

from audit_standard_links import belongs_to_source, heading_matches, parse_link, unit_code
from validate_vault import (
    CHAPTER_TYPES, CODE_SPAN, COMMENT, MARKDOWN, WIKI, Vault,
    read_metadata, visible_lines, yaml,
)


SOURCE_HEADINGS = {"来源与原文定位", "继续阅读"}
HEADING = re.compile(r" {0,3}(#{1,6})\s+(.+?)\s*#*\s*")
SECTION_REFERENCE = re.compile(r"§\s*(?P<number>[1-9]\d*(?:\.\d+)+)")
APPENDIX_REFERENCE = re.compile(
    r"附录\s*(?P<appendix>[A-Z])(?:\s*(?:表|图|式)\s*(?P<object>[A-Z]?\d+))?", re.I
)
APPENDIX_OBJECT_REFERENCE = re.compile(
    r"(?<![A-Za-z0-9])(?:表|图|式)\s*(?P<object>[A-Z]\d+)(?![A-Za-z0-9])", re.I
)


def card_body_lines(path):
    text = path.read_text(encoding="utf-8-sig")
    # 保留行号，跳过多行 HTML 与 Obsidian 注释。
    text = COMMENT.sub(lambda match: "\n" * match.group(0).count("\n"), text)
    lines = text.splitlines()
    _, start = read_metadata(lines, lambda *_: None)
    excluded_level = None
    for line_number, text in visible_lines(lines, start):
        heading = HEADING.fullmatch(text)
        if heading:
            level = len(heading.group(1))
            if excluded_level is not None and level <= excluded_level:
                excluded_level = None
            if heading.group(2).split(" · ", 1)[0] in SOURCE_HEADINGS:
                excluded_level = level
            continue
        if excluded_level is None:
            yield line_number, text


def mentions_in(text):
    for match in SECTION_REFERENCE.finditer(text):
        number = match.group("number")
        yield "CH" + number.split(".")[0], number, match.group(0)
    for match in APPENDIX_REFERENCE.finditer(text):
        appendix = match.group("appendix").upper()
        object_number = match.group("object")
        yield "APP-" + appendix, object_number.upper() if object_number else None, match.group(0)
    for match in APPENDIX_OBJECT_REFERENCE.finditer(text):
        object_number = match.group("object").upper()
        yield "APP-" + object_number[0], object_number, match.group(0)


def build_report(vault, source_id, scope=None):
    source_key = source_id.casefold()
    units = defaultdict(list)
    for path, note in vault.notes.items():
        if belongs_to_source(note, source_key) and note.meta.get("note_type") in CHAPTER_TYPES:
            code = unit_code(note)
            if code:
                units[code].append(path)
    target_units = {path: code for code, paths in units.items() for path in paths}

    cards = []
    scanned_cards = 0
    for path, note in sorted(vault.notes.items(), key=lambda item: item[0].as_posix().casefold()):
        if note.meta.get("note_type") != "knowledge_card" or not belongs_to_source(note, source_key):
            continue
        if scope and not path.is_relative_to(scope):
            continue
        scanned_cards += 1
        line_links = defaultdict(list)
        for line_number, syntax, embed, raw in note.links:
            parsed = parse_link(vault, path, syntax, raw)
            if parsed:
                destination, anchor, valid = parsed
                target = target_units.get(destination)
                if target and valid and not embed:
                    line_links[line_number].append((target, anchor))

        references = []
        for line_number, text in card_body_lines(path):
            masked = MARKDOWN.sub(" ", WIKI.sub(" ", CODE_SPAN.sub("", text)))
            seen = set()
            for target, locator, mention in mentions_in(masked):
                if (target, locator) in seen:
                    continue
                seen.add((target, locator))
                linked = any(
                    unit == target and heading_matches(anchor, locator)
                    for unit, anchor in line_links[line_number]
                )
                if not linked:
                    references.append({
                        "line": line_number, "mention": mention, "target": target,
                        "locator": locator,
                        "status": "missing_wikilink" if target in units else "target_missing",
                    })
        if references:
            cards.append({
                "id": note.meta.get("id", path.stem),
                "path": path.relative_to(vault.root).as_posix(),
                "reference_count": len(references), "references": references,
            })
    return {
        "source_id": source_id, "scanned_cards": scanned_cards,
        "cards_with_unlinked_references": len(cards),
        "unlinked_reference_count": sum(card["reference_count"] for card in cards),
        "interpretation": "候选由智能体对照正文判断。扫描显式节号、附录及字母编号对象；普通数字表号、算法文字和跨来源引用另行核查并记录疑点。",
        "cards": cards,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--scope", type=Path, help="库内知识卡目录范围")
    args = parser.parse_args(argv)
    if yaml is None:
        parser.error("需要现有结构校验器使用的 PyYAML")
    root = args.vault.resolve()
    if not root.is_dir():
        parser.error("知识库目录不存在")
    scope = (root / args.scope).resolve() if args.scope else root
    if not scope.is_relative_to(root) or not scope.is_dir():
        parser.error("scope 必须是知识库内已存在的目录")
    vault = Vault(root, [])
    vault.index()
    report = build_report(vault, args.source_id, scope)
    if report["scanned_cards"] == 0:
        parser.error("指定 source-id 与 scope 内没有可扫描的知识卡，请核对来源元数据和范围")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
