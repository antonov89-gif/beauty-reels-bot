import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('passive', Path(__file__).with_name('final_verify.py'))
passive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(passive)


class PassiveHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.backup, self.live = self.root / 'backup.db', self.root / 'live.db'
        for path in (self.backup, self.live):
            with sqlite3.connect(path) as db:
                for table in ('session', 'message', 'part', 'session_message', 'session_input'):
                    db.execute(f'CREATE TABLE {table} (id TEXT PRIMARY KEY, session_id TEXT, message_id TEXT, data TEXT)')
                    db.execute(f'INSERT INTO {table} VALUES (?, ?, ?, ?)', (table + '1', 's1', 'm1', 'original'))
                db.execute('CREATE TABLE todo (session_id TEXT, position INTEGER, data TEXT, PRIMARY KEY (session_id, position))')
                db.execute("INSERT INTO todo VALUES ('s1',0,'old')")
                db.execute('CREATE TABLE session_context_epoch (session_id TEXT PRIMARY KEY, data TEXT)')
                db.execute("INSERT INTO session_context_epoch VALUES ('s1','old')")

    def test_new_history_does_not_hide_changes_to_old_history(self):
        with sqlite3.connect(self.live) as db:
            db.execute("INSERT INTO session VALUES ('s2','s2','m2','new')")
            db.execute("INSERT INTO message VALUES ('m2','s1','m2','new message')")
            db.execute("UPDATE session SET data='updated' WHERE id='session1'")
            db.execute("UPDATE part SET data='changed' WHERE id='part1'")
            db.execute("UPDATE todo SET data='finished' WHERE session_id='s1'")
        delta = passive.history_delta(self.backup, self.live)
        self.assertEqual(delta['session']['current'], 2)
        self.assertEqual(delta['message']['current'], 2)
        self.assertEqual(delta['session']['missing_ids'], 0)
        self.assertEqual(delta['session']['changed_rows_unclassified'], 1)
        self.assertEqual(delta['part']['changed_rows_unclassified'], 1)
        self.assertEqual(delta['todo']['changed_rows_unclassified'], 1)

    def test_missing_and_reparented_history_are_detected(self):
        with sqlite3.connect(self.live) as db:
            db.execute("DELETE FROM message WHERE id='message1'")
            db.execute("UPDATE part SET message_id='different' WHERE id='part1'")
        delta = passive.history_delta(self.backup, self.live)
        self.assertEqual(delta['message']['missing_ids'], 1)
        self.assertEqual(delta['part']['changed_parent_links'], 1)

    def test_schema_drift_fails_closed(self):
        with sqlite3.connect(self.live) as db:
            db.execute('ALTER TABLE part ADD COLUMN unknown TEXT')
        with self.assertRaises(ValueError):
            passive.history_delta(self.backup, self.live)

    def test_memory_addition_and_content_change_are_distinct_from_loss(self):
        import hashlib
        path = self.root / 'memory'
        path.mkdir()
        (path / 'a').write_text('old')
        old = {'files': {'a': {'sha256': hashlib.sha256(b'old').hexdigest(), 'link': None}}, 'link': None}
        (path / 'a').write_text('new')
        (path / 'added').write_text('new')
        result = passive.snapshot_files(old, path)
        self.assertEqual((result['missing'], result['content_changed']), (0, 1))
        (path / 'a').unlink()
        self.assertEqual(passive.snapshot_files(old, path)['missing'], 1)

    def test_unexpected_symlink_is_not_followed(self):
        path = self.root / 'memory'
        path.mkdir()
        (path / 'a').symlink_to('/etc/passwd')
        old = {'files': {'a': {'sha256': 'irrelevant', 'link': None}}, 'link': None}
        result = passive.snapshot_files(old, path)
        self.assertEqual(result['link_changed'], 1)
        self.assertEqual(result['files'], 0)

    def test_managed_selection_checks_installed_hash_and_original_links(self):
        import hashlib
        import os
        guardian = self.root / '.local/bin/opencode-guardian.sh'
        policy = self.root / '.local/share/opencode-managed/policy.json'
        original = self.root / 'npm-original'
        guardian.parent.mkdir(parents=True)
        policy.parent.mkdir(parents=True)
        for path in (guardian, policy, original):
            path.write_text('known')
        os.link(original, self.root / 'npm-original-second-link')
        def entry(path):
            info = path.stat()
            return {'path': str(path), 'after': hashlib.sha256(b'known').hexdigest(),
                    'uid': info.st_uid, 'gid': info.st_gid, 'mode': info.st_mode & 0o7777}
        info = original.stat()
        journal = {'managed_selection': [entry(guardian), entry(policy)],
                   'npm_original': {'path': str(original), 'sha256': hashlib.sha256(b'known').hexdigest(),
                                    'uid': info.st_uid, 'gid': info.st_gid,
                                    'mode': info.st_mode & 0o7777, 'nlink': 2}}
        result = passive.managed_selection(journal, self.root)
        self.assertTrue(all(row['hash_matches_installed'] and row['metadata_matches_installed'] for row in result.values()))
        policy.write_text('changed')
        self.assertFalse(passive.managed_selection(journal, self.root)['policy']['hash_matches_installed'])

    def test_startup_log_reports_markers_without_log_contents(self):
        path = self.root / '.local/state/opencode-startup/container.log'
        path.parent.mkdir(parents=True)
        path.write_text('Запуск: secret\nOK: OpenCode запущен и отвечает JSON\nOK: Basic auth активен\n')
        result = passive.startup_evidence(self.root)
        log = result['logs'][str(path)]
        self.assertEqual(log['guardian_launch_markers'], 1)
        self.assertEqual(log['guardian_ready_markers'], 1)
        self.assertEqual(log['guardian_auth_markers'], 1)
        self.assertNotIn('secret', repr(result))

    def test_workflow_checks_availability_and_uses_only_tested_guarded_client(self):
        workflow = Path(__file__).with_name('workflow.yml')
        if not workflow.exists():
            workflow = Path(__file__).resolve().parents[2] / '.github/workflows/opencode-passive-final-verification.yml'
        text = workflow.read_text()
        executable = '\n'.join(line for line in text.splitlines() if not line.strip().startswith('#'))
        self.assertIn('gh api "/user/codespaces/$CODESPACE_NAME" --jq .state', executable)
        self.assertNotIn('ensure-available', executable)
        self.assertNotIn('gh codespace ssh -c', executable)
        self.assertNotIn('ssh-ready', executable)
        self.assertIn('TestPassiveNoStart', executable)
        self.assertIn('2660a9780516e9eb66640617898ac9c9bcf920c5f3a590f7e57c6af90a161094', executable)
        self.assertEqual(executable.count('"$RUNNER_TEMP/gh-passive" codespace ssh'), 2)
        self.assertLess(executable.index('if [ "$state" != Available ]'), executable.index('"$RUNNER_TEMP/gh-passive" codespace ssh'))


if __name__ == '__main__':
    unittest.main()
