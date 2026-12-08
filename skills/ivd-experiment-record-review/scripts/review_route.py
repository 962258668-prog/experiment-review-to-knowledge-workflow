#!/usr/bin/env python3
"""Choose the smallest safe experiment-review route from manifest state."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("--requested", choices=("auto", "first_review", "cached_review", "fact_correction", "data_only_check"), default="auto")
    p.add_argument("--changed-field", action="append", default=[])
    args = p.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if args.requested != "auto":
        mode = args.requested
        reason = "user_requested"
    elif args.changed_field:
        mode = "fact_correction"
        reason = "changed_fields_present"
    elif manifest.get("review_mode") == "first_review" and manifest.get("cache_hit") is not True:
        mode = "first_review"
        reason = "manifest_records_first_review"
    elif manifest.get("cache_hit") is True or manifest.get("cache_status") == "valid":
        mode = "cached_review"
        reason = "validated_cache"
    else:
        mode = "first_review"
        reason = "no_validated_cache"
    result = {
        "schema_version": "1.0",
        "review_mode": mode,
        "reason": reason,
        "changed_fields": args.changed_field,
        "full_read_required": mode == "first_review",
        "full_literature_review_required": mode == "first_review",
        "incremental_recalculation": mode in {"cached_review", "fact_correction", "data_only_check"},
        "manifest": str(args.manifest.resolve()),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
