import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
spec = importlib.util.spec_from_file_location('guardian', Path(__file__).resolve().parents[1] / 'scripts/opencode-guardian-safe.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

class GuardianTests(unittest.TestCase):
    def test_existing_server_never_restarted(self):
        with patch.object(g, 'read_env', return_value={'OPENCODE_SERVER_PASSWORD':'p'}), patch.object(g, 'health', return_value=True), patch.object(g.subprocess, 'Popen') as spawn:
            g.tick(); spawn.assert_not_called()

    def test_busy_port_never_killed_or_started(self):
        with patch.object(g, 'read_env', return_value={'OPENCODE_SERVER_PASSWORD':'p'}), patch.object(g, 'health', return_value=False), patch.object(g, 'port_free', return_value=False), patch.object(g.subprocess, 'Popen') as spawn:
            with self.assertRaisesRegex(RuntimeError, 'port_busy'): g.tick()
            spawn.assert_not_called()

    def test_active_render_blocks_start(self):
        with patch.object(g,'read_env',return_value={'OPENCODE_SERVER_PASSWORD':'p'}), patch.object(g,'health',return_value=False), patch.object(g,'port_free',return_value=True), patch.object(g,'competing_work',return_value=True), patch.object(g.time,'sleep'), patch.object(g.subprocess,'Popen') as spawn:
            with self.assertRaisesRegex(RuntimeError,'active_work'):g.tick()
            spawn.assert_not_called()

    def test_start_attempt_rate_limit(self):
        with tempfile.TemporaryDirectory() as d, patch.object(g,'H',Path(d)), patch.object(g.time,'time',return_value=10000):
            for _ in range(3):g.record_start_attempt()
            with self.assertRaisesRegex(RuntimeError,'rate_limited'):g.record_start_attempt()

    def test_authless_server_refused(self):
        with patch.object(g, 'read_env', return_value={'OPENCODE_SERVER_PASSWORD':'p'}), patch.object(g, 'health', side_effect=[True,False]), patch.object(g.subprocess, 'Popen') as spawn:
            with self.assertRaisesRegex(RuntimeError, 'auth_not_enforced'): g.tick()
            spawn.assert_not_called()

    def test_env_parsing_shell_quotes_and_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            env=Path(d)/'env'; env.write_text("OPENCODE_SERVER_PASSWORD='abc'\\''def'\nOPENCODE_PORT='4096'\n"); env.chmod(0o600)
            with patch.object(g,'ENV',env):
                self.assertEqual(g.read_env()['OPENCODE_SERVER_PASSWORD'], "abc'def")
                env.chmod(0o644)
                with self.assertRaisesRegex(RuntimeError, 'unsafe_env'):g.read_env()

    def test_unknown_env_never_executed(self):
        with tempfile.TemporaryDirectory() as d:
            env=Path(d)/'env'; env.write_text('OPENCODE_SERVER_PASSWORD=$(touch evil)\n'); env.chmod(0o600)
            with patch.object(g,'ENV',env):
                with self.assertRaisesRegex(RuntimeError,'invalid_env_value'):g.read_env()

if __name__=='__main__': unittest.main()
