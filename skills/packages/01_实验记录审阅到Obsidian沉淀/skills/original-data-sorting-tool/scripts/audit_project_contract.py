#!/usr/bin/env python3
"""Audit cross-experiment sorting/import mapping and shared ELISA contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from common_experiment_pipeline import audit_project_contract, common_contract
from process_calibration_qc import TencentXlsxReader


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    reader = TencentXlsxReader(args.workbook)
    report = {
        "workbook": str(args.workbook),
        "common_contract": common_contract(),
        "audit": audit_project_contract(reader),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["audit"]["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
