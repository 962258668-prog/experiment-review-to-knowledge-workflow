"""只读核查 Obsidian 知识库中的元数据、链接和章节回链。"""

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

try:
    import yaml
except ImportError:
    yaml = None


TICK = chr(96)
FENCE = re.compile(r"^ {0,3}([" + TICK + r"~]{3,})(.*)$")
COMMENT = re.compile(r"<!--.*?(?:-->|\Z)|%%.*?(?:%%|\Z)", re.S)
CODE_SPAN = re.compile(r"(?<!" + TICK + r")(" + TICK + r"+)(?!"
                       + TICK + r").*?(?<!"+TICK+r")\1(?!"+TICK+r")")
WIKI = re.compile(r"(?<!\\)(!?)\[\[([^\]\n]+)\]\]")
MARKDOWN = re.compile(
    r"(?<!\\)(!?)\[(?:\\.|[^\[\]\n])*\]\("
    r"\s*(<[^>\n]+>|(?:\\.|[^()\s]+|\([^()\n]*\))+)"
    r"(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'))?\s*\)"
)
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)(?:\s+#+)?\s*$")
BLOCK = re.compile(r"(?:^|\s)\^([a-zA-Z0-9-]+)\s*$")
CHAPTER_TYPES = {"chapter_learning_note", "chapter", "appendix_learning_note", "appendix"}
CARD_FIELDS = ("id", "title", "card_type", "source_ids", "source_locator")
CARD_TYPES = {"concept", "design", "implementation", "analysis", "formula", "case"}
TAG_NOTE_TYPES = CHAPTER_TYPES | {"knowledge_card"}
TAG = re.compile(r"[\w-]+(?:/[\w-]+)*")
GLOSSARY_PATH = Path("05_术语与审核", "术语表.md")
TAG_COLUMNS = {"规范化标签", "规范标签", "标签"}
TABLE_DIVIDER = re.compile(r":?-{3,}:?")
LINK_SEPARATOR = re.compile(r"\s*(?:[·、，,；;／/]\s*)?")
LEGACY_CARD_ROW = re.compile(r"^\s*知识卡\s+(?:\[\[|\[)")
LIST_ITEM = re.compile(r"^ {0,3}[-+*] +(.+?)\s*$")
CARD_NAV_LABEL = "**知识卡**"


@dataclass
class Issue:
    code: str
    path: str
    line: int
    message: str


@dataclass
class Note:
    meta: dict = field(default_factory=dict)
    headings: set = field(default_factory=set)
    slugs: set = field(default_factory=set)
    blocks: set = field(default_factory=set)
    links: list = field(default_factory=list)
    reading_lines: list = field(default_factory=list)
    grouped_navigation_lines: list = field(default_factory=list)


def remove_markup(title):
    return re.sub(r"[`*_~]", "", title)


def heading_key(title):
    return " ".join(unquote(title).split()).casefold()


def heading_slug(title):
    cleaned = remove_markup(title).casefold()
    return re.sub(r"[^\w -]", "", cleaned).replace(" ", "-")


def local_files(root):
    for folder, dirs, names in os.walk(root):
        parent = Path(folder)
        dirs[:] = [n for n in dirs if not n.startswith(".")
                   and not (parent / n).is_symlink()
                   and not getattr(parent / n, "is_junction", lambda: False)()]
        for name in names:
            path = parent / name
            if not name.startswith(".") and not path.is_symlink():
                yield path


def read_metadata(lines, add):
    if not lines or lines[0].strip() != "---":
        return {}, 0
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() in {"---", "..."}), None)
    if end is None:
        add("yaml", 1, "YAML 区缺少结束标记")
        return {}, len(lines)
    raw = "\n".join(lines[1:end])
    try:
        node = yaml.compose(raw, Loader=yaml.SafeLoader)
        if isinstance(node, yaml.MappingNode):
            seen = set()
            for key, _ in node.value:
                if not isinstance(key, yaml.ScalarNode) or key.tag != "tag:yaml.org,2002:str":
                    add("yaml-key", key.start_mark.line + 2, "YAML 字段名须为字符串")
                elif key.value in seen:
                    add("yaml-key", key.start_mark.line + 2, f"重复的 YAML 字段 {key.value}")
                else:
                    seen.add(key.value)
        meta = yaml.safe_load(raw)
    except (yaml.YAMLError, RecursionError) as error:
        mark = getattr(error, "problem_mark", None)
        problem = getattr(error, "problem", None) or "无法解析 YAML"
        add("yaml", mark.line + 2 if mark else 1, problem)
        return {}, end + 1
    if not isinstance(meta, dict) and meta is not None:
        add("yaml", 1, "YAML 区须为字段映射")
        return {}, end + 1
    return meta or {}, end + 1


