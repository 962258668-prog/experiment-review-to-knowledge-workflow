#!/usr/bin/env python3
"""Validate only the explicit current-batch registration manifest."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
from typing import Any
import yaml

def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def frontmatter(p: Path) -> dict[str, Any]:
    if p.suffix.lower() != '.md': return {}
    text = p.read_text(encoding='utf-8-sig')
    if not text.startswith('---'): return {}
    parts = text.split('---', 2)
    value = yaml.safe_load(parts[1]) if len(parts) >= 3 else {}
    return value if isinstance(value, dict) else {}

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', required=True, type=Path)
    ap.add_argument('--post-publish', action='store_true')
    args = ap.parse_args()
    m = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    vault = Path(m['vault_path']).resolve()
    project = Path(m.get('project_directory') or vault).resolve()
    issues = []
    for item in m.get('assets', []):
        src = Path(item['source_path']).resolve()
        if not src.is_file(): issues.append({'code':'source_missing','path':str(src)}); continue
        actual = sha256(src)
        if actual.casefold() != str(item['sha256']).casefold(): issues.append({'code':'source_hash_changed','path':str(src)})
        data = frontmatter(src)
        expected = item.get('expected_status')
        if expected and data and data.get('status') != expected: issues.append({'code':'source_status_mismatch','path':str(src),'expected':expected,'actual':data.get('status')})
        if args.post_publish:
            dst = (project / item['canonical_path']).resolve()
            try: dst.relative_to(project)
            except ValueError: issues.append({'code':'target_outside_vault','path':str(dst)}); continue
            if not dst.is_file(): issues.append({'code':'target_missing','path':str(dst)}); continue
            if sha256(dst) != actual: issues.append({'code':'target_hash_mismatch','source':str(src),'target':str(dst)})
    result = {'schema':'ivd-current-batch-registration-validation-v1','passed':not issues,'manifest':str(args.manifest.resolve()),'batch_id':m.get('batch_id'),'asset_count':len(m.get('assets',[])),'post_publish':args.post_publish,'issue_count':len(issues),'issues':issues,'scope':'manifest_only'}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not issues else 1
if __name__ == '__main__': raise SystemExit(main())
