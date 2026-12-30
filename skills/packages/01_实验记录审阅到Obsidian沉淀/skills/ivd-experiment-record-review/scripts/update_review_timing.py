#!/usr/bin/env python3
"""Append or replace a measured review stage in timing.json."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("timing", type=Path)
    p.add_argument("stage")
    p.add_argument("--elapsed-ms", required=True, type=float)
    p.add_argument("--status", default="completed")
    args = p.parse_args()
    now = datetime.now(timezone.utc).isoformat()
    data = json.loads(args.timing.read_text(encoding="utf-8")) if args.timing.exists() else {
        "schema_version": "1.0", "run_id": "untracked", "stages": {}
    }
    data.setdefault("stages", {})[args.stage] = {
        "status": args.status, "elapsed_ms": args.elapsed_ms,
        "recorded_at": now,
    }
    data["last_updated_at"] = now
    data["total_measured_stage_ms"] = sum(
        float(x.get("elapsed_ms", 0)) for x in data["stages"].values()
        if isinstance(x, dict)
    )
    args.timing.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
