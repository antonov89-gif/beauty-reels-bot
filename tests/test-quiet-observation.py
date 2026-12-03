"""Transport-only staging: do not change strict runtime process guards."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('quiet', ROOT / 'scripts/stage-opencode-quiet-observation.py')
quiet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quiet)

FIXTURE = '''#!/usr/bin/env bash
set -eu
cat > "$TEST_DIR/run.sh" <<'SH'
set -eu
exec python3 -B "$1/controller.py" worker "$1/request.json"
SH
printf 'launch-ssh-closed\\n' >> "$TEST_DIR/trace"
for _ in $(seq 1 90); do
  printf 'result-ssh\\n' >> "$TEST_DIR/trace"
  exit
done
'''

class Tests(unittest.TestCase):
    def staged(self, directory):
        path = directory / 'dispatch.sh'
        path.write_text(FIXTURE)
        quiet.stage(path)
        return path

    def test_shell_syntax(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['bash', '-n', str(self.staged(Path(folder)))], check=True)

    def test_only_two_expected_transport_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            text = self.staged(Path(folder)).read_text()
            self.assertEqual(text.count('sleep 3'), 1)
            self.assertEqual(text.count('sleep 10'), 1)
            self.assertIn('exec python3 -B "$1/controller.py" worker "$1/request.json"', text)
            self.assertIn('for _ in $(seq 1 90); do', text)

    def test_runner_waits_without_ssh_and_launcher_delays_before_exec(self):
        import os
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sleep = root / 'sleep'
            sleep.write_text('#!/bin/sh\nprintf "sleep-%s\\n" "$1" >> "$TEST_DIR/trace"\n')
            sleep.chmod(0o700)
            python = root / 'python3'
            python.write_text('#!/bin/sh\nprintf "controller-exec\\n" >> "$TEST_DIR/trace"\n')
            python.chmod(0o700)
            env = dict(os.environ, TEST_DIR=folder, PATH=folder + ':' + os.environ['PATH'])
            subprocess.run(['bash', str(self.staged(root))], check=True, env=env)
            self.assertEqual((root/'trace').read_text().splitlines(),
                             ['launch-ssh-closed'] + ['sleep-10'] * 60 + ['result-ssh'])
            (root/'trace').write_text('')
            subprocess.run(['bash', str(root/'run.sh'), folder], check=True, env=env)
            self.assertEqual((root/'trace').read_text().splitlines(), ['sleep-3', 'controller-exec'])

    def test_repeated_staging_rejected_without_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.staged(Path(folder)); before = path.read_bytes()
            with self.assertRaises(ValueError): quiet.stage(path)
            self.assertEqual(path.read_bytes(), before)

    def test_unexpected_dispatch_rejected_without_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'dispatch.sh'; path.write_text(FIXTURE.replace('seq 1 90','seq 1 89'))
            before = path.read_bytes()
            with self.assertRaises(ValueError): quiet.stage(path)
            self.assertEqual(path.read_bytes(), before)

if __name__ == '__main__': unittest.main()
