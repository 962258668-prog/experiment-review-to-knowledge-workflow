import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from audit_standard_links import build_report
from validate_vault import Vault


class StandardCrossLinkAudit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def note(self, title, note_id, unit, body, source="STD-S01",
             note_type="chapter_learning_note"):
        path = self.root / f"{title}.md"
        chapter = f"chapter: {unit}\n" if unit is not None else ""
        path.write_text(f"---\nid: {note_id}\ntitle: {title}\nnote_type: {note_type}\n"
                        f"source_ids: [{source}]\n{chapter}---\n\n{body}\n", encoding="utf-8")
        return path

    def report(self, expected, required=()):
        vault = Vault(self.root, [])
        vault.index()
        return build_report(vault, "STD-S01", expected, required)

    def test_complete_inventory_and_exact_anchor(self):
        self.note("方法", "STD-CH01", 1, "## 正文\n参考 §2.1中的公式。\n\n- [[计算#§2.1 处理]]")
        self.note("计算", "STD-CH02", 2, "## §2.1 处理")
        self.note("无编号说明", "STD-SUP", None, "## 说明", note_type="source_supplement_note")
        out = self.report(["CH1", "CH2"], ["STD-SUP"])
        self.assertTrue(out["full_inventory_matches"])
        self.assertTrue(out["existing_cross_unit_links"][0]["anchor_valid"])
        self.assertEqual(out["textual_candidates"][0]["status"], "covered_in_section")

    def test_wrong_or_missing_anchor_does_not_cover_reference(self):
        self.note("方法", "STD-CH01", 1, "## 正文\n查 §2.1。\n- [[计算#§2.1 不存在]]\n- [[计算#§2.10 处理]]")
        self.note("计算", "STD-CH02", 2, "## §2.10 处理")
        out = self.report(["CH1", "CH2"])
        self.assertEqual([x["anchor_valid"] for x in out["existing_cross_unit_links"]], [False, True])
        self.assertEqual(out["textual_candidates"][0]["status"], "review_candidate")

    def test_missing_appendices_and_supplement_fail_complete_gate(self):
        old = self.note("方法", "STD-CH01", 1, "## 正文\n数据在附录 A、B。")
        saved = old.read_bytes()
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "audit_standard_links.py"),
                            str(self.root), "--source-id", "STD-S01", "--expected", "CH1,APP-A,APP-B",
                            "--required-note", "STD-SUP", "--complete"], capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, 1, p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(out["missing_units"], ["APP-A", "APP-B"])
        self.assertFalse(out["required_notes"]["STD-SUP"]["found"])
        self.assertEqual([(x["to"], x["status"]) for x in out["textual_candidates"]],
                         [("APP-A", "target_pending"), ("APP-B", "target_pending")])
        self.assertEqual(old.read_bytes(), saved)

    def test_unrelated_source_and_code_do_not_become_matching_units(self):
        self.note("方法", "STD-CH01", 1, "## 正文\n[[无关]]\n\n```md\n见附录 A。\n```\n%%第2章%%")
        self.note("无关", "OTHER-CH02", 2, "## 正文", source="OTHER-S01")
        self.note("无编号说明", "STD-SUP", None, "## 说明",
                  source="OTHER-S01", note_type="source_supplement_note")
        out = self.report(["CH1"], ["STD-SUP"])
        self.assertTrue(out["unit_inventory_matches"])
        self.assertFalse(out["full_inventory_matches"])
        self.assertEqual(out["textual_candidates"], [])
        self.assertEqual(out["existing_cross_unit_links"], [])

    def test_duplicate_unit_and_missing_number_are_flagged(self):
        self.note("甲", "STD-CH01", 1, "## 正文")
        self.note("乙", "STD-CH02", 1, "## 正文")
        self.note("丙", "STD-CH03", None, "## 正文")
        out = self.report(["CH1"])
        self.assertEqual(out["ambiguous_units"], ["CH1"])
        self.assertEqual(out["invalid_unit_notes"], ["丙.md"])
        self.assertFalse(out["full_inventory_matches"])


if __name__ == "__main__":
    unittest.main()
