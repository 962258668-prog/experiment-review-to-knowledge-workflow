"""只读盘点同一来源的章节、附录和跨单元链接候选。"""
import argparse
from collections import defaultdict
from pathlib import Path
import json
import re
from urllib.parse import unquote, urlsplit

from validate_vault import (
    CHAPTER_TYPES, CODE_SPAN, COMMENT, HEADING, MARKDOWN, WIKI,
    Vault, heading_key, read_metadata, visible_lines, yaml,
)

UNIT = re.compile(r"(?:CH[1-9]\d*|APP-[A-Z]+)")
MENTION = re.compile(
    r"第\s*(?P<cn>\d+)\s*章|\bchapters?\s+(?P<en>\d+)\b"
    r"|(?:附录\s*|\bappendix\s+)(?P<app>[A-Z])(?![A-Z0-9])"
    r"|(?:§\s*|\bsubchapters?\s+|\bsections?\s+)(?P<sec>\d+(?:\.\d+)+|[A-Z]\d+(?:\.\d+)*)(?![A-Z0-9]|\.\d)"
    r"|(?:(?:图|表|式)\s*[（(]?\s*|\b(?:figure|table|equation)s?\s+\[?)(?P<obj>[A-Z]\d+)(?![A-Z0-9])",
    re.IGNORECASE,
)
APP_LIST = re.compile(
    r"(?:附录\s*|\bappendices\s+)([A-Z](?:\s*(?:[、,，]|和|及|与|\band\b)\s*[A-Z]){1,25})(?![A-Z0-9])",
    re.IGNORECASE,
)
ANCHOR_NUMBER = re.compile(r"(?<![\dA-Z.])(?:[A-Z]\d+(?:\.\d+)*|\d+(?:\.\d+)+)(?![\d.])", re.IGNORECASE)

def unit_code(note):
    if note.meta.get("note_type") not in CHAPTER_TYPES:
        return None
    value = str(note.meta.get("chapter", "")).strip()
    if re.fullmatch(r"[1-9]\d*", value):
        return "CH" + value
    if re.fullmatch(r"[A-Z]+", value):
        return "APP-" + value
    return None

def mention_unit(match):
    kind, value = match.lastgroup, match.group(match.lastgroup).upper()
    if kind in {"cn", "en"}:
        return "CH" + str(int(value)), None
    if kind == "app":
        return "APP-" + value, None
    if value[0].isdigit():
        return "CH" + str(int(value.split(".")[0])), value
    return "APP-" + value[0], value

def textual_mentions(text):
    for match in MENTION.finditer(text):
        target, locator = mention_unit(match)
        yield target, locator, match[0]
    for match in APP_LIST.finditer(text):
        # 连词只作为分隔符，按列表项保留原文的显示方式。
        letters = re.split(r"\s*(?:[、,，]|和|及|与|\band\b)\s*", match[1], flags=re.IGNORECASE)
        for value in letters:
            yield "APP-" + value.upper(), None, match[0]


def text_lines(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    _, start = read_metadata(lines, lambda *_: None)
    visible = list(visible_lines(lines, start))
    body = COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m[0]),
                       "\n".join(line for _, line in visible))
    for (line_no, _), text in zip(visible, body.split("\n")):
        yield line_no, text

def parse_link(vault, path, syntax, raw):
    if syntax == "wiki":
        target, _, anchor = raw.partition("#")
    else:
        try:
            url = urlsplit(raw)
        except ValueError:
            return None
        if url.scheme or url.netloc:
            return None
        target, anchor = url.path, url.fragment
    targets = vault.resolve(path, unquote(target).strip().replace("\\", "/"), syntax)
    if len(targets) != 1:
        return None
    dest, = targets
    if dest not in vault.notes:
        return None
    note = vault.notes[dest]
    if not anchor:
        return dest, "", True
    key = heading_key(anchor)
    if anchor.startswith("^"):
        valid = anchor[1:] in note.blocks
    else:
        valid = key in note.headings or (syntax == "md" and key in note.slugs)
    return dest, unquote(anchor), valid

def heading_matches(anchor, locator):
    return locator is None or locator.upper() in {x.upper() for x in ANCHOR_NUMBER.findall(anchor)}

def belongs_to_source(note, source_key):
    source_ids = note.meta.get("source_ids")
    return isinstance(source_ids, list) and source_key in {str(i).casefold() for i in source_ids}


