"""覆盖索引、模板生成及生成失败时的输出行为。"""

from base64 import b64decode
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pypdf import PdfWriter
import yaml


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PNG = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aGmQAAAAASUVORK5CYII=")


class WikiGenerationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "标准原文.pdf"
        self.index = self.root / "定位.json"
        writer = PdfWriter()
        writer.add_blank_page(180, 240)
        writer.add_outline_item("第 1 章", 0)
        writer.write(self.source)
        result = self.command("index_pdf.py", str(self.source), "--output", str(self.index))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        loc = {"source_id": "X-S01", "printed": "1", "pdf": [1], "section": "§1.1"}
        self.data = {
            "schema_version": 1,
            "standard": {"code": "X", "title": "模拟标准", "edition": "第 2 版"},
            "sources": [{"id": "X-S01", "title": "正文", "path": self.source.name, "pdf_index": self.index.name}],
            "parts": [{"id": "X-CH1", "kind": "chapter", "number": 1, "title": "导言", "tags": ["精密度"],
                       "intro": [{"text": "本章范围。"}],
                       "sections": [{"key": "scope", "level": 2, "number": "1.1", "title": "范围", "locator": loc,
                                     "blocks": [{"steps": ["检查条件", "判断范围"]},
                                                {"table": {"columns": ["内容", "说明"], "rows": [["A|B", "示例"]]}}]}],
                       "objects": [{"key": "table1", "label": "表 1", "locator": loc, "section": "scope",
                                    "card_ids": ["X-C1"], "presentation": {"mode": "text", "reason": "文字可解释表中关系"}}],
                       "cards": [{"id": "X-C1", "type": "concept", "title": "如何判断范围",
                                  "section": "scope", "locator": loc, "tags": ["精密度/适用范围"],
                                  "usage": {"scenarios": ["评估适用范围"],
                                            "method": ["识别判断对象", "按边界条件判读"]},
                                  "source_images": [{"asset": "card-source.png", "locator": loc,
                                                     "caption": "原文范围说明",
                                                     "explanation": "该页给出范围边界。"}],
                                  "blocks": [{"text": "以原文条件判断。"}]}]}],
            "assets": ["card-source.png"],
        }
        (self.root / "card-source.png").write_bytes(PNG)
        self.manifest = self.root / "清单.json"
        self.output = self.root / "审核稿"

    def command(self, script, *params):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / script), *params],
                              capture_output=True, encoding="utf-8", check=False)

    def generate(self):
        self.manifest.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        return self.command("generate_wiki.py", str(self.manifest), "--output", str(self.output))

    def test_pdf_index_labels_and_hidden_pages(self):
        index = json.loads(self.index.read_text(encoding="utf-8"))
        self.assertEqual(index["pages"][0]["pdf_page"], 1)
        self.assertEqual(index["pages"][0]["text_status"], "needs_visual_review")
        self.assertEqual(index["bookmarks"], [{"title": "第 1 章", "pdf_page": 1}])

    def test_templates_links_and_no_overwrite(self):
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lesson, = self.output.rglob("X 第1章 导言.md")
        text = lesson.read_text(encoding="utf-8")
        self.assertEqual(yaml.safe_load(text.split("---", 2)[1])["tags"], ["精密度"])
        card, = self.output.rglob("X-C1*.md")
        card_text = card.read_text(encoding="utf-8")
        card_meta = yaml.safe_load(card_text.split("---", 2)[1])
        self.assertEqual(card_meta["tags"], ["精密度/适用范围"])
        self.assertEqual(card_meta["source_images"], ["../../../../06_附件/X/card-source.png"])
        for heading in ("### 独立使用指南", "#### 适用场景", "#### 使用方法", "### 完整知识内容"):
            self.assertIn(heading, card_text)
        self.assertIn("**原文范围说明**", card_text)
        self.assertIn("![[../../../../06_附件/X/card-source.png]]", card_text)
        self.assertIn("## §1.1 范围 · p.1", text)
        self.assertIn("1、检查条件\n\n2、判断范围", text)
        self.assertIn(r"| A\|B | 示例 |", text)
        self.assertIn("[[X-C1 第01章 概念卡 如何判断范围#学习正文]]", text)
        cover, = self.output.rglob("*切片覆盖与审核.md")
        self.assertIn("| 表 1 |", cover.read_text(encoding="utf-8"))
        self.assertIn("| 原文对象 | 印刷页 | PDF 页 | 学习笔记定位 | 卡片 | 呈现方式 | 状态 |",
                      cover.read_text(encoding="utf-8"))
        self.assertEqual(self.generate().returncode, 2)
        self.assertEqual(lesson.read_text(encoding="utf-8"), text)

    def test_self_check_keeps_review_states_separate(self):
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        cover, = self.output.rglob("*切片覆盖与审核.md")
        register = cover.read_text(encoding="utf-8")
        for section in ("原文切片覆盖", "卡片及链接审核"):
            self.assertIn("待智能体自检", register.split("## " + section)[1].split("## ")[0])
        self.assertIn("未登记人工结论", register.split("## 审核反馈")[1])
        for note in self.output.rglob("*.md"):
            text = note.read_text(encoding="utf-8")
            self.assertNotIn("待用户审核", text)
            meta = yaml.safe_load(text.split("---", 2)[1])
            self.assertEqual(meta["review_status"], "draft")

    def test_legacy_manifest_keeps_existing_card_rendering(self):
        card = self.data["parts"][0]["cards"][0]
        del card["usage"]
        del card["source_images"]
        self.data["assets"] = []
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        path, = self.output.rglob("X-C1*.md")
        text = path.read_text(encoding="utf-8")
        metadata = yaml.safe_load(text.split("---", 2)[1])
        self.assertNotIn("card_profile", metadata)
        self.assertNotIn("source_images", metadata)
        self.assertIn("## 学习正文\n\n以原文条件判断。", text)

    def test_incomplete_independent_card_input_is_rejected(self):
        card = self.data["parts"][0]["cards"][0]
        usage = card.pop("usage")
        result = self.generate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("同时提供 usage 和 source_images", result.stderr)
        self.assertFalse(self.output.exists())
        card["usage"] = usage
        card["source_images"] = []
        result = self.generate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("非空", result.stderr)
        self.assertFalse(self.output.exists())

    def test_visual_requires_presentation_and_registered_attachment(self):
        visual = self.data["parts"][0]["objects"][0]
        visual["label"] = "图 1"
        del visual["presentation"]
        result = self.generate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("缺少呈现方式", result.stderr)
        image = self.root / "图1.png"
        image.write_bytes(b"not a PNG")
        visual["presentation"] = {
            "mode": "source_image",
            "images": [{"asset": image.name, "locator": dict(visual["locator"])}],
        }
        result = self.generate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("已在 assets 登记", result.stderr)
        self.assertFalse(self.output.exists())
        self.data["assets"] = [image.name, "card-source.png"]
        image.write_bytes(PNG)
        del visual["presentation"]["images"][0]["locator"]["printed"]
        result = self.generate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("对应印刷页", result.stderr)
        visual["presentation"]["images"][0]["locator"]["printed"] = "1"
        image.write_bytes(b"not a PNG")
        self.assertIn("须为 PNG", self.generate().stderr)
        image.write_bytes(PNG)
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        page, = self.output.rglob("X 第1章 导言.md")
        asset = "06_附件/X/图1.png"
        body = page.read_text(encoding="utf-8")
        self.assertIn("![[../../" + asset + "]]", body)
        meta = yaml.safe_load(body.split("---", 2)[1])
        self.assertEqual(meta["source_images"], ["../../" + asset])
        self.assertLess(body.index("**图 1 · 原文裁图**"), body.index("![[../../" + asset + "]]"))
        self.assertEqual((page.parent / meta["source_images"][0]).resolve(), self.output / asset)
        cover, = self.output.rglob("*切片覆盖与审核.md")
        self.assertIn("原文裁图 · [[../" + asset + "]]", cover.read_text(encoding="utf-8"))

    def test_pdf_numbered_figure_requires_original_or_open_issue(self):
        part = self.data["parts"][0]
        obj = part["objects"][0]
        obj["label"] = "Figure C1. Mix"
        for mode in ("text", "redrawn"):
            with self.subTest(mode=mode):
                obj["presentation"] = {"mode": mode, "reason": "仅作说明"}
                self.assertIn("须登记原图 PNG", self.generate().stderr)
                self.assertFalse(self.output.exists())
        obj["presentation"] = {"mode": "issue", "reason": "缺页"}
        self.assertIn("问题记录", self.generate().stderr)
        obj["issue_id"] = "X-ISS-1"
        self.data["issues"] = [{"id": "X-ISS-1", "title": "原图缺失",
                                "locator": obj["locator"], "description": "原页图题无法辨认",
                                "impact": "图的说明缺少画面", "follow_up": "补核可读的本地来源"}]
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        cover, = self.output.rglob("*切片覆盖与审核.md")
        self.assertIn("[[X 待解决问题#X-ISS-1 原图缺失]]", cover.read_text(encoding="utf-8"))

    def test_separate_original_figures_in_same_section(self):
        part = self.data["parts"][0]
        part["objects"] = []
        self.data["assets"] = ["card-source.png"]
        for key in ("C1", "C2"):
            name = f"figure-{key}.png"
            (self.root / name).write_bytes(PNG)
            self.data["assets"].append(name)
            loc = part["sections"][0]["locator"]
            part["objects"].append({"key": key, "label": f"图{key}", "section": "scope", "locator": loc,
                                    "presentation": {"mode": "source_image", "images": [
                                        {"asset": name, "locator": loc}]}})
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        page, = self.output.rglob("X 第1章 导言.md")
        text = page.read_text(encoding="utf-8")
        markers = ("## §1.1", "**图C1 · 原文裁图**", "![[../../06_附件/X/figure-C1.png]]",
                   "**图C2 · 原文裁图**", "![[../../06_附件/X/figure-C2.png]]", "**知识卡**")
        self.assertEqual([text.index(m) for m in markers], sorted(text.index(m) for m in markers))

    @unittest.skipUnless(find_spec("pymupdf"), "本地未启用可选 PyMuPDF")
    def test_crop_pdf_figures_uses_verified_page_and_bounds(self):
        crop_list = self.root / "局部图.json"
        crop_list.write_text(json.dumps([
            {"pdf_page": 1, "clip_pt": [2, 4, 40, 74], "asset": "Figure-C1.png"},
            {"pdf_page": 1, "clip_pt": [50, 4, 100, 74], "asset": "Figure-C2.png"},
        ]), encoding="utf-8")
        command = ("crop_pdf_figures.py", str(self.source), "--index", str(self.index),
                   "--clips", str(crop_list), "--output", str(self.output), "--dpi", "72")
        result = self.command(*command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        import pymupdf
        first = pymupdf.Pixmap(self.output / "Figure-C1.png")
        second = pymupdf.Pixmap(self.output / "Figure-C2.png")
        self.assertEqual((first.width, first.height, second.width, second.height), (38, 70, 50, 70))
        self.assertEqual(self.command(*command).returncode, 2)
        invalid_out = self.root / "坏裁切"
        invalid_command = (*command[:-3], str(invalid_out), *command[-2:])
        crop_list.write_text(json.dumps([
            {"pdf_page": 1, "clip_pt": [2, 4, 40, 74], "asset": "Figure-C1.png"},
            {"pdf_page": 1, "clip_pt": [50, 4, 200, 74], "asset": "Figure-C2.png"},
        ]), encoding="utf-8")
        bad = self.command(*invalid_command)
        self.assertIn("有效局部矩形", bad.stderr)
        self.assertFalse(invalid_out.exists())
        with self.source.open("ab") as pdf:
            pdf.write(b"\n% changed")
        self.assertIn("哈希不匹配", self.command(*invalid_command).stderr)

    def test_reading_links_are_list_items_in_original_order(self):
        part = self.data["parts"][0]
        card = part["cards"][0]
        card["related_ids"] = ["X-C2"]
        part["cards"].append({**card, "id": "X-C2", "title": "下一张卡", "related_ids": []})
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        page, = self.output.rglob("X-C1*.md")
        self.assertEqual(page.read_text(encoding="utf-8").split("## 继续阅读\n\n")[1].splitlines(), [
            "- [[X 第1章 导言#§1.1 范围 · p.1]]",
            "- [[X-C2 第01章 概念卡 下一张卡]]",
        ])
        lesson, = self.output.rglob("X 第1章 导言.md")
        self.assertIn(
            "**知识卡**\n\n"
            "- [[X-C1 第01章 概念卡 如何判断范围#学习正文]]\n"
            "- [[X-C2 第01章 概念卡 下一张卡#学习正文]]\n",
            lesson.read_text(encoding="utf-8"),
        )
        cover, = self.output.rglob("*切片覆盖与审核.md")
        self.assertIn("[[X-C1 第01章 概念卡 如何判断范围]]<br>[[X-C2 第01章 概念卡 下一张卡]]",
                      cover.read_text(encoding="utf-8"))

    def test_chapter_and_card_tags_required(self):
        part = self.data["parts"][0]
        for item in (part, part["cards"][0]):
            tags = item.pop("tags")
            with self.subTest(item=item["id"]):
                result = self.generate()
                self.assertEqual(result.returncode, 2)
                self.assertIn("tags", result.stderr)
                self.assertFalse(self.output.exists())
            item["tags"] = tags

    def test_appendix_tags_round_trip(self):
        appendix = self.data["parts"][0]
        appendix.update(kind="appendix", number="A", tags=["精密度", "ANOVA", "20x2x2"])
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        page, = self.output.rglob("X 附录A 导言.md")
        fields = yaml.safe_load(page.read_text(encoding="utf-8").split("---", 2)[1])
        self.assertEqual(fields["note_type"], "appendix_learning_note")
        self.assertEqual(fields["tags"], appendix["tags"])
        cover, = self.output.rglob("*切片覆盖与审核.md")
        self.assertNotIn("tags", yaml.safe_load(cover.read_text(encoding="utf-8").split("---", 2)[1]))

    def test_pdf_index_mandatory_and_bound_to_source(self):
        self.data["sources"][0].pop("pdf_index")
        self.assertIn("必须提供", self.generate().stderr)
        self.data["sources"][0]["pdf_index"] = self.index.name
        with self.source.open("ab") as pdf:
            pdf.write(b"\n% changed")
        self.assertIn("不匹配", self.generate().stderr)
        self.assertFalse(self.output.exists())

    def test_checks_page_scope_and_heading_depth(self):
        part = self.data["parts"][0]
        part["sections"][0]["locator"]["pdf"] = [2]
        self.assertIn("页序", self.generate().stderr)
        part["sections"][0]["locator"]["pdf"] = [1]
        part["sections"][0]["level"] = 3
        self.assertIn("层级", self.generate().stderr)
        self.assertFalse(self.output.exists())

    def test_non_pdf_source_and_grouped_sections(self):
        source = self.root / "术语原件.md"
        source.write_text("# 术语", encoding="utf-8")
        self.data["sources"][0]["path"] = source.name
        self.data["sources"][0].pop("pdf_index")
        part = self.data["parts"][0]
        group = part["sections"][0]
        group["locator"].pop("pdf")
        group["locator"].pop("printed")
        group["blocks"] = []
        child = {**group, "key": "detail", "number": "1.1.1", "level": 3,
                 "blocks": [{"text": "下级小节的解释。"}]}
        part["sections"].append(child)
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lesson, = self.output.rglob("X 第1章 导言.md")
        self.assertIn("### §1.1.1 范围", lesson.read_text(encoding="utf-8"))

    def test_unknown_content_links_leave_no_output(self):
        self.data["parts"][0]["intro"] = [{"text": "原因见 [[不存在的目标]]。"}]
        result = self.generate()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("找不到目标", result.stdout)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
