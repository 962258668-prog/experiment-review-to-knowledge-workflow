"""Regression tests for the summary-section ledger auditor."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit_section_summaries.py"


class SummaryAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.vault = self.root / "vault"
        self.vault.mkdir()
        self.ledger = self.root / "ledger.json"

    def write_ledger(self, rows):
        self.ledger.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    def run_audit(self, expected_count=None):
        command = [sys.executable, "-X", "utf8", str(SCRIPT), str(self.vault), "--ledger", str(self.ledger), "--format", "json"]
        if expected_count is not None:
            command.extend(["--expected-count", str(expected_count)])
        return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)

    def row(self, path="学习/第1章.md", line=8, level=3):
        return {"path": path, "section": "§1.1 范围", "formal_summary_line": line,
                "summary_level": level, "summary": "本节总结适用范围及边界。"}

    def test_valid_summary_and_link(self):
        note = self.vault / "学习" / "第1章.md"
        note.parent.mkdir()
        note.write_text("# 第1章\n\n## §1.1 范围\n\n正文。\n\n### 内容总结与相关知识\n\n总结适用范围及边界。\n\n- [[知识卡]]\n\n## 下一节\n", encoding="utf-8")
        self.write_ledger([self.row()])
        before = {path: path.read_bytes() for path in self.vault.rglob("*") if path.is_file()}
        result = self.run_audit(expected_count=1)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["checked"], 1)
        self.assertEqual(before, {path: path.read_bytes() for path in self.vault.rglob("*") if path.is_file()})

    def test_existing_summary_without_ledger_excerpt_is_valid(self):
        note = self.vault / "学习" / "第1章.md"
        note.parent.mkdir()
        note.write_text("# 第1章\n\n## §1.1 范围\n\n正文。\n\n### 内容总结与相关知识\n\n总结适用范围及边界。\n", encoding="utf-8")
        row = self.row()
        row.pop("summary")
        self.write_ledger([row])
        result = self.run_audit(expected_count=1)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["checked"], 1)

    def test_missing_heading_is_reported(self):
        note = self.vault / "学习" / "第1章.md"
        note.parent.mkdir()
        note.write_text("# 第1章\n\n## §1.1 范围\n\n正文。\n\n### 原有导航\n\n内容。\n", encoding="utf-8")
        self.write_ledger([self.row()])
        data = json.loads(self.run_audit().stdout)
        self.assertIn("summary-heading", {issue["code"] for issue in data["issues"]})

    def test_empty_or_link_only_summary_is_reported(self):
        note = self.vault / "学习" / "第1章.md"
        note.parent.mkdir()
        note.write_text("# 第1章\n\n## §1.1 范围\n\n正文。\n\n### 内容总结与相关知识\n\n- [[知识卡]]\n", encoding="utf-8")
        self.write_ledger([self.row()])
        data = json.loads(self.run_audit().stdout)
        self.assertIn("summary-empty", {issue["code"] for issue in data["issues"]})

    def test_count_and_path_escape_are_reported(self):
        self.write_ledger([self.row(path="../outside.md")])
        data = json.loads(self.run_audit(expected_count=2).stdout)
        self.assertEqual({issue["code"] for issue in data["issues"]}, {"count-mismatch", "path-outside-vault"})


if __name__ == "__main__":
    unittest.main()
