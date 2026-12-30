"""从结构化清单生成一组方法学 Wiki 审核稿。"""

import argparse
from collections import defaultdict
import json
from os.path import relpath
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from index_pdf import file_sha256
from validate_vault import Vault, tag_issues, yaml


CARD_NAMES = {
    "concept": "概念卡", "design": "设计卡", "implementation": "实施卡",
    "analysis": "分析卡", "formula": "公式卡", "case": "案例卡",
}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f\[\]#^]')
BODY_HEADING = re.compile(r"(?m)^ {0,3}#{1,6}\s")
DASH = "—"
VISUAL_LABEL = re.compile(r"^(?:图\s*表?|表\s*|(?:fig(?:ure)?\.?|table)\s*)[A-Z]?(?:[.\-–]\s*)?[0-9０-９一二三四五六七八九十]", re.I)
NUMBERED_FIGURE = re.compile(r"^(?:图(?!表)|fig(?:ure)?\.?)\s*[A-Z]*(?:[.\-–]\s*)?[0-9０-９一二三四五六七八九十]", re.I)
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
LEARNING_FOLDER = Path("01_标准学习笔记")
COVER_FOLDER = Path("02_来源与覆盖登记")
PRESENTATION_NAMES = {"source_image": "原文裁图", "redrawn": "重绘或整理表",
                      "text": "文字说明", "issue": "待解决"}


def json_data(path):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{path.name} 中字段重复：{key}")
            result[key] = value
        return result
    with path.open(encoding="utf-8-sig") as content:
        return json.load(content, object_pairs_hook=unique_fields)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def object_fields(item, name, required=(), optional=()):
    require(isinstance(item, dict), f"{name} 应为对象")
    missing = set(required) - item.keys()
    extra = item.keys() - set(required) - set(optional)
    require(not (missing or extra), f"{name} 的字段不匹配；缺少 {sorted(missing)}，未知 {sorted(extra)}")
    return item


def sequence(value, name, allow_empty=True):
    require(isinstance(value, list) and (allow_empty or bool(value)), f"{name} 应为{'非空' if not allow_empty else ''}列表")
    return value


def content(value, name):
    require(isinstance(value, str) and bool(value.strip()), f"{name} 应为非空文本")
    return value.strip()


def label(value, name):
    line = content(value, name)
    require(not any(c in line for c in "\n\r"), f"{name} 应为单行文本")
    return line


def filename(text, name):
    value = label(text, name)
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                *(f"LPT{i}" for i in range(1, 10))}
    require(not UNSAFE.search(value) and not value.startswith(".") and not value.endswith(".")
            and value.split(".")[0].upper() not in reserved,
            f"{name} 包含文件名或 Wiki 锚点不支持的字符：{value}")
    return value


def stable_id(text):
    require(isinstance(text, str) and ID.fullmatch(text), f"稳定 ID 无效：{text}")
    return text


def strings(values, name, allow_empty=True):
    return [label(x, name) for x in sequence(values, name, allow_empty)]


def require_tags(item, uid):
    for _, message in tag_issues(item):
        raise ValueError(f"{uid}：{message}")


def link(title, anchor=""):
    return "[[" + title + ("#" + anchor if anchor else "") + "]]"


def attachment_link_path(path, note_folder):
    return Path(relpath(path, start=note_folder)).as_posix()


def link_list(targets):
    return "\n".join(f"- {target}" for target in targets)


def table(head, rows):
    def cell(item):
        return re.sub(r"(?<!\\)\|", r"\\|", str(item)).replace("\r", "").replace("\n", "<br>")
    lines = ["| " + " | ".join(cell(x) for x in head) + " |",
             "| " + " | ".join("---" for _ in head) + " |"]
    for row in rows:
        require(isinstance(row, (list, tuple)) and len(row) == len(head), "表格每行的单元格数须与表头一致")
        require(all(isinstance(x, (str, int, float)) or x is None for x in row), "表格单元格应为文本、数字或空值")
        lines.append("| " + " | ".join(cell(x) if x is not None else "" for x in row) + " |")
    return "\n".join(lines)


