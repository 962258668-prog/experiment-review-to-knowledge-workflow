import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from inspect_skill import inspect
from validate_proposal import validate
from verify_skill import verify


class ToolTests(unittest.TestCase):
    def test_inspect_and_verify_valid_skill(self):
        result = inspect(ROOT)
        self.assertEqual(result["frontmatter"]["name"], "skill-iteration-and-update")
        self.assertTrue(verify(ROOT)["ok"])

    def test_invalid_proposal_is_rejected(self):
        errors = validate({"proposal_id": "p1", "changes": []})
        self.assertTrue(errors)

    def test_valid_proposal(self):
        data = {
            "proposal_id": "p1",
            "target_skill": "test-skill",
            "changes": [{
                "candidate_id": "c1",
                "problem": "missing route",
                "evidence": ["obs-1"],
                "proposed_location": "skill",
                "proposed_change": "add route",
                "validation_method": "run case",
                "status": "proposed",
            }],
            "approved_by_user": False,
            "diff_confirmed_by_user": False,
        }
        self.assertEqual(validate(data), [])


if __name__ == "__main__":
    unittest.main()
