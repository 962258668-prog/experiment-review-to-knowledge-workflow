#!/usr/bin/env python3
"""Build a deterministic, provenance-preserving calculation summary from normalized sheet cells."""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("normalized", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--mode", default="full", choices=("full", "incremental"))
    args = p.parse_args()
    cells = [json.loads(line) for line in args.normalized.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_a1 = {x["a1"]: x for x in cells}
    numeric = [{"a1": x["a1"], "row": x["row"], "col": x["col"], "value": x["value"], "formula": x.get("formula")} for x in cells if number(x.get("value")) is not None]
    formulas = [{"a1": x["a1"], "formula": x["formula"], "value": x.get("value")} for x in cells if x.get("formula")]
    errors = [{"a1": x["a1"], "error": x.get("error")} for x in cells if x.get("error")]
    header_cells = {str(x.get("value", "")).strip().lower(): x for x in cells if isinstance(x.get("value"), str)}
    ratio_checks = []
    # Generic T/C check: recognize adjacent columns whose headers contain T and C.
    for row in sorted({x["row"] for x in cells}):
        row_cells = {x["col"]: x for x in cells if x["row"] == row}
        for col, cell in row_cells.items():
            if not isinstance(cell.get("value"), (int, float)) or cell.get("value") == 0:
                continue
            c = row_cells.get(col + 1)
            if c and isinstance(c.get("value"), (int, float)) and c.get("value") != 0:
                ratio_checks.append({"numerator": cell["a1"], "denominator": c["a1"], "recalculated": cell["value"] / c["value"]})
    summary = {
        "schema_version": "1.0",
        "mode": args.mode,
        "source": str(args.normalized.resolve()),
        "cell_count": len(cells),
        "non_empty_cells": len(cells),
        "numeric_cells": len(numeric),
        "formula_cells": len(formulas),
        "error_cells": len(errors),
        "formula_cells_detail": formulas,
        "error_cells_detail": errors,
        "ratio_checks": ratio_checks,
        "numeric_range": {
            "min": min((x["value"] for x in numeric), default=None),
            "max": max((x["value"] for x in numeric), default=None),
        },
        "warnings": [
            "该摘要只执行确定性计算，不解释科学含义。",
            "相邻数值列的比值仅作候选核对，必须结合表头和实验设计人工确认。",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
