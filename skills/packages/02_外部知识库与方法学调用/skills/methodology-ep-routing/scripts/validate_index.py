#!/usr/bin/env python3
"""Check that the method-routing index covers and links into a local CLSI Vault."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

WIKI_LINK = re.compile(r"(?<!!)\[\[([^\]\n]+)\]\]")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
EP_OVERVIEW = re.compile(r"^EP\d{2}$")


def metadata_id(path: Path) -> str:
    text = path.read_text(encoding="utf-8-sig")
    front = re.match(r"(?s)^---\s*\n(.*?)\n---", text)
    if front:
        match = re.search(r"(?m)^id:\s*['\"]?([\w-]+)", front[1])
        if match:
            return match[1]
    return ""


def resolve_note(root: Path, target: str) -> Path | None:
    target = target.replace("\\", "/").strip()
    if not target or target.startswith("/") or re.match(r"^[A-Za-z][\w+.-]*:", target):
        return None
    candidate = (root / (target if Path(target).suffix else target + ".md")).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def headings_and_blocks(path: Path) -> tuple[set[str], set[str]]:
    text = path.read_text(encoding="utf-8-sig")
    headings: set[str] = set()
    block_ids: set[str] = set()
    fenced = False
    for line in text.splitlines():
        if re.match(r"^\s{0,3}(`{3,}|~{3,})", line):
            fenced = not fenced
            continue
        if fenced:
            continue
        heading = HEADING.match(line)
        if heading:
            headings.add(heading[1].strip())
        block = re.search(r"(?:^|\s)\^([\w-]+)\s*$", line)
        if block:
            block_ids.add("^" + block[1])
    return headings, block_ids


def validate(root: Path, index: Path) -> tuple[list[str], dict[str, int]]:
    root = root.resolve(strict=True)
    index = index.resolve(strict=True)
    errors: list[str] = []
    counts: Counter[str] = Counter()
    actual = {}
    for note in (root / "04_标准概览").glob("*/*.md"):
        identifier = metadata_id(note)
        match = re.match(r"^(EP\d{2})-OVERVIEW$", identifier)
        if match:
            actual[match[1]] = note.resolve()
    if len(actual) != 32:
        errors.append(f"Vault 概览数量为 {len(actual)}，预期 32。")

    texts = [(index, index.read_text(encoding="utf-8-sig"))]
    index_text = texts[0][1]
    evaluation = index.parent / "evaluation-set.md"
    if evaluation.is_file():
        texts.append((evaluation, evaluation.read_text(encoding="utf-8-sig")))
    destinations: dict[str, list[Path]] = defaultdict(list)
    for source, text in texts:
        for match in WIKI_LINK.finditer(text):
            destination = match[1].split("|", 1)[0]
            target, _, anchor = destination.partition("#")
            path = resolve_note(root, target)
            line = text.count("\n", 0, match.start()) + 1
            if path is None:
                errors.append(f"{source.name} 第 {line} 行找不到 Wiki 目标 {target!r}。")
                continue
            counts["local_links"] += 1
            if source == evaluation:
                counts["evaluation_links"] += 1
            if anchor:
                headings, block_ids = headings_and_blocks(path)
                if anchor not in headings and anchor not in block_ids:
                    errors.append(f"{source.name} 第 {line} 行锚点不存在 {target}#{anchor}。")
            if source == index:
                for standard in re.findall(r"(?<![A-Za-z])EP\d{2}(?!\d)", path.stem):
                    if standard in actual:
                        destinations[standard].append(path)

    for standard, overview in sorted(actual.items()):
        if overview not in destinations.get(standard, []):
            errors.append(f"索引没有指向 {standard} 概览页。")
        elif len(set(destinations[standard])) > 1:
            counts["standards_with_chapter_routes"] += 1
    covered = set(destinations) & set(actual)
    counts["standards_in_vault"] = len(actual)
    counts["standards_covered"] = len(covered)
    counts["index_links"] = len(WIKI_LINK.findall(index_text))
    return errors, dict(counts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path, help="正式 CLSI Obsidian Vault")
    parser.add_argument("--index", type=Path, help="默认使用脚本同级 references/task-index.md")
    args = parser.parse_args()
    index = args.index or Path(__file__).resolve().parents[1] / "references" / "task-index.md"
    try:
        errors, counts = validate(args.vault, index)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.error(str(exc))
    print("\n".join(f"{key}={value}" for key, value in counts.items()))
    if errors:
        print("\n".join(f"ERROR {error}" for error in errors), file=sys.stderr)
        return 1
    print("索引的标准概览入口及全部 Wiki 链接均可解析。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
