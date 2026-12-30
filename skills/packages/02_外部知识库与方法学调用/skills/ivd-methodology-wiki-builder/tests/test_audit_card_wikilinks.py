"""验证候选扫描、提及处链接与无效范围的行为。"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit_card_wikilinks.py"


class CardWikiLinkAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "卡片").mkdir()
        (self.root / "第3章.md").write_text(
            "---\nid: CH3\nnote_type: chapter_learning_note\nsource_ids: [S1]\nchapter: 3\n---\n"
            "# 第3章\n\n## §3.6.3 置信区间\n", encoding="utf-8"
        )
        self.card = self.root / "卡片" / "卡.md"
        self.write_card("算法见§3.6.3。")

    def write_card(self, body, reading=""):
        self.card.write_text(
            "---\nid: C1\nnote_type: knowledge_card\nsource_ids: [S1]\ncard_type: formula\n---\n"
            f"# 卡\n\n## 学习正文\n{body}\n\n## 来源与原文定位\n源。\n## 继续阅读\n{reading}\n",
            encoding="utf-8",
        )

    def command(self, *arguments):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPT), str(self.root), "--source-id", "S1", *arguments],
            capture_output=True, encoding="utf-8", check=False,
        )

    def report(self):
        result = self.command()
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_unlinked_mention_and_exact_anchor(self):
        report = self.report()
        self.assertEqual(report["scanned_cards"], 1)
        self.assertEqual(report["unlinked_reference_count"], 1)
        self.write_card("算法见 [[第3章#§3.6.3 置信区间]]。")
        self.assertEqual(self.report()["unlinked_reference_count"], 0)

    def test_reading_link_cannot_cover_body_mention(self):
        self.write_card("算法见§3.6.3。", "[[第3章#§3.6.3 置信区间]]")
        self.assertEqual(self.report()["unlinked_reference_count"], 1)

    def test_same_line_link_covers_plain_mention(self):
        self.write_card("算法见 §3.6.3（[[第3章#§3.6.3 置信区间|算法位置]]）。")
        self.assertEqual(self.report()["unlinked_reference_count"], 0)

    def test_nested_source_sections_and_hidden_content_are_excluded(self):
        self.write_card("<!--\n§3.6.3\n-->\n```text\n§3.6.3\n```\n`§3.6.3`", "### 来源细节\n§3.6.3")
        self.assertEqual(self.report()["unlinked_reference_count"], 0)

    def test_missing_target_is_candidate(self):
        self.write_card("算法见§4.6.3。")
        reference = self.report()["cards"][0]["references"][0]
        self.assertEqual(reference["status"], "target_missing")

    def test_invalid_scope_and_zero_match_are_errors(self):
        for scope in ("不存在", ".."):
            with self.subTest(scope=scope):
                self.assertEqual(self.command("--scope", scope).returncode, 2)
        (self.root / "空目录").mkdir()
        result = self.command("--scope", "空目录")
        self.assertEqual(result.returncode, 2)
        self.assertIn("没有可扫描", result.stderr)


if __name__ == "__main__":
    unittest.main()
