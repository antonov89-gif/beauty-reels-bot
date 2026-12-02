"""Isolated checks for guarded start of OmniRoute."""
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "scripts/restore-omniroute.py"
spec = importlib.util.spec_from_file_location("restore_omniroute", SOURCE)
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class OmniRouteRecoveryTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        environment = patch.dict(os.environ, {"HOME": home.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.guardian = self.home / "omniroute-guardian.sh"
        self.guardian.write_text("printf started >> invocations\n")
        self.digest = hashlib.sha256(self.guardian.read_bytes()).hexdigest()
        self.invocations = self.home / "invocations"

    def test_starts_only_when_missing_and_observes_readiness(self):
        with patch.object(recovery, "listener_exists", return_value=False), patch.object(
            recovery, "catalog", return_value="HTTP 200"
        ):
            self.assertIn("restored", recovery.restore(self.guardian, self.digest))
        with patch.object(recovery, "listener_exists", return_value=True), patch.object(
            recovery, "catalog", return_value="HTTP 401"
        ):
            self.assertIn("already present", recovery.restore(self.guardian, self.digest))
        self.assertEqual(self.invocations.read_text(), "started")

    def test_rejects_modified_or_linked_guardian(self):
        with patch.object(recovery, "listener_exists", return_value=False):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                recovery.restore(self.guardian, "a" * 64)
            link = self.home / "guardian-link"
            link.symlink_to(self.guardian)
            with self.assertRaisesRegex(ValueError, "owner-controlled"):
                recovery.restore(link, self.digest)
        self.assertFalse(self.invocations.exists())

    def test_occupied_port_never_invokes_guardian(self):
        with patch.object(recovery, "listener_exists", return_value=True), patch.object(
            recovery, "catalog", return_value=None
        ):
            with self.assertRaisesRegex(ValueError, "occupied"):
                recovery.restore(self.guardian, self.digest)
        self.assertFalse(self.invocations.exists())

    def test_concurrent_recovery_does_not_invoke_guardian(self):
        directory = self.home / ".local/state/omniroute-start"
        directory.mkdir(parents=True)
        with (directory / "guardian.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                recovery.restore(self.guardian, self.digest)
        self.assertFalse(self.invocations.exists())

    def test_loopback_catalog_checks_shape_and_authentication(self):
        class Catalog(BaseHTTPRequestHandler):
            def do_GET(self):
                status, body = self.server.reply
                self.send_response(status if self.path == "/v1/models" else 404)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Catalog) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(recovery, "PORT", server.server_port):
                    self.assertTrue(recovery.listener_exists())
                    for status, body, expected in (
                        (200, b'{"data":[]}', "HTTP 200"),
                        (401, b"", "HTTP 401"),
                        (200, b"{}", None),
                    ):
                        server.reply = status, body
                        if expected:
                            self.assertIn(expected, recovery.catalog())
                        else:
                            self.assertIsNone(recovery.catalog())
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