def build_report(vault, source_id, expected, required_notes=()):
    source_key = source_id.casefold()
    units = defaultdict(list)
    invalid_metadata = []
    for path, note in vault.notes.items():
        if not belongs_to_source(note, source_key):
            continue
        if note.meta.get("note_type") in CHAPTER_TYPES:
            code = unit_code(note)
            if code:
                units[code].append(path)
            else:
                invalid_metadata.append(path.relative_to(vault.root).as_posix())
    unique = {paths[0]: key for key, paths in units.items() if len(paths) == 1}
    existing, candidates = [], []
    for path, origin in unique.items():
        note = vault.notes[path]
        lines = []
        source_headings = {}
        heading = ""
        for lineno, text in text_lines(path):
            found = HEADING.fullmatch(text)
            if found:
                heading = found[1]
            else:
                lines.append((lineno, heading, text))
            source_headings[lineno] = heading
        by_line = defaultdict(list)
        by_section = defaultdict(list)
        for lineno, syntax, embed, raw in note.links:
            found = parse_link(vault, path, syntax, raw)
            if not found:
                continue
            dest, anchor, valid = found
            if dest not in unique or dest == path:
                continue
            source_heading = source_headings.get(lineno, "")
            record = {"from": origin, "to": unique[dest], "line": lineno, "section": source_heading,
                      "anchor": anchor, "anchor_valid": valid, "embed": embed}
            existing.append(record)
            if valid and not embed:
                by_line[lineno].append(record)
                by_section[source_heading].append(record)
        for lineno, heading, text in lines:
            masked = CODE_SPAN.sub("", text)
            masked = WIKI.sub(" ", masked)
            masked = MARKDOWN.sub(" ", masked)
            seen = set()
            for target, locator, mention in textual_mentions(masked):
                if target == origin or (target, locator) in seen:
                    continue
                seen.add((target, locator))
                target_paths = units.get(target, [])
                if target not in expected and not target_paths:
                    status = "outside_expected_scope"
                elif not target_paths:
                    status = "target_pending"
                elif len(target_paths) > 1:
                    status = "target_ambiguous"
                elif any(link["to"] == target and heading_matches(link["anchor"], locator)
                         for link in by_line[lineno]):
                    continue
                elif any(link["to"] == target and heading_matches(link["anchor"], locator)
                         for link in by_section[heading]):
                    status = "covered_in_section"
                else:
                    status = "review_candidate"
                candidates.append({"from": origin, "to": target, "locator_hint": locator,
                                   "line": lineno, "heading": heading,
                                   "mention": mention, "status": status})
    inventory = {key: [p.relative_to(vault.root).as_posix() for p in units[key]]
                 for key in sorted(units)}
    missing = sorted(set(expected) - units.keys())
    unexpected = sorted(units.keys() - set(expected))
    duplicates = sorted(key for key, paths in units.items() if len(paths) > 1)
    inventory_matches = bool(units) and not (missing or unexpected or duplicates or invalid_metadata)
    supplements = {}
    for ident in required_notes:
        paths = sorted(vault.ids.get(ident.casefold(), ()))
        approved_source = len(paths) == 1 and belongs_to_source(vault.notes[paths[0]], source_key)
        supplements[ident] = {"found": approved_source,
                              "paths": [p.relative_to(vault.root).as_posix() for p in paths]}
    full_inventory_matches = inventory_matches and all(x["found"] for x in supplements.values())
    return {"source_id": source_id, "expected_units": expected, "units": inventory,
            "missing_units": missing, "unexpected_units": unexpected,
            "ambiguous_units": duplicates, "invalid_unit_notes": invalid_metadata,
            "unit_inventory_matches": inventory_matches,
            "required_notes": supplements, "full_inventory_matches": full_inventory_matches,
            "existing_cross_unit_links": existing, "textual_candidates": candidates}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path, help="知识库或合并核验副本根目录")
    parser.add_argument("--source-id", required=True, help="来源登记的稳定 ID")
    parser.add_argument("--expected", required=True, help="按原文列出章节和附录，例如 CH1,CH2,APP-A")
    parser.add_argument("--required-note", action="append", default=[],
                        help="按范围需要核对的无编号补充页稳定 ID，可重复")
    parser.add_argument("--complete", action="store_true", help="用于文件级收尾，单元清单不匹配时退出 1")
    args = parser.parse_args(argv)
    if yaml is None:
        parser.error("需要现有结构校验器使用的 PyYAML")
    root = args.vault.resolve()
    if not root.is_dir():
        parser.error("知识库根目录不存在")
    expected = [x.strip().upper() for x in args.expected.split(",")]
    if any(not UNIT.fullmatch(x) for x in expected) or len(expected) != len(set(expected)):
        parser.error("单元清单须使用不重复的 CH1、APP-A 等编号")
    required = [value.strip() for value in args.required_note]
    if any(not value for value in required) or len(required) != len({value.casefold() for value in required}):
        parser.error("补充页 ID 须为非空且唯一")
    vault = Vault(root, [])
    vault.index()
    report = build_report(vault, args.source_id, expected, required)
    if not report["units"] and not report["invalid_unit_notes"]:
        parser.error("指定来源范围内没有找到章节或附录学习页")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if args.complete and not report["full_inventory_matches"] else 0

if __name__ == "__main__":
    raise SystemExit(main())