def blocks(items, name):
    result = []
    for item in sequence(items, name, allow_empty=False):
        require(isinstance(item, dict) and len(item) == 1, f"{name} 每个内容块须且只能有一种类型")
        kind, value = next(iter(item.items()))
        if kind == "text":
            paragraph = content(value, name)
            require(not BODY_HEADING.search(paragraph), f"{name} 的标题应由模板生成")
            result.append(paragraph)
        elif kind == "steps":
            steps = strings(value, name, allow_empty=False)
            result.append("\n\n".join(f"{i}、{step}" for i, step in enumerate(steps, 1)))
        elif kind == "table":
            object_fields(value, name, ("columns", "rows"))
            result.append(table(strings(value["columns"], name, False), sequence(value["rows"], name)))
        else:
            raise ValueError(f"{name} 的内容块类型无效：{kind}")
    return "\n\n".join(result)


class Build:
    def __init__(self, manifest_path):
        self.base = manifest_path.resolve().parent
        self.data = object_fields(json_data(manifest_path), "清单",
                                  ("schema_version", "standard", "sources", "parts"),
                                  ("assets", "issues"))
        require(type(self.data["schema_version"]) is int and self.data["schema_version"] == 1,
                "不支持此清单版本")
        standard = object_fields(self.data["standard"], "标准", ("code", "title", "edition"))
        self.code = filename(standard["code"], "标准编号")
        self.title = label(standard["title"], "标准名称")
        self.edition = label(standard["edition"], "版次")
        self.sources = {}
        self.section_targets = {}
        self.part_targets = {}
        self.card_targets = {}
        self.ids = set()
        self.notes = {}
        self.titles = set()
        self.source_rows = defaultdict(list)
        self.cards_in_section = defaultdict(list)
        self.issues = {}
        self.cards = {}
        self.of_part = defaultdict(list)
        self.cover_names = {}
        self.parts = []
        self.overview = filename(f"{self.code} 概览", "概览")
        self.issue_title = filename(f"{self.code} 待解决问题", "问题登记")
        self.next_sources()
        self.next_issues()
        self.plan_parts()

    def id(self, value):
        value = stable_id(value)
        require(value.casefold() not in self.ids, f"清单的稳定 ID 重复：{value}")
        self.ids.add(value.casefold())
        return value

    def next_sources(self):
        for item in sequence(self.data["sources"], "来源", False):
            object_fields(item, "来源", ("id", "title", "path"), ("pdf_index", "edition"))
            uid = self.id(item["id"])
            source_path = self.base / label(item["path"], "来源路径")
            source_path = source_path.resolve(strict=True)
            require(source_path.is_file(), f"来源不是文件：{source_path}")
            page_count = None
            index_path = None
            if source_path.suffix.casefold() == ".pdf":
                require(bool(item.get("pdf_index")), f"{uid} 是 PDF，必须提供 PDF 定位索引")
                index_path = (self.base / label(item["pdf_index"], "PDF 索引路径")).resolve(strict=True)
                index = json_data(index_path)
                require(isinstance(index, dict) and index.get("schema_version") == 1
                        and index.get("source_sha256") == file_sha256(source_path),
                        f"{uid} 的 PDF 索引版本或文件哈希不匹配")
                page_count = index.get("page_count")
                pages = index.get("pages")
                require(type(page_count) is int and page_count > 0 and isinstance(pages, list)
                        and len(pages) == page_count
                        and all(isinstance(row, dict) and row.get("pdf_page") == i
                                for i, row in enumerate(pages, 1)), f"{uid} 的 PDF 页序索引不完整")
            else:
                require("pdf_index" not in item, f"{uid} 非 PDF 来源不应填 pdf_index")
            name = filename(f"{uid} {item['title']}", "来源登记标题")
            self.sources[uid] = (source_path, page_count, name, item.get("edition") or self.edition, index_path)

    def location(self, data):
        object_fields(data, "定位", ("source_id",), ("printed", "pdf", "section"))
        uid = stable_id(data["source_id"])
        require(uid in self.sources, f"找不到来源 ID：{uid}")
        _, page_count, _, _, _ = self.sources[uid]
        printed = label(data["printed"], "印刷页") if "printed" in data else DASH
        section = label(data["section"], "原文位置") if "section" in data else DASH
        pages = data.get("pdf")
        page_display = DASH
        if page_count is not None:
            positions = sequence(pages, "PDF 页序", False)
            require(len(positions) in {1, 2}
                    and all(type(x) is int and 1 <= x <= page_count for x in positions)
                    and positions == sorted(set(positions)), f"{uid} 的 PDF 页序须为有效单页或递增起止页：{positions}")
            page_display = "–".join(str(page) for page in positions)
        else:
            require(pages is None and (section != DASH or printed != DASH), f"{uid} 须填写适用的非 PDF 原文定位")
        return uid, printed, page_display, section

    def next_issues(self):
        for item in sequence(self.data.get("issues", []), "问题登记"):
            object_fields(item, "问题", ("id", "title", "locator", "description", "impact", "follow_up"))
            uid = self.id(item["id"])
            anchor = filename(f"{uid} {item['title']}", "问题标题")
            self.issues[uid] = (anchor, item, self.location(item["locator"]))

    def plan_parts(self):
        for part in sequence(self.data["parts"], "章节或附录", False):
            object_fields(part, "章节或附录",
                          ("id", "kind", "number", "title", "intro", "sections", "objects", "cards", "tags"),
                          ("lead", "checks"))
            pid = self.id(part["id"])
            require_tags(part, pid)
            title = filename(part["title"], "章节题名")
            kind = part["kind"]
            num = part["number"]
            chapter = kind == "chapter"
            require((chapter and type(num) is int and num > 0) or
                    (kind == "appendix" and isinstance(num, str) and re.fullmatch(r"[A-Z]+", num)),
                    "章节编号用正整数，附录编号用大写英文字母")
            unit = f"第{num}章" if chapter else f"附录{num}"
            folder = f"第{num:02d}章" if chapter else unit
            heading = f"{self.code} {unit} {title}"
            require(heading.casefold() not in {v.casefold() for v in self.part_targets.values()},
                    f"章节名称重复：{heading}")
            self.parts.append((pid, part, heading, folder))
            self.part_targets[pid] = heading
            self.cover_names[pid] = f"{self.code} {unit} 切片覆盖与审核"
            previous = 1
            headings = set()
            if "lead" in part:
                require(chapter, "章首导读适用于章节学习页")
                lead = object_fields(part["lead"], "章首导读", ("locator", "blocks"))
                _, printed, _, _ = self.location(lead["locator"])
                h = "章首导读" + (f" · p.{printed}" if printed != DASH else "")
                headings.add(h.casefold())
            sections = sequence(part["sections"], "原文小节", False)
            for index, section in enumerate(sections):
                object_fields(section, "小节", ("key", "level", "title", "locator", "blocks"), ("number",))
                sid = stable_id(section["key"])
                key = (pid, sid)
                require(key not in self.section_targets, f"小节标识重复：{sid}")
                level = section["level"]
                require(type(level) is int and 2 <= level <= min(6, previous + 1),
                        f"小节标题层级跳级或超过六级：{sid}")
                previous = level
                section_blocks = sequence(section["blocks"], f"{sid} 的正文")
                has_child = (index + 1 < len(sections) and isinstance(sections[index + 1], dict)
                             and type(sections[index + 1].get("level")) is int
                             and sections[index + 1]["level"] == level + 1)
                require(section_blocks or has_child, f"{sid} 缺少正文，只有分组小节可由下级承载正文")
                _, printed, _, _ = self.location(section["locator"])
                text = filename(section["title"], "小节标题")
                number = filename(section["number"], "原文编号") if "number" in section else ""
                h = (f"§{number} " if number else "") + text + (f" · p.{printed}" if printed != DASH else "")
                require(h.casefold() not in headings and h not in {"学习检查与后续阅读", "原文与审核",
                                                                   "学习目标", "本章解决什么问题"},
                        f"小节标题重复或与固定栏目冲突：{h}")
                headings.add(h.casefold())
                self.section_targets[key] = h
            for card in sequence(part["cards"], "知识卡"):
                object_fields(card, "知识卡", ("id", "type", "title", "section", "locator", "blocks", "tags"),
                             ("related_ids", "keywords", "usage", "source_images"))
                cid = self.id(card["id"])
                require_tags(card, cid)
                kind = card["type"]
                require(isinstance(kind, str) and kind in CARD_NAMES, f"{cid} 的主要卡型无效")
                section = stable_id(card["section"])
                require((pid, section) in self.section_targets, f"{cid} 未对应到本章小节：{section}")
                self.location(card["locator"])
                name = filename(f"{cid} {folder} {CARD_NAMES[kind]} {card['title']}", "知识卡文件名")
                self.card_targets[cid] = name
                self.cards[cid] = (pid, section, card, name, folder)
                self.cards_in_section[(pid, section)].append(cid)
                self.of_part[pid].append(cid)

    def add(self, folder, name, uid, kind, body, extra=None, heading=None):
        safe = filename(name, "笔记文件名")
        require(safe.casefold() not in self.titles, f"笔记文件名冲突：{safe}")
        self.titles.add(safe.casefold())
        heading = heading or name
        meta = {"id": uid, "note_type": kind, "title": heading, "standard": self.code,
                "standard_edition": self.edition, "version": "0.1.0", "review_status": "draft",
                **(extra or {})}
        front = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip()
        self.notes[Path(folder)/f"{safe}.md"] = f"---\n{front}\n---\n\n# {heading}\n\n{body.strip()}\n"

    def source_text(self, where):
        uid, printed, pdf, section = where
        return f"{link(self.sources[uid][2])} · 印刷页 {printed}／PDF 页 {pdf}／原文位置 {section}"

    def object_presentation(self, obj, loc, name):
        presentation = obj.get("presentation")
        if "presentation" not in obj:
            require(not VISUAL_LABEL.match(name), f"{name} 缺少呈现方式 presentation")
            return DASH, []
        object_fields(presentation, f"{name} 的呈现方式", ("mode",), ("images", "reason"))
        mode = presentation["mode"]
        require(isinstance(mode, str) and mode in PRESENTATION_NAMES, f"{name} 的呈现方式无效")
        require(loc[1] != DASH and loc[2] != DASH or
                loc[2] == DASH and (loc[1] != DASH or loc[3] != DASH),
                f"{name} 缺少原文定位；PDF 须记录印刷页与 PDF 页")
        pdf_figure = loc[2] != DASH and NUMBERED_FIGURE.match(name)
        if pdf_figure:
            require(mode in {"source_image", "issue"},
                    f"{name} 须登记原图 PNG 裁图；原图无法取得时登记问题")
        if mode != "source_image":
            require("images" not in presentation, f"{name} 的 images 只用于原文裁图")
            require(obj.get("issue_id") if mode == "issue" else obj.get("section"),
                    f"{name} 的呈现方式需要对应小节或问题记录")
            return f"{PRESENTATION_NAMES[mode]} · {label(presentation.get('reason'), '呈现理由')}", []

        require(obj.get("section") and not obj.get("issue_id"), f"{name} 的原文裁图须嵌入对应学习小节")
        require("reason" not in presentation, f"{name} 原文裁图使用图片定位字段")
        attachments = []
        previous_page = 0
        seen = set()
        for image in sequence(presentation.get("images"), f"{name} 的图片", False):
            object_fields(image, "原文裁图", ("asset", "locator"))
            asset = filename(image["asset"], "裁图附件名称")
            rel = Path("06_附件", self.code, asset)
            require(rel in self.assets and rel.suffix.casefold() in IMAGE_EXTENSIONS,
                    f"{name} 的裁图须是已在 assets 登记的 PNG、JPEG 或 WebP 文件：{asset}")
            if pdf_figure:
                with self.assets[rel].open("rb") as stream:
                    header = stream.read(len(PNG_HEADER))
                require(rel.suffix.casefold() == ".png" and header == PNG_HEADER,
                        f"{name} 的原图裁图须为 PNG：{asset}")
            require(rel not in seen, f"{name} 重复使用裁图：{asset}")
            seen.add(rel)
            where = self.location(image["locator"])
            require(where[0] == loc[0], f"{name} 的裁图来源与对象来源不一致")
            if loc[2] != DASH:
                page = image["locator"]["pdf"]
                span = obj["locator"]["pdf"]
                require(len(page) == 1 and span[0] <= page[0] <= span[-1]
                        and previous_page <= page[0] and where[1] != DASH,
                        f"{name} 的裁图须填写范围内的单个 PDF 页和对应印刷页，并按页序登记")
                previous_page = page[0]
            else:
                require(where[1] != DASH or where[3] != DASH, f"{name} 的裁图缺少原文定位")
            attachments.append((rel.as_posix(), where))
        if loc[2] != DASH:
            pages = {int(where[2]) for _, where in attachments}
            span = obj["locator"]["pdf"]
            require(len(pages) == span[-1] - span[0] + 1, f"{name} 的原文裁图未覆盖全部登记页")
        references = "\n".join(link(attachment_link_path(path, COVER_FOLDER)) for path, _ in attachments)
        return PRESENTATION_NAMES[mode] + " · " + references, attachments

    def obj_row(self, part_id, obj):
        object_fields(obj, "编号对象", ("key", "label", "locator"), ("section", "card_ids", "issue_id", "presentation"))
        key = stable_id(obj["key"])
        loc = self.location(obj["locator"])
        sid = obj.get("section")
        issue = obj.get("issue_id")
        require(sid is None or (isinstance(sid, str) and (part_id,sid) in self.section_targets),
                f"编号对象 {key} 对应小节不存在")
        require(issue is None or (isinstance(issue, str) and issue in self.issues),
                f"编号对象 {key} 对应问题不存在")
        require(sid or issue, f"编号对象 {key} 缺少学习小节或问题登记")
        anchor = link(self.part_targets[part_id], self.section_targets[(part_id,sid)]) if sid else DASH
        card_ids = strings(obj.get("card_ids", []), "编号对象关联卡")
        require(all(c in self.of_part[part_id] for c in card_ids), f"编号对象 {key} 存在跨章或未知卡片")
        status = link(self.issue_title, self.issues[issue][0]) if issue else "待智能体自检"
        name = label(obj["label"], "原文对象")
        presentation, images = self.object_presentation(obj, loc, name)
        return key, loc, [name, loc[1], loc[2], anchor, self.card_links(card_ids), presentation, status], images

    def card_links(self, ids):
        return "\n".join(link(self.card_targets[c]) for c in ids) or DASH

    def render_part(self, pid, part, title):
        cover = self.cover_names[pid]
        chapter = part["kind"] == "chapter"
        lesson_folder = LEARNING_FOLDER / self.code
        intro = "本章解决什么问题" if chapter else "学习目标"
        lesson = [f"## {intro}", blocks(part["intro"], "学习导读")]
        rows = []
        source_ids = set()
        object_rows = []
        object_source_rows = []
        object_ids = set()
        figures = defaultdict(list)
        for obj in sequence(part["objects"], "编号对象"):
            key, loc, row, images = self.obj_row(pid, obj)
            require(key not in object_ids, f"编号对象标识重复：{key}")
            object_ids.add(key)
            object_rows.append(row)
            source_ids.add(loc[0])
            object_source_rows.append((loc[0], [row[0], loc[1], loc[2], row[3] if row[3] != DASH else row[-1]]))
            for path, where in images:
                relative = attachment_link_path(path, lesson_folder)
                figures[obj["section"]].append((relative, where, row[0]))
        if "lead" in part:
            lead = part["lead"]
            loc = self.location(lead["locator"])
            h = "章首导读" + (f" · p.{loc[1]}" if loc[1] != DASH else "")
            lesson.extend((f"## {h}", blocks(lead["blocks"], h)))
            rows.append([h, loc[1], loc[2], link(title,h), DASH, DASH, "待智能体自检"])
            source_ids.add(loc[0])
            self.source_rows[loc[0]].append([h, loc[1], loc[2], link(title,h)])
        for s in part["sections"]:
            key = (pid, s["key"])
            h = self.section_targets[key]
            lesson.append("#" * s["level"] + " " + h)
            if s["blocks"]:
                lesson.append(blocks(s["blocks"], h))
            for path, where, name in figures[s["key"]]:
                lesson.extend((f"**{name} · 原文裁图**\n\n"
                               f"{self.source_text(where)}", "!" + link(path)))
            card_ids = self.cards_in_section[key]
            if card_ids:
                lesson.extend(("**知识卡**",
                               link_list(link(self.card_targets[c], "学习正文") for c in card_ids)))
            loc = self.location(s["locator"])
            rows.append([h, loc[1], loc[2], link(title,h), self.card_links(card_ids), DASH, "待智能体自检"])
            source_ids.add(loc[0])
            self.source_rows[loc[0]].append([h, loc[1], loc[2], link(title,h)])
        rows.extend(object_rows)
        for uid, row in object_source_rows:
            self.source_rows[uid].append(row)
        image_paths = list(dict.fromkeys(path for items in figures.values() for path, _, _ in items))
        lesson.append("## 学习检查与后续阅读")
        if "checks" in part:
            lesson.append(blocks(part["checks"],"学习检查"))
        lesson.append(link_list([link(self.overview, "原文章节地图")]))
        lesson.extend(("## 原文与审核", link_list(
            [*(link(self.sources[uid][2]) for uid in sorted(source_ids)), link(cover), link(self.issue_title)]
        )))
        meta = {"source_ids": sorted(source_ids), "chapter": part["number"]}
        self.add(lesson_folder, title, pid,
                 "chapter_learning_note" if chapter else "appendix_learning_note", "\n\n".join(lesson),
                 {**meta, "tags": part["tags"], **({"source_images": image_paths} if image_paths else {})})
        relations = []
        for cid in self.of_part[pid]:
            _, sid, card, name, _ = self.cards[cid]
            relations.append([link(title,self.section_targets[(pid,sid)]),"章节与卡片",
                              link(name,"学习正文"),"双向链接与具体来源","待智能体自检"])
            for other in strings(card.get("related_ids", []), "卡片关联"):
                require(other in self.card_targets and other != cid, f"{cid} 关联未知卡片或自身：{other}")
                relations.append([link(name),"卡片关联",link(self.card_targets[other]),"相关主题","待智能体自检"])
        cover_body = "\n\n".join((
            link(title), "## 原文切片覆盖",
            table(("原文对象","印刷页","PDF 页","学习笔记定位","卡片","呈现方式","状态"), rows),
            "## 卡片及链接审核",
            table(("起点","关系","终点","检查内容","核对状态"), relations),
            "## 审核反馈", table(("位置","问题或意见","处理","人工结果"), [[title,DASH,DASH,"未登记人工结论"]]),
        ))
        self.add(COVER_FOLDER,cover,self.id(f"{pid}-COVERAGE"),"coverage_register",cover_body,meta)

    def render_cards(self):
        for cid,(pid,sid,card,name,folder) in self.cards.items():
            location = self.location(card["locator"])
            related = strings(card.get("related_ids", []),"卡片关联")
            back = link(self.part_targets[pid],self.section_targets[(pid,sid)])
            metadata = {
                "card_type": card["type"], "source_ids": [location[0]],
                "source_locator": f"印刷页 {location[1]}／PDF 页 {location[2]}／原文位置 {location[3]}",
                "section": self.section_targets[(pid, sid)], "related_ids": related,
                "tags": card["tags"], "keywords": strings(card.get("keywords", []), "关键词"),
            }
            body_parts = ["## 学习正文"]
            independent = "usage" in card or "source_images" in card
            if independent:
                require("usage" in card and "source_images" in card,
                        f"{cid} 的独立使用结构须同时提供 usage 和 source_images")
                usage = object_fields(card["usage"], f"{cid} 的独立使用指南", ("scenarios", "method"))
                scenarios = sequence(usage["scenarios"], f"{cid} 的适用场景", False)
                scenario_text = "\n".join(f"- {content(item, f'{cid} 的适用场景')}" for item in scenarios)
                method = sequence(usage["method"], f"{cid} 的使用方法", False)
                method_text = "\n\n".join(
                    f"{index}、{content(item, f'{cid} 的使用方法')}"
                    for index, item in enumerate(method, start=1)
                )
                body_parts.extend(("### 独立使用指南", "#### 适用场景", scenario_text,
                                   "#### 使用方法", method_text, "### 完整知识内容"))
            body_parts.append(blocks(card["blocks"], cid))
            if independent:
                card_folder = Path("03_知识卡", self.code, folder, CARD_NAMES[card["type"]])
                image_paths = []
                body_parts.append("#### 原图与原文截图")
                for image in sequence(card["source_images"], f"{cid} 的来源图片", False):
                    object_fields(image, f"{cid} 的来源图片", ("asset", "locator", "caption", "explanation"))
                    asset = filename(image["asset"], f"{cid} 的来源图片名称")
                    image_path = Path("06_附件", self.code, asset)
                    require(image_path in self.assets and image_path.suffix.casefold() in IMAGE_EXTENSIONS,
                            f"{cid} 的来源图片须是已登记的图片附件：{asset}")
                    where = self.location(image["locator"])
                    require(where[0] == location[0], f"{cid} 的来源图片须来自同一来源")
                    relative_image = attachment_link_path(image_path.as_posix(), card_folder)
                    image_paths.append(relative_image)
                    body_parts.extend((f"**{label(image['caption'], f'{cid} 的中文图题')}**",
                                       f"![[{relative_image}]]",
                                       content(image["explanation"], f"{cid} 的图片说明")))
                metadata.update({"card_profile": "independent_v1", "source_images": image_paths})
            body_parts.extend(("## 来源与原文定位", self.source_text(location), "## 继续阅读",
                               link_list([back, *(link(self.card_targets[i]) for i in related)])))
            self.add(f"03_知识卡/{self.code}/{folder}/{CARD_NAMES[card['type']]}", name, cid,
                     "knowledge_card", "\n\n".join(body_parts), metadata,
                     heading=label(card["title"], "卡片标题"))

    def render_registers(self):
        for uid,(path, count, title, edition, index) in self.sources.items():
            rows = [["本地原文",f"[{path.name}]({path.as_uri()})"],["版本",edition]]
            if index:
                rows.extend([["PDF 页数",count],["PDF 定位索引",f"[逐页定位索引]({index.as_uri()})"]])
            body = "\n\n".join(("## 资料与版次",table(("资料","登记"),rows),
                               "## 原文定位",table(("对象","印刷页","PDF 页","核对入口"),self.source_rows[uid]),
                               "## 关联笔记",link(self.overview)))
            self.add("02_来源与覆盖登记",title,uid,"source_record",body)
        rows = []
        details = []
        for uid,(anchor,item,loc) in self.issues.items():
            rows.append([uid,"待解决",self.source_text(loc),label(item["description"],"问题描述"),
                         label(item["impact"],"问题影响"),link(self.overview),label(item["follow_up"],"关闭条件")])
            details.extend(("### "+anchor,self.source_text(loc),content(item["description"],"问题描述")))
        issue_body = "\n\n".join(("## 问题登记",
                                  table(("问题 ID","状态","来源定位","问题描述","影响","关联笔记","关闭条件"),rows),*details))
        self.add("05_术语与审核", self.issue_title, self.id(f"{self.code}-ISSUES"), "issue_register",issue_body)
        map_rows = [[title,link(title),link(self.cover_names[pid]),"待智能体自检"] for pid,_,title,_ in self.parts]
        overview_body = "\n\n".join(("## 适用范围与版次",f"{self.title} · {self.edition}。本批覆盖下方列出的章节和附录。",
                                     "## 如何阅读","按原文章节顺序阅读，使用覆盖登记回查来源。",
                                     "## 原文章节地图",table(("原文章节","学习入口","覆盖与审核","状态"),map_rows),
                                     "## 来源与审核", link_list([*(link(p[2]) for p in self.sources.values()),
                                                                  link(self.issue_title)])))
        self.add("04_标准概览",self.overview,self.id(f"{self.code}-OVERVIEW"),"source_overview",overview_body)

    def render(self):
        for pid, part, title, _ in self.parts:
            self.render_part(pid,part,title)
        self.render_cards()
        self.render_registers()

    def asset_files(self):
        assets = {}
        names = set()
        for path in strings(self.data.get("assets",[]),"附件"):
            asset = (self.base/path).resolve(strict=True)
            safe = filename(asset.name,"附件文件名")
            require(asset.is_file() and asset.suffix.casefold() not in {"",".md",".pdf"},
                    f"附件须为局部附件文件，PDF 原文通过来源记录链接：{path}")
            require(safe.casefold() not in names, f"附件文件名重复：{safe}")
            names.add(safe.casefold())
            assets[Path("06_附件", self.code, safe)] = asset
        return assets


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="待生成内容的 JSON 清单")
    parser.add_argument("--output", type=Path, required=True, help="尚不存在的审核稿目录")
    args = parser.parse_args(argv)
    if yaml is None:
        parser.error("需要当前 Python 环境已有 PyYAML")
    destination = args.output.resolve()
    try:
        require(not destination.exists() and destination.parent.is_dir(), "输出目录须为已有父目录下的新目录")
        require(not any((p/".obsidian").is_dir() for p in destination.parents),
                "请将审核稿生成到工作知识库之外")
        build = Build(args.manifest)
        build.assets = build.asset_files()
        build.render()
        assets = build.assets
        with TemporaryDirectory(prefix=".wiki-draft-", dir=destination.parent) as container:
            staged = Path(container)/"draft"
            staged.mkdir()
            for rel, value in build.notes.items():
                out = staged/rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(value, encoding="utf-8", newline="\n")
            for rel, source in assets.items():
                out = staged/rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(source.read_bytes())
            vault = Vault(staged, [], strict_reading=True, strict_attachments=True)
            vault.check()
            for issue in vault.issues:
                print(f"{issue.path}:{issue.line} [{issue.code}] {issue.message}")
            if vault.issues:
                return 1
            require(not destination.exists(), "输出目录已存在")
            staged.rename(destination)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(str(error))
    print(f"已生成 {len(build.notes)} 篇审核稿、{len(assets)} 个附件。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