def valid_tag(tag):
    return isinstance(tag, str) and TAG.fullmatch(tag) is not None and not tag.isdigit()


def tag_issues(meta):
    if "tags" not in meta:
        yield "tag-missing", "缺少必填字段 tags"
        return
    tags = meta["tags"]
    if not isinstance(tags, list) or not tags:
        yield "tag-list", "tags 应为非空字符串列表"
        return
    seen = set()
    for position, tag in enumerate(tags, 1):
        if not valid_tag(tag):
            yield "tag-format", f"tags 第 {position} 项格式无效：{tag!r}"
            continue
        key = tag.casefold()
        if key in seen:
            yield "tag-duplicate", f"tags 中有重复标签：{tag}"
        seen.add(key)


def visible_lines(lines, start):
    fence = None
    for lineno, line in enumerate(lines[start:], start + 1):
        match = FENCE.fullmatch(line)
        if match:
            marker, tail = match.groups()
            if fence is None and len(set(marker)) == 1:
                fence = marker
                continue
            if fence and marker[0] == fence[0] and len(marker) >= len(fence) and not tail.strip():
                fence = None
                continue
        if fence is None:
            yield lineno, line


def glossary_tags(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    body = COMMENT.sub("", "\n".join(line for _, line in visible_lines(lines, 0)))
    tags = set()
    column = None
    header = []
    for line in body.splitlines():
        line = line.strip()
        if "|" not in line:
            column = None
            header = []
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip("|"))]
        if len(cells) == len(header) and all(TABLE_DIVIDER.fullmatch(cell) for cell in cells):
            column = next((i for i, cell in enumerate(header) if cell in TAG_COLUMNS), None)
        elif column is not None and len(cells) == len(header):
            tag = cells[column]
            if valid_tag(tag):
                tags.add(tag)
        else:
            column = None
        header = cells
    if not tags:
        raise ValueError(f"术语表没有可识别的规范标签数据：{path}")
    return tags


def standalone_link(line):
    link = WIKI.fullmatch(line.strip()) or MARKDOWN.fullmatch(line.strip())
    return bool(link and not link[1])


def read_note(path, add):
    note = Note()
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError) as error:
        add("read", 1, f"无法读取笔记：{error}")
        return note
    note.meta, start = read_metadata(lines, add)
    visible = list(visible_lines(lines, start))
    masked = COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m[0]),
                         "\n".join(line for _, line in visible))
    previous = ""
    in_reading = False
    in_card_nav = False
    for (lineno, _), line in zip(visible, masked.split("\n")):
        title = HEADING.fullmatch(line)
        if title and re.match(r"^ {0,3}#{1,2}\s", line):
            in_reading = heading_key(title[1]) == "继续阅读"
        elif in_reading and line.strip():
            note.reading_lines.append((lineno, line))
        if title:
            heading = title[1]
        elif previous.strip() and re.fullmatch(r" {0,3}(?:=+|-+)\s*", line):
            heading = previous.strip()
        else:
            heading = ""
        previous = line
        if heading:
            note.headings.update((heading_key(heading), heading_key(remove_markup(heading))))
            note.slugs.add(heading_slug(heading))
        line = CODE_SPAN.sub("", line)
        block = BLOCK.search(line)
        if block:
            note.blocks.add(block[1])
        wiki_matches = list(WIKI.finditer(line))
        # 用等长空格屏蔽 Wiki 链接，保留 Markdown 链接的位置用于判断是否并排。
        md_line = WIKI.sub(lambda m: " " * len(m[0]), line)
        md_matches = list(MARKDOWN.finditer(md_line))
        if not in_reading:
            matches = sorted([*wiki_matches, *md_matches], key=lambda m: m.start())
            grouped = any(not first[1] and not second[1] and
                          LINK_SEPARATOR.fullmatch(line[first.end():second.start()])
                          for first, second in zip(matches, matches[1:]))
            bare_card_link = in_card_nav and standalone_link(line)
            if grouped or bare_card_link or (matches and LEGACY_CARD_ROW.match(line)):
                note.grouped_navigation_lines.append(lineno)
            if line.strip():
                item = LIST_ITEM.fullmatch(line)
                in_card_nav = (line.strip() == CARD_NAV_LABEL or
                               in_card_nav and (bare_card_link or bool(item and standalone_link(item[1]))))
        for match in wiki_matches:
            embed, target = match.groups()
            target = re.split(r"\\?\|", target, maxsplit=1)[0]
            note.links.append((lineno, "wiki", bool(embed), target))
        for match in md_matches:
            embed, target = match.groups()
            note.links.append((lineno, "md", bool(embed), target.strip("<>")))
    return note


