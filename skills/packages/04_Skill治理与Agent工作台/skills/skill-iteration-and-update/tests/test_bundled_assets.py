import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_asset_manifest.py"
sys.path.insert(0, str(ROOT / "scripts"))
from build_asset_manifest import compare, inventory


class BundledAssetTests(unittest.TestCase):
    def test_inventory_tracks_templates_and_standard_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sample"
            (root / "assets" / "templates").mkdir(parents=True)
            (root / "assets" / "standard-1.0.json").write_text('{"version":"1.0"}', encoding="utf-8")
            (root / "assets" / "templates" / "record.md").write_text("template", encoding="utf-8")
            (root / "references").mkdir()
            (root / "references" / "notes.md").write_text("not a companion asset", encoding="utf-8")
            result = inventory(root)
            self.assertEqual(set(result["assets"]), {"assets/standard-1.0.json", "assets/templates/record.md"})

    def test_changed_asset_requires_review_validation_and_approval(self):
        before = {"assets": {"gold": {"sha256": "a", "version": "1"}}}
        after = {"assets": {"gold": {"sha256": "b", "version": "2"}}}
        self.assertFalse(compare(before, after, {"assets": {"gold": {"decision": "synchronized"}}})["passed"])
        decision = {"assets": {"gold": {"decision": "synchronized", "rationale": "reviewed update", "reviewed": True, "validated": True, "approved": True}}}
        self.assertTrue(compare(before, after, decision)["passed"])

    def test_unchanged_asset_requires_matching_hash(self):
        before = {"assets": {"template": {"sha256": "a"}}}
        after = {"assets": {"template": {"sha256": "b"}}}
        decision = {"assets": {"template": {"decision": "unchanged", "rationale": "no change intended", "reviewed": True, "validated": True, "approved": True}}}
        self.assertIn("unchanged_asset_hash_differs:template", compare(before, after, decision)["errors"])

    def test_external_asset_hash_is_recorded_without_copying_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            skill = base / "skill"
            skill.mkdir()
            answer = base / "answer.json"
            answer.write_text('{"answer":42}', encoding="utf-8")
            config = base / "external.json"
            config.write_text(json.dumps({"assets": [{"id": "gold", "kind": "gold-standard", "path": str(answer), "version": "1.0"}]}), encoding="utf-8")
            result = inventory(skill, config)
            self.assertEqual(result["assets"]["gold"]["location"], str(answer.resolve()))
            self.assertNotIn('{"answer":42}', json.dumps(result))

    def test_cli_fails_when_companion_disposition_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            before, after, decisions = base / "before.json", base / "after.json", base / "decisions.json"
            before.write_text('{"assets":{"x":{"sha256":"1"}}}', encoding="utf-8")
            after.write_text('{"assets":{"x":{"sha256":"2"}}}', encoding="utf-8")
            decisions.write_text('{"assets":{}}', encoding="utf-8")
            run = subprocess.run([sys.executable, str(SCRIPT), "--compare", str(before), str(after), "--decisions", str(decisions)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 1)
            self.assertIn("missing_or_invalid_decision:x", run.stdout)


if __name__ == "__main__":
    unittest.main()
