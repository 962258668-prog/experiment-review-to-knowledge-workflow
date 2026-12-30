#!/usr/bin/env python3
"""Compile a reusable source-cell layout manifest from a reviewed workbook pair."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_raw_to_deliverable_coverage import excel_copy
from experiment_adapters import compile_manifest
from process_calibration_qc import TencentXlsxReader


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--reviewed", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    raw_copy, temporary = excel_copy(args.raw)
    try:
        manifest = compile_manifest(
            TencentXlsxReader(raw_copy),
            TencentXlsxReader(args.reviewed),
            args.raw,
            args.reviewed,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "status": "passed",
            "output": str(args.output),
            "adapter_count": manifest["adapter_count"],
            "total_records": manifest["total_records"],
            "ambiguous_value_rows_resolved": sum(
                item["ambiguous_value_rows_resolved"] for item in manifest["adapters"]
            ),
        }, ensure_ascii=False, indent=2))
        return 0
    finally:
        if temporary:
            raw_copy.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
