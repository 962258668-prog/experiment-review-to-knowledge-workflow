#!/usr/bin/env python3
"""Create/update a small machine-readable state file for one experiment."""
import argparse, json
from pathlib import Path

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('path', type=Path); ap.add_argument('--set', action='append', default=[])
    args = ap.parse_args(); state = {}
    if args.path.exists(): state = json.loads(args.path.read_text(encoding='utf-8'))
    for item in args.set:
        if '=' not in item: raise SystemExit('--set 使用 key=value')
        key, value = item.split('=', 1)
        if value.lower() in ('true','false'): value = value.lower() == 'true'
        elif value.startswith('[') or value.startswith('{'): value = json.loads(value)
        state[key] = value
    args.path.parent.mkdir(parents=True, exist_ok=True)
    args.path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(state, ensure_ascii=False, indent=2))
if __name__ == '__main__': main()
