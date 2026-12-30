#!/usr/bin/env python3
"""Validate a batch at source, or strictly from the delivered project after publication."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import yaml

from build_registration_manifest import CARD_DIRS, frontmatter
from portable_attachments import canonical, check_format, check_links, copy_original, digest, target

FOLDERS = {
    "HND_JSON": "03_交付包_handoff/已确认发布",
    "HND": "03_交付包_handoff/已确认发布",
    "RAW": "02_原始资料_raw/实验记录",
    **CARD_DIRS,
}


def validate(m, args, issues):
    if m.get("schema") != "ivd-current-batch-registration-v1" or not m.get("assets"):
        raise ValueError("empty_or_unknown_manifest")
    if args.post_publish and args.project_root:
        project = args.project_root.resolve()
    else:
        vault = Path(m["vault_path"]).resolve()
        project = Path(m.get("project_directory") or vault).resolve()
        if not project.is_relative_to(vault):
            raise ValueError("project_outside_vault")
        if args.copy_attachments and (not args.project_root or project != args.project_root.resolve()):
            raise ValueError("unapproved_project")
    if not project.is_dir():
        raise ValueError(f"project_missing: {project}")
    if not args.post_publish:
        if not all(str(m.get(k) or "").strip() for k in ("batch_id","write_scope","approved_by","approval_scope")):
            raise ValueError("approval_required")
        files = m["source_files"]
        supplied = [files["package_json"], files["handoff_markdown"], *files["raw_source_files"], *files["card_files"]]
        if supplied != [a["source_path"] for a in m["assets"] if a["asset_type"] != "ATTACHMENT"]:
            raise ValueError("source_list_mismatch")
    refs = {a["canonical_path"]: set() for a in m["assets"]
            if a["asset_type"] != "ATTACHMENT" and a["canonical_path"].lower().endswith(".md")}
    for item in m["assets"]:
        if item["asset_type"] == "ATTACHMENT":
            if not item.get("referring_notes"):
                raise ValueError("unreferenced_attachment")
            for note in item["referring_notes"]:
                refs[note].add(item["canonical_path"])
    pending, seen = [], set()
    for item in m["assets"]:
        kind, relative, expected = item["asset_type"], item["canonical_path"], item["sha256"].lower()
        try:
            dst = target(project, relative)
            if dst in seen:
                raise ValueError("duplicate_destination")
            seen.add(dst)
            path = dst if args.post_publish else Path(item["source_path"]).resolve()
            if not path.is_file():
                raise ValueError("target_missing" if args.post_publish else "source_missing")
            if digest(path) != expected:
                raise ValueError("target_hash_mismatch" if args.post_publish else "source_hash_changed")
            if kind == "ATTACHMENT":
                if relative != canonical(path, expected):
                    raise ValueError("attachment_path_mismatch")
                check_format(path)
                if not args.post_publish:
                    if dst.exists() and (not dst.is_file() or digest(dst) != expected):
                        raise ValueError("attachment_collision")
                    pending.append((path, dst, expected))
                continue
            if relative != f"{FOLDERS[kind]}/{path.name}":
                raise ValueError("asset_path_mismatch")
            if kind == "HND_JSON":
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            else:
                data = frontmatter(path)
                check_links(path.read_text(encoding="utf-8-sig"), relative, refs[relative])
            if "review_version" in data and (not isinstance(data["review_version"], str) or not data["review_version"].strip()):
                raise ValueError("review_version_text_required")
            if item.get("expected_status") and data.get("status") != item["expected_status"]:
                raise ValueError("target_status_mismatch" if args.post_publish else "source_status_mismatch")
        except (OSError, ValueError, yaml.YAMLError) as e:
            issues.append({"code": str(e).split(":")[0], "path": relative, "detail": str(e)})
    if args.copy_attachments and not issues:
        for src, dst, expected in pending:
            copy_original(src, dst, expected)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", required=True, type=Path)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--post-publish", action="store_true")
    mode.add_argument("--copy-attachments", action="store_true", help="Internal approved publisher commit phase")
    ap.add_argument("--project-root", type=Path)
    args = ap.parse_args()
    if args.project_root and not (args.post_publish or args.copy_attachments):
        ap.error("项目路径仅允许在交付后重新定位")
    m, issues = {}, []
    try:
        m = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        validate(m, args, issues)
    except (OSError, KeyError, TypeError, ValueError) as e:
        issues.append({"code": "invalid_batch", "detail": str(e)})
    result = {"schema": "ivd-current-batch-registration-validation-v1", "passed": not issues,
              "manifest": str(args.manifest.resolve()), "batch_id": m.get("batch_id"),
              "asset_count": len(m.get("assets", [])), "post_publish": args.post_publish,
              "issue_count": len(issues), "issues": issues, "scope": "manifest_only"}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
