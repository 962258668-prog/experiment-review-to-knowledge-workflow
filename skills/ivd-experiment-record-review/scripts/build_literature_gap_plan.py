#!/usr/bin/env python3
"""Create a bounded literature-search plan from explicit evidence gaps."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


DEFAULT_QUERIES = {
    "rpa_mechanism": "recombinase polymerase amplification mechanism",
    "lateral_flow_matrix": "lateral flow assay matrix viscosity pH interference",
    "amplification_inhibitors": "recombinase polymerase amplification sample inhibitors",
    "sample_preparation": "nucleic acid amplification sample preparation inhibitors",
}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--gap", action="append", default=[], help="evidence-gap key; repeatable")
    p.add_argument("--max-topics", type=int, default=4)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    gaps = args.gap or ["rpa_mechanism"]
    selected = []
    for key in gaps:
        if key in DEFAULT_QUERIES and key not in [x["gap"] for x in selected]:
            selected.append({"gap": key, "query": DEFAULT_QUERIES[key], "max_results": 5})
    selected = selected[: max(1, args.max_topics)]
    plan = {
        "schema_version": "1.0",
        "strategy": "gap_driven",
        "max_topics": args.max_topics,
        "parallelizable": True,
        "topics": selected,
        "unrecognized_gaps": [x for x in gaps if x not in DEFAULT_QUERIES],
        "instruction": "仅检索支撑当前判断所需的证据；未找到直接证据时降级为类比证据或待验证推测。",
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
