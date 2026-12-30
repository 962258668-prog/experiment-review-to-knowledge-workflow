"""Inventory behavior on isolated repositories and real record formats."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_skill_catalog import generate


class CatalogTests(unittest.TestCase):
    def test_managed_repository_and_latest_record(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            skill = root / 'skills' / 'sample'
            skill.mkdir(parents=True)
            (skill / 'SKILL.md').write_text('---\nname: sample\ndescription: Test skill\n---\n', encoding='utf-8')
            repo = skill.parent
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            subprocess.run(['git', '-C', str(repo), 'add', 'sample/SKILL.md'], check=True)
            subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Test', '-c', 'user.email=test@localhost',
                            '-c', 'commit.gpgsign=false', 'commit', '-qm', 'baseline'], check=True)
            logs = root / 'logs'
            for batch, date in [('old', '2026-11-10T10:00:00+08:00'), ('new', '2026-11-11T10:00:00+08:00')]:
                p = logs / 'sample' / batch / 'git-record.json'
                p.parent.mkdir(parents=True)
                p.write_text(json.dumps({'target_skill': 'sample', 'source_key': 'user/sample',
                                         'recorded_at': date, 'repositories': []}), encoding='utf-8')
            cfg = {'sources': [{'id': 'user', 'label': 'User', 'root': str(repo)}],
                   'managed_skill_paths': [str(skill)], 'repository_roots': [str(repo)],
                   'log_root': str(logs), '_config_path': str(root / 'config.json')}
            md, data = generate(cfg)
            entry = data['entries'][0]
            self.assertTrue(entry['managed'])
            self.assertIn('baseline', entry['git_latest'])
            self.assertEqual(entry['record_count'], 2)
            self.assertEqual(Path(entry['latest_record']).parent.name, 'new')
            self.assertEqual(entry['repository'], str(repo.resolve()))
            self.assertIn('sample', md)

    def test_browse_only_missing_source_and_no_fabricated_logs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            skill = root / 'third-party'
            skill.mkdir()
            (skill / 'SKILL.md').write_text('---\nname: third-party\ndescription: Example\n---\n', encoding='utf-8')
            cfg = {'sources': [{'id': 'plugin', 'label': 'Plugin', 'root': str(skill)},
                               {'id': 'missing', 'label': 'Missing', 'root': str(root / 'absent')}],
                   'managed_skill_paths': [], 'repository_roots': [str(root)],
                   'log_root': str(root / 'logs'), '_config_path': str(root / 'config.json')}
            _, data = generate(cfg)
            entry = data['entries'][0]
            self.assertFalse(entry['managed'])
            self.assertIsNone(entry['repository'])
            self.assertIsNone(entry['latest_record'])
            self.assertEqual(entry['record_count'], 0)
            self.assertEqual(len(data['warnings']), 1)
            self.assertEqual(list(skill.iterdir()), [skill / 'SKILL.md'])


if __name__ == '__main__':
    unittest.main()
