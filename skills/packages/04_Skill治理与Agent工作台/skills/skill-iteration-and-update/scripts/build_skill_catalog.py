"""Build the explicitly configured local skill inventory without touching repositories."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path


def git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(['git', '--no-optional-locks', '-C', str(root), *args],
                                capture_output=True, text=True, encoding='utf-8',
                                errors='replace', timeout=15)
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def link(label: str, path: Path) -> str:
    # Angle brackets allow Windows paths containing spaces in rendered Markdown.
    return f'[{label}](<{path.resolve().as_posix()}>)'


def cell(value: str) -> str:
    return value.replace('|', '\\|').replace('\n', ' ').replace('\r', ' ')


def metadata(path: Path) -> dict:
    text = path.read_text(encoding='utf-8-sig')
    result = {}
    if text.startswith('---'):
        for line in text.split('---', 2)[1].splitlines():
            if line and not line[0].isspace() and ':' in line:
                key, value = line.split(':', 1)
                if key in ('name', 'description'):
                    result[key] = value.strip().strip('\"\'')
    return result


def under(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def generate(config: dict) -> tuple[str, dict]:
    generated = datetime.now().astimezone().isoformat(timespec='seconds')
    own = {str(Path(p).resolve()).casefold() for p in config.get('managed_skill_paths', [])}
    repos = [Path(p).resolve() for p in config.get('repository_roots', [])]
    repos.sort(key=lambda p: len(p.parts), reverse=True)
    logs = Path(config['log_root']).resolve()
    seen = set()
    entries = []
    warnings = []
    for source in config['sources']:
        root = Path(source['root']).resolve()
        if not root.is_dir():
            warnings.append(f"未找到配置目录：{root}")
            continue
        skills = [root] if (root / 'SKILL.md').is_file() else sorted(
            (p for p in root.iterdir() if p.is_dir() and (p / 'SKILL.md').is_file()),
            key=lambda p: p.name.casefold())
        for directory in skills:
            key = str(directory).casefold()
            if key in seen:
                continue
            seen.add(key)
            source_key = source['id'] + '/' + directory.name
            data = metadata(directory / 'SKILL.md')
            managed = key in own
            repo = next((r for r in repos if managed and under(directory, r)), None)
            recent = None
            if repo:
                relative = directory.relative_to(repo).as_posix()
                recent = git(repo, 'log', '-1', '--format=%h %cs %s', '--', relative)
            records = []
            log_dir = logs / (directory.name if source['id'] == 'user' else source['id'] + '--' + directory.name)
            if log_dir.is_dir():
                for path in log_dir.glob('*/git-record.json'):
                    try:
                        record = json.loads(path.read_text(encoding='utf-8-sig'))
                        if record.get('target_skill') == directory.name and record.get('source_key') == source_key:
                            datetime.fromisoformat(record['recorded_at'])
                            records.append((record['recorded_at'], path, record))
                    except (ValueError, OSError, KeyError):
                        warnings.append(f'未解析迭代记录：{path}')
            records.sort(key=lambda item: datetime.fromisoformat(item[0]).timestamp(), reverse=True)
            latest = records[0] if records else None
            entries.append({
                'source': source['label'], 'source_key': source_key, 'name': data.get('name', directory.name),
                'directory_name': directory.name, 'path': str(directory),
                'description': data.get('description', ''), 'managed': managed,
                'repository': str(repo) if repo else None, 'git_latest': recent,
                'skill_sha256': hashlib.sha256((directory / 'SKILL.md').read_bytes()).hexdigest(),
                'log_directory': str(log_dir), 'record_count': len(records),
                'latest_record': str(latest[1]) if latest else None,
                'latest_record_at': latest[0] if latest else None,
                'latest_git_status': latest[2].get('repositories', []) if latest else [],
            })
    lines = ['# 本机技能目录与迭代日志总览', '', f'刷新时间：{generated}', '',
             '这是已配置目录的安装快照；不代表实际使用频率或本会话可调用范围。自有纳管范围以用户确认清单为准。', '',
             f"共 {len(entries)} 个技能目录，其中 {sum(e['managed'] for e in entries)} 个已选定纳管。", '',
             f"本机配置：{link('目录配置', Path(config['_config_path']))}；外部日志：{link('迭代日志根目录', logs)}。", '']
    for source in config['sources']:
        group = [e for e in entries if e['source_key'].startswith(source['id'] + '/')]
        if not group:
            continue
        lines += ['## ' + source['label'], '',
                  '| 技能与目录 | 纳管 | 最近本地 Git 文件提交 | 迭代日志 |',
                  '| --- | --- | --- | --- |']
        for entry in group:
            directory = Path(entry['path'])
            log = link(f"{entry['record_count']} 批；最近 {entry['latest_record_at']}", Path(entry['latest_record'])) if entry['latest_record'] else '未登记'
            recent = cell(entry['git_latest']) if entry['git_latest'] else ('无提交或未跟踪' if entry['managed'] else '未纳入本清单的管理范围')
            lines.append('| ' + link(cell(entry['name']), directory / 'SKILL.md') + ' | ' +
                         ('自有/自维护，已选定' if entry['managed'] else '仅浏览') + ' | ' + recent + ' | ' + log + ' |')
        lines.append('')
    lines += ['## 仓库与说明', '']
    for repo in repos:
        lines.append('- ' + link(str(repo), repo))
    lines += ['', 'Git 一栏只表示该目录最近被保存的文件版本；迭代记录另行说明验证、批准及部署。未登记日志不等于从未修改。',
              '系统/插件版本由原安装机制管理；本清单不授予修改或分发许可。', '']
    if warnings:
        lines += ['## 待核对项', ''] + ['- ' + cell(w) for w in warnings] + ['']
    return '\n'.join(lines), {'generated_at': generated, 'entries': entries, 'warnings': warnings}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding='utf-8-sig'))
    config['_config_path'] = str(args.config.resolve())
    markdown, inventory = generate(config)
    for key, content in (('output_markdown', markdown),
                         ('output_json', json.dumps(inventory, ensure_ascii=False, indent=2))):
        output = Path(config[key])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding='utf-8')
    print(json.dumps({'entries': len(inventory['entries']), 'managed': sum(e['managed'] for e in inventory['entries']),
                      'warnings': inventory['warnings'], 'output': config['output_markdown']}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
