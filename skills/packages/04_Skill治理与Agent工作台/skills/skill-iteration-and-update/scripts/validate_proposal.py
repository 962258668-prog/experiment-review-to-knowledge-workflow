#!/usr/bin/env python3
"""Validate a ChangeProposal JSON before it is staged."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REQUIRED_TOP = {"proposal_id", "target_skill", "changes", "approved_by_user", "diff_confirmed_by_user"}
LOCATIONS = {"skill", "reference", "script", "asset", "test", "no_change"}
STATUSES = {"proposed", "approved", "rejected", "implemented", "validated"}


def validate(data: dict) -> list[str]:
    errors = [f"missing top-level field: {key}" for key in sorted(REQUIRED_TOP - data.keys())]
    if not isinstance(data.get("changes"), list) or not data.get("changes"):
        errors.append("changes must be a non-empty list")
        return errors
    for index, change in enumerate(data["changes"]):
        prefix = f"changes[{index}]"
        for key in ("candidate_id", "problem", "proposed_location", "proposed_change", "validation_method"):
            if not change.get(key):
                errors.append(f"{prefix}: missing {key}")
        if change.get("proposed_location") not in LOCATIONS:
            errors.append(f"{prefix}: invalid proposed_location")
        if change.get("status") and change["status"] not in STATUSES:
            errors.append(f"{prefix}: invalid status")
        if not isinstance(change.get("evidence", []), list):
            errors.append(f"{prefix}: evidence must be a list")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("proposal", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.proposal.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"INVALID: cannot read JSON: {exc}")
        return 2
    errors = validate(data)
    if errors:
        print("INVALID")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print("VALID: change proposal schema passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
