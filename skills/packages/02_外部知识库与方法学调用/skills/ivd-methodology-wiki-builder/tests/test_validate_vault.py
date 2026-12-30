"""知识库结构校验脚本的回归测试。"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_vault.py"


class VaultValidationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    def run_check(self, *flags):
        return subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), str(self.root),
                               "--format", "json", *flags], capture_output=True,
                              encoding="utf-8", check=False)

    def test_valid_chapter_and_card(self):
        self.write("学习/导言.md", "---\nid: CH1\nnote_type: chapter\ntags: [精密度]\n---\n"
                   "# 导言\n\n![[知识卡/术语#学习正文]]\n[[#导言]]\n"
                   "[普通内联链接](../知识卡/术语.md#学习正文)\n"
                   "%% [[注释中的示例]] %%\n")
        self.write("来源.md", "---\nid: S1\n---\n# 来源\n")
        self.write("知识卡/术语.md", "---\nid: C1\nnote_type: knowledge_card\n"
                   "title: 术语\naliases: [索引词]\ncard_type: concept\nsource_ids: [S1]\n"
                   "source_locator: 第 1 页\ntags: [精密度/适用范围]\n"
                   "source_images: [../附件/有空格 图.png]\n---\n# 术语\n\n"
                   "## 学习正文\n### 独立使用指南\n#### 适用场景\n适用。\n"
                   "#### 使用方法\n判读。\n### 完整知识内容\n示例 ^unit\n\n"
                   "#### 原图与原文截图\n![[../附件/有空格 图.png|200]]\n中文图题和说明。\n\n"
                   "## 来源与原文定位\n来源。\n## 继续阅读\n- [[学习/导言#导言]]\n[[索引词#^unit]]\n")
        self.write("附件/有空格 图.png", "本测试仅检查目标存在")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = self.run_check("--scope", "知识卡")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["notes"], 1)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_independent_v1_card_requires_full_headings_and_source_image(self):
        self.write("卡片.md", "---\nid: C1\nnote_type: knowledge_card\ntitle: 卡片\n"
                   "card_type: concept\ncard_profile: independent_v1\nsource_ids: [S1]\n"
                   "source_locator: 第 1 页\ntags: [精密度]\nsource_images: [图.png]\n---\n"
                   "# 卡片\n## 学习正文\n### 独立使用指南\n#### 适用场景\n适用。\n"
                   "#### 使用方法\n步骤。\n### 完整知识内容\n知识。\n"
                   "## 来源与原文定位\n来源。\n## 继续阅读\n- [[章节]]\n")
        self.write("章节.md", "---\nid: CH1\nnote_type: chapter_learning_note\n"
                   "tags: [精密度]\n---\n# 章节\n[[卡片]]\n")
        self.write("来源.md", "---\nid: S1\n---\n# 来源\n")
        self.write("图.png", "图")
        result = self.run_check("--scope", "卡片.md")
        issues = json.loads(result.stdout)["issues"]
        self.assertIn("card-structure", {issue["code"] for issue in issues})
        self.assertIn("source-image-embed", {issue["code"] for issue in issues})
        self.write("卡片.md", self.root.joinpath("卡片.md").read_text(encoding="utf-8").replace(
            "### 完整知识内容\n知识。\n", "### 完整知识内容\n知识。\n#### 原图与原文截图\n![[图.png]]\n图解。\n"))
        self.assertEqual(self.run_check("--scope", "卡片.md").returncode, 0)
        self.write("卡片.md", self.root.joinpath("卡片.md").read_text(encoding="utf-8").replace(
            "#### 适用场景\n适用。\n", "#### 适用场景\n<!-- 暂无 -->\n"))
        issues = json.loads(self.run_check("--scope", "卡片.md").stdout)["issues"]
        self.assertIn("card-content-empty", {issue["code"] for issue in issues})

    def test_faults_and_scope(self):
        self.write("甲/同名.md", "---\nid: DUP\n---\n# 正确标题\n")
        self.write("乙/同名.md", "---\nid: DUP\n---\n# 另一标题\n")
        self.write("检查/a.md", "---\nid: A\nid: A2\nrelated_ids: [MISSING]\n"
                   "note_type: knowledge_card\n---\n"
                   "[[同名]]\n[[甲/同名#错标题]]\n![[附件不存在.png]]\n"
                   "[本地缺失](./missing.pdf)\n")
        result = self.run_check("--scope", "检查")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual({i["code"] for i in data["issues"]},
                         {"yaml-key", "reference-id", "card-field", "card-type", "chapter-backlink",
                          "tag-missing", "ambiguous", "anchor", "embed", "link"})
        self.assertIn("duplicate-id", {i["code"] for i in json.loads(self.run_check().stdout)["issues"]})

    def test_chapter_tags_missing_invalid_and_duplicate(self):
        cases = (
            ("", {"tag-missing"}),
            ("tags: []\n", {"tag-list"}),
            ("tags: null\n", {"tag-list"}),
            ("tags: 精密度\n", {"tag-list"}),
            ("tags: [true, '123', '#标签', '有 空格', '标签//分组', '/标签', '标签/', ' 精密度']\n",
             {"tag-format"}),
            ("tags: [ANOVA, anova]\n", {"tag-duplicate"}),
            ("tags: [精密度, 分组/变异来源, ANOVA-1]\n", set()),
        )
        for fields, expected in cases:
            with self.subTest(fields=fields):
                self.write("第2章.md", "---\nid: STD-CH02\nnote_type: chapter_learning_note\n"
                           + fields + "---\n# 选择精密度评价方案\n")
                result = self.run_check()
                self.assertEqual(result.returncode, int(bool(expected)), result.stdout + result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual({issue["code"] for issue in data["issues"]}, expected)
                if "tag-format" in expected:
                    self.assertEqual(len(data["issues"]), 8)
                self.assertFalse(data["tag_glossary_checked"])

    def test_appendix_and_glossary_warnings(self):
        self.write("附录.md", "---\nnote_type: appendix_learning_note\n---\n# 附录\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual([i["code"] for i in json.loads(result.stdout)["issues"]], ["tag-missing"])
        self.write("附录.md", "---\nnote_type: appendix_learning_note\ntags: [精密度, 变异来源, 待登记]\n---\n# 附录\n")
        self.write("覆盖.md", "---\nnote_type: coverage_register\n---\n# 覆盖\n")
        table = ("| 首选词 | 规范化标签 |\n| --- | --- |\n| 精密度 | 精密度 |\n\n"
                 "| 标签 | 查阅入口 |\n|---|---|\n| 变异来源 | 附录 |\n")
        self.write("自定义术语表.md", table)
        result = self.run_check("--glossary", str(self.root / "自定义术语表.md"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["tag_glossary_checked"])
        self.assertEqual([(i["code"], i["path"]) for i in data["warnings"]], [("tag-unregistered", "附录.md")])
        self.assertIn("待登记", data["warnings"][0]["message"])
        self.write("05_术语与审核/术语表.md", table)
        self.assertEqual(json.loads(self.run_check().stdout)["warnings"], data["warnings"])

    def test_missing_registered_image_embed(self):
        self.write("附件/表.png", "验证文件目标")
        metadata = "---\nnote_type: chapter_learning_note\ntags: [主题]\nsource_images: [附件/表.png]\n---\n"
        self.write("章节.md", metadata + "[[附件/表.png]]\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertEqual([issue["code"] for issue in json.loads(result.stdout)["issues"]],
                         ["source-image-embed"])
        self.write("章节.md", metadata + "![[附件/表.png|760]]\n")
        self.assertEqual(self.run_check().returncode, 0)

    def test_attachment_strict_checks_note_relative_paths_without_changing_wiki_notes(self):
        self.write("附件/图.png", "静态路径检查")
        self.write("普通笔记.md", "# 普通笔记\n")
        self.write("学习/EP/章节.md", "# 标题\n![[附件/图.png]]\n[[图.png]]\n[[普通笔记]]\n")
        default = self.run_check()
        self.assertEqual(default.returncode, 0, default.stdout + default.stderr)
        strict = self.run_check("--strict-reading", "--strict-attachments")
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
        self.assertEqual([i["code"] for i in json.loads(strict.stdout)["issues"]], ["image-relative"] * 2)
        self.write("学习/EP/章节.md", "# 标题\n![[../../附件/图.png|760]]\n[[普通笔记]]\n")
        self.write("覆盖/登记.md", "# 登记\n[[../附件/图.png]]\n")
        fixed = self.run_check("--strict-attachments")
        self.assertEqual(fixed.returncode, 0, fixed.stdout + fixed.stderr)

    def test_reading_format_warns_for_legacy_and_fails_in_strict_scope(self):
        self.write("章节.md", "---\nnote_type: chapter_learning_note\ntags: [主题]\n---\n[[卡片]]\n")
        card = ("---\nid: C1\ntitle: 卡片\nnote_type: knowledge_card\ncard_type: concept\n"
                "source_ids: [S1]\nsource_locator: 第 1 页\ntags: [主题]\n"
                "source_images: [图.png]\n---\n## 学习正文\n### 独立使用指南\n"
                "#### 适用场景\n用于场景。\n#### 使用方法\n按步骤。\n"
                "### 完整知识内容\n内容。\n#### 原图与原文截图\n![[图.png]]\n图示说明。\n"
                "## 来源与原文定位\n来源。\n## 继续阅读\n\n")
        self.write("来源.md", "---\nid: S1\n---\n")
        self.write("图.png", "图")
        self.write("卡片.md", card + "[[章节]] · [[来源]]\n")
        legacy = self.run_check()
        self.assertEqual(legacy.returncode, 0)
        self.assertEqual([issue["code"] for issue in json.loads(legacy.stdout)["warnings"]], ["reading-list"])
        strict = self.run_check("--scope", "卡片.md", "--strict-reading")
        self.assertEqual(strict.returncode, 1)
        self.assertEqual([issue["code"] for issue in json.loads(strict.stdout)["issues"]], ["reading-list"])
        self.write("卡片.md", card + "- [[章节]]\n- [[来源]]\n")
        self.assertEqual(self.run_check("--strict-reading").returncode, 0)

    def test_invalid_glossary_input(self):
        self.write("笔记.md", "# 笔记\n")
        self.write("无表格.md", "# 只有标题\n")
        for name in ("不存在.md", "无表格.md"):
            with self.subTest(name=name):
                result = self.run_check("--glossary", str(self.root / name))
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_chapter_navigation_checks_link_groups_and_ignores_prose_and_code(self):
        self.write("甲.md", "# 学习正文\n")
        self.write("乙.md", "# 学习正文\n")
        front = "---\nnote_type: chapter_learning_note\ntags: [精密度]\n---\n# 第3章\n\n"
        self.write("章节.md", front + "知识卡 [[甲#学习正文]] · [[乙#学习正文]]\n"
                   "- [[甲]]、[[乙]]\n"
                   "| 卡片 | [[甲]]、[[乙]] |\n"
                   "知识卡 [[甲]]\n"
                   "**知识卡**\n\n[[甲#学习正文]]\n\n"
                   "用 [[甲]] 理解设计，再用 [[乙]] 对照假设。\n"
                   "| [[甲]] | [[乙]] |\n"
                   "%% 知识卡 [[甲]] · [[乙]] %%\n")
        baseline = json.loads(self.run_check().stdout)
        self.assertEqual([i["code"] for i in baseline["warnings"]], ["navigation-list"] * 5)
        strict = self.run_check("--strict-reading", "--scope", "章节.md")
        self.assertEqual(strict.returncode, 1)
        self.assertEqual([i["code"] for i in json.loads(strict.stdout)["issues"]], ["navigation-list"] * 5)
        self.write("章节.md", front + "**知识卡**\n\n- [[甲#学习正文]]\n- [[乙#学习正文]]\n\n"
                   "| 卡片 | [[甲]]<br>[[乙]] |\n")
        self.assertEqual(self.run_check("--strict-reading").returncode, 0)

    def test_skip_code_remote_and_hidden(self):
        fence = chr(96) * 3
        inline = chr(96)
        self.write("笔记.md", f"# C#\n\n[[#C%23]]\n{inline}[[内联示例]]{inline}\n"
                   f"{fence}markdown\n[[围栏示例]]\n{fence}\n"
                   "<!-- [[HTML 注释]] -->\n[外部](https://example.invalid/file)\n")
        self.write(".obsidian/ignored.md", "[[没有被处理]]\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual((data["notes"], data["local_links"], data["external_links_skipped"]), (1, 1, 1))

    def test_bad_yaml_and_local_uri(self):
        self.write("坏.md", "---\nid: [abc\n---\n# 标题\n")
        self.write("对象.pdf", "只检查文件路径")
        self.write("来源.md", "[PDF](" + (self.root / "对象.pdf").as_uri() + "#page=2)\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual({i["code"] for i in json.loads(result.stdout)["issues"]}, {"yaml"})

    def test_invalid_or_empty_scope(self):
        self.write("有效.md", "# 有效\n")
        self.write("附件/文件.txt", "附件")
        for scope in ("../不存在", "附件"):
            with self.subTest(scope=scope):
                self.assertEqual(self.run_check("--scope", scope).returncode, 2)


if __name__ == "__main__":
    unittest.main()
