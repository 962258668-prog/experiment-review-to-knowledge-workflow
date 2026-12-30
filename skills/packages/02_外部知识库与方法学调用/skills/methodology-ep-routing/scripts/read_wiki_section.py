#!/usr/bin/env python3
"""Print one bounded Markdown section from the local methodology Wiki."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys


HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def find_section(lines: list[str], requested: str) -> tuple[int, int, str] | None:
    headings: list[tuple[int, int, str]] = []
    fenced = False
    for line_number, line in enumerate(lines):
        if re.match(r"^\s{0,3}(`{3,}|~{3,})", line):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = HEADING.match(line)
        if match:
            headings.append((line_number, len(match.group(1)), match.group(2).strip()))

    for position, (start, level, title) in enumerate(headings):
        if requested.casefold() not in title.casefold():
            continue
        end = len(lines)
        for next_start, next_level, _ in headings[position + 1 :]:
            if next_level <= level:
                end = next_start
                break
        return start, end, title
    return None


def find_overview(root: Path, standard: str) -> Path | None:
    expected = standard.upper().removesuffix("-R")
    for note in (root / "04_标准概览").glob("*/*.md"):
        text = note.read_text(encoding="utf-8-sig")
        front = re.match(r"(?s)^---\s*\n(.*?)\n---", text)
        if not front:
            continue
        match = re.search(r"(?m)^standard:\s*[\"']?([^\s\"']+)", front.group(1))
        if match and match.group(1).upper() == expected:
            return note
    return None


def find_chapter(root: Path, standard: str, chapter: str) -> Path | None:
    prefix = standard.upper().removesuffix("-R")
    folders = [
        folder
        for folder in (root / "01_标准学习笔记").glob(f"{prefix} *")
        if folder.is_dir()
    ]
    matches = [
        note
        for folder in folders
        for note in folder.glob("*.md")
        if chapter.casefold() in note.stem.casefold()
    ]
    return matches[0] if len(matches) == 1 else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", required=True, type=Path, help="CLSI Wiki root")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--file", help="Vault-relative Markdown path")
    target.add_argument("--standard", help="Standard ID whose overview should be read")
    parser.add_argument("--chapter", help="Unique chapter title fragment when using --standard")
    parser.add_argument("--section", help="Distinctive text from a Markdown heading")
    parser.add_argument("--max-chars", type=int, default=6000, help="Output cap, from 1 to 15000 characters")
    args = parser.parse_args()

    if not 1 <= args.max_chars <= 15000:
        parser.error("--max-chars must be between 1 and 15000")

    try:
        root = args.vault.resolve(strict=True)
        if args.standard:
            source = (
                find_chapter(root, args.standard, args.chapter)
                if args.chapter
                else find_overview(root, args.standard)
            )
            if source is None:
                parser.error(f"No unique Wiki note found for {args.standard} {args.chapter or 'overview'}")
            source = source.resolve(strict=True)
            relative_file = source.relative_to(root).as_posix()
        else:
            source = (root / args.file).resolve(strict=True)
            relative_file = args.file
        if not source.is_relative_to(root) or not source.is_file() or source.suffix.lower() != ".md":
            parser.error("--file must identify a Markdown note inside the Vault")
        lines = source.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))

    if args.section:
        match = find_section(lines, args.section)
        if match is None:
            print(f"No heading contains {args.section!r} in {relative_file}.", file=sys.stderr)
            return 1
        start, end, title = match
        section = "\n".join(lines[start:end]).strip()
        header = f"SOURCE: {relative_file}:{start + 1} | SECTION: {title}\n"
    else:
        if args.file or args.chapter:
            parser.error("--section is required when reading a file or chapter")
        section = "\n".join(lines).strip()
        header = f"SOURCE: {relative_file} | OVERVIEW\n"
    remaining = max(0, args.max_chars - len(header))
    body = section[:remaining]
    truncated = len(section) > remaining
    print(header + body)
    if truncated:
        print("\n[Section output truncated at the configured character cap. Read a narrower subsection if needed.]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