ATTACHMENT_IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif", ".bmp", ".tif", ".tiff"}


class Vault:
    def __init__(self, root, scopes, known_tags=None, strict_reading=False, strict_attachments=False):
        self.root = root
        self.scopes = scopes
        self.known_tags = known_tags
        self.strict_reading = strict_reading
        self.strict_attachments = strict_attachments
        self.issues = []
        self.warnings = []
        self.notes = {}
        self.ids = defaultdict(set)
        self.by_path = {}
        self.by_name = defaultdict(set)
        self.by_alias = defaultdict(set)
        self.outgoing = defaultdict(set)
        self.link_count = 0
        self.external_count = 0

    def selected(self, path):
        return not self.scopes or any(path == scope or path.is_relative_to(scope) for scope in self.scopes)

    def add(self, path, code, line, message):
        if self.selected(path):
            self.issues.append(Issue(code, path.relative_to(self.root).as_posix(), line, message))

    def index(self):
        for path in sorted(local_files(self.root)):
            self.by_path[path.relative_to(self.root).as_posix().casefold()] = path
            self.by_name[path.name.casefold()].add(path)
            if path.suffix.casefold() != ".md":
                continue
            self.by_name[path.stem.casefold()].add(path)
            note = read_note(path, lambda *args: self.add(path, *args))
            self.notes[path] = note
            ident = note.meta.get("id")
            if isinstance(ident, str) and ident.strip():
                self.ids[ident.strip().casefold()].add(path)
            elif "id" in note.meta:
                self.add(path, "id", 1, "稳定 ID 应为非空字符串")
            aliases = note.meta.get("aliases") or []
            if isinstance(aliases, str):
                aliases = [aliases]
            title = note.meta.get("title")
            if isinstance(aliases, list):
                for alias in [*aliases, title]:
                    if isinstance(alias, str) and alias.strip():
                        self.by_alias[alias.strip().casefold()].add(path)

    def exact_path(self, candidate, add_md):
        candidate = Path(os.path.normpath(candidate))
        if not candidate.is_relative_to(self.root):
            return None
        rel = candidate.relative_to(self.root).as_posix().casefold()
        return self.by_path.get(rel) or (self.by_path.get(rel + ".md") if add_md else None)

    def resolve(self, source, target, syntax):
        if not target:
            return {source}
        force_relative = target.startswith(("./", "../"))
        bases = [self.root] if target.startswith("/") else [source.parent]
        if syntax == "wiki" and not force_relative and self.root not in bases:
            bases.append(self.root)
        for base in bases:
            hit = self.exact_path(base / target.lstrip("/"), syntax == "wiki")
            if hit:
                return {hit}
        if syntax == "wiki" and not force_relative and "/" not in target:
            return self.by_name.get(target.casefold()) or self.by_alias.get(target.casefold(), set())
        return set()

    def check_link(self, path, line, syntax, embed, raw):
        value = raw.strip()
        try:
            url = urlsplit(value) if syntax == "md" else None
        except ValueError:
            self.add(path, "link", line, f"链接格式无效：{raw}")
            return
        if url and (url.scheme or url.netloc):
            if url.scheme == "file" and url.netloc in {"", "localhost"}:
                target = Path(url2pathname(url.path))
                if str(target).startswith(("//", "\\\\")):
                    self.external_count += self.selected(path)
                    return
                self.link_count += self.selected(path)
                if not target.is_file():
                    self.add(path, "file", line, f"本地文件不存在：{raw}")
                elif self.strict_attachments and target.suffix.casefold() in ATTACHMENT_IMAGES:
                    self.add(path, "image-relative", line, f"图片附件须填写相对当前笔记的路径：{raw}")
            else:
                self.external_count += self.selected(path)
            return
        if syntax == "wiki":
            target, _, anchor = value.partition("#")
        else:
            target, anchor = url.path, url.fragment
        target = unquote(target).strip().replace("\\", "/")
        self.link_count += self.selected(path)
        choices = self.resolve(path, target, syntax)
        if len(choices) != 1:
            code = "ambiguous" if choices else ("embed" if embed else "link")
            locations = "、".join(p.relative_to(self.root).as_posix() for p in sorted(choices))
            message = f"目标不唯一：{raw}（{locations}）" if choices else f"找不到目标：{raw}"
            self.add(path, code, line, message)
            return
        dest = next(iter(choices))
        if self.strict_attachments and dest.suffix.casefold() in ATTACHMENT_IMAGES:
            relative = not Path(target).drive and not target.startswith("/") and not target.endswith("/")
            if not relative or self.exact_path(path.parent / target, False) != dest:
                self.add(path, "image-relative", line, f"图片附件须填写相对当前笔记的路径：{raw}")
        if not anchor:
            self.outgoing[path].add(dest)
            return
        if dest not in self.notes:
            return
        note = self.notes[dest]
        key = heading_key(anchor)
        if anchor.startswith("^"):
            exists = anchor[1:] in note.blocks
        else:
            exists = key in note.headings or (syntax == "md" and key in note.slugs)
        if exists:
            self.outgoing[path].add(dest)
        else:
            self.add(path, "anchor", line, f"目标中找不到标题或块锚点：{raw}")

    def check_tags(self, path, note):
        issues = list(tag_issues(note.meta))
        for code, message in issues:
            self.add(path, code, 1, message)
        if self.known_tags is not None and not issues:
            for tag in note.meta["tags"]:
                if tag not in self.known_tags:
                    self.warnings.append(Issue("tag-unregistered", path.relative_to(self.root).as_posix(),
                                               1, f"术语表未登记该标签，待核对：{tag}"))

    def check_source_images(self, path, note):
        if "source_images" not in note.meta:
            return
        images = note.meta["source_images"]
        if not isinstance(images, list) or not images or any(not isinstance(item, str) or not item for item in images):
            self.add(path, "source-image-list", 1, "source_images 应为非空附件路径列表")
            return
        embeds = {target for _, syntax, embedded, target in note.links if syntax == "wiki" and embedded}
        for target in images:
            if target not in embeds:
                self.add(path, "source-image-embed", 1, f"学习页缺少已登记裁图的嵌入：{target}")

    def check_reading(self, path, note):
        for line, text in note.reading_lines:
            item = LIST_ITEM.fullmatch(text)
            if item and standalone_link(item[1]):
                continue
            message = "继续阅读请使用项目列表，每条链接独立一项"
            if self.strict_reading:
                self.add(path, "reading-list", line, message)
            else:
                self.warnings.append(Issue("reading-list", path.relative_to(self.root).as_posix(), line, message))

    def check_navigation(self, path, note):
        for line in note.grouped_navigation_lines:
            message = "导航链接须逐条呈现。正文用每项一个链接的 Markdown 列表，表格同格用 <br> 分隔"
            if self.strict_reading:
                self.add(path, "navigation-list", line, message)
            else:
                self.warnings.append(Issue("navigation-list", path.relative_to(self.root).as_posix(), line, message))

    def check_card(self, path, note):
        missing = [key for key in CARD_FIELDS if not note.meta.get(key)]
        if missing:
            self.add(path, "card-field", 1, "缺少知识卡字段：" + "、".join(missing))
        kind = note.meta.get("card_type")
        if not isinstance(kind, str) or kind not in CARD_TYPES:
            self.add(path, "card-type", 1, "知识卡类型超出技能规定的六种类型")
        chapters = {dst for dst in self.outgoing[path] if dst in self.notes
                    and isinstance(self.notes[dst].meta.get("note_type"), str)
                    and self.notes[dst].meta["note_type"] in CHAPTER_TYPES}
        if not any(path in self.outgoing[chapter] for chapter in chapters):
            self.add(path, "chapter-backlink", 1, "未找到与章节或附录学习页的有效双向链接")
        if note.meta.get("card_profile") == "independent_v1":
            required_headings = (
                "## 学习正文", "### 独立使用指南", "#### 适用场景", "#### 使用方法",
                "### 完整知识内容", "#### 原图与原文截图", "## 来源与原文定位", "## 继续阅读",
            )
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            positions = [lines.index(heading) if heading in lines else None for heading in required_headings]
            if any(position is None for position in positions) or positions != sorted(positions):
                self.add(path, "card-structure", 1,
                         "独立使用卡须包含使用指南、适用场景、使用方法、完整知识内容、原图译解、来源定位及继续阅读")
            else:
                for index in (2, 3, 4, 5):
                    section = lines[positions[index] + 1:positions[index + 1]]
                    body = "\n".join(line for line in section if not HEADING.fullmatch(line))
                    body = WIKI.sub("", COMMENT.sub("", body))
                    if not re.search(r"\w", body):
                        self.add(path, "card-content-empty", positions[index] + 1,
                                 f"{required_headings[index].lstrip('# ')}须有可读正文或图解说明")
            if not isinstance(note.meta.get("source_images"), list) or not note.meta["source_images"]:
                self.add(path, "card-source-images", 1, "独立使用卡须登记至少一项相关原图或原文页截图")
            else:
                self.check_source_images(path, note)

    def check(self):
        self.index()
        for ident, paths in self.ids.items():
            if len(paths) > 1:
                locations = "、".join(p.relative_to(self.root).as_posix() for p in sorted(paths))
                for path in sorted(paths):
                    self.add(path, "duplicate-id", 1, f"稳定 ID 重复 {ident}：{locations}")
        for path, note in self.notes.items():
            for link in note.links:
                self.check_link(path, *link)
        for path, note in self.notes.items():
            if not self.selected(path):
                continue
            for key in ("source_ids", "related_ids"):
                values = note.meta.get(key, [])
                if not isinstance(values, list):
                    self.add(path, "reference-id", 1, f"{key} 应为 ID 列表")
                    continue
                for ident in values:
                    matches = self.ids.get(ident.strip().casefold(), set()) if isinstance(ident, str) else set()
                    if len(matches) != 1:
                        self.add(path, "reference-id", 1, f"{key} 中的 ID 不存在或不唯一：{ident}")
            kind = note.meta.get("note_type")
            if isinstance(kind, str) and kind in TAG_NOTE_TYPES:
                self.check_tags(path, note)
            if isinstance(kind, str) and kind in CHAPTER_TYPES:
                self.check_source_images(path, note)
            if kind == "knowledge_card":
                self.check_card(path, note)
                self.check_reading(path, note)
            self.check_navigation(path, note)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path, help="Obsidian 知识库根目录")
    parser.add_argument("--scope", action="append", default=[], help="库内文件或目录，可重复")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="结果格式")
    parser.add_argument("--glossary", type=Path, help="供标签核对的 Markdown 术语表路径")
    parser.add_argument("--strict-reading", action="store_true", help="将导航及继续阅读列表格式问题视为错误")
    parser.add_argument("--strict-attachments", action="store_true",
                        help="本地图片嵌入及链接须从当前笔记目录解析")
    args = parser.parse_args(argv)
    if yaml is None:
        parser.error("需要当前 Python 环境已有 PyYAML")
    root = args.vault.resolve()
    if not root.is_dir():
        parser.error("知识库根目录不存在")
    scopes = [(root / name).resolve() for name in args.scope]
    if any(not scope.exists() or not scope.is_relative_to(root) for scope in scopes):
        parser.error("检查范围须为知识库内存在的文件或目录")
    glossary = args.glossary or root / GLOSSARY_PATH
    try:
        known_tags = glossary_tags(glossary) if args.glossary or glossary.exists() else None
    except (OSError, ValueError) as error:
        parser.error(str(error))
    vault = Vault(root, scopes, known_tags, args.strict_reading, args.strict_attachments)
    vault.check()
    note_count = sum(vault.selected(p) for p in vault.notes)
    if note_count == 0:
        parser.error("检查范围内没有可处理的 Markdown 笔记")
    def issue_order(entry):
        return entry.path, entry.line, entry.code, entry.message

    issues = sorted(vault.issues, key=issue_order)
    warnings = sorted(vault.warnings, key=issue_order)
    if args.format == "json":
        print(json.dumps({"notes": note_count, "local_links": vault.link_count,
                          "external_links_skipped": vault.external_count,
                          "issues": [asdict(issue) for issue in issues],
                          "tag_glossary_checked": known_tags is not None,
                          "warnings": [asdict(warning) for warning in warnings]}, ensure_ascii=False, indent=2))
    else:
        print(f"检查 {note_count} 篇笔记、{vault.link_count} 条本地链接，发现 {len(issues)} 个问题。"
              f"跳过 {vault.external_count} 条外部链接。")
        for issue in issues:
            print(f"{issue.path}:{issue.line} [{issue.code}] {issue.message}")
        if known_tags is None:
            print("未找到默认术语表，跳过标签登记核对。")
        else:
            tag_warnings = sum(warning.code == "tag-unregistered" for warning in warnings)
            print(f"标签登记核对：{tag_warnings} 个待核对项。")
        for warning in warnings:
            print(f"{warning.path}:{warning.line} [{warning.code}] {warning.message}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
