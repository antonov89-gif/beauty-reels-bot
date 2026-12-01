import importlib.util
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

spec = importlib.util.spec_from_file_location('probe', Path(__file__).resolve().parents[1] / 'scripts' / 'codespace-opencode-deep-check.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        if self.headers.get('Authorization') != 'Basic test':
            self.send_error(401)
            return
        if self.path == '/global/event':
            body = b'data: {"payload":{"type":"server.connected"}}\n\n: pulse\n\ndata: {"payload":{"type":"server.heartbeat"}}\n\ndata: {"payload":{"type":"message.part.updated","properties":{"part":{"type":"tool","secret":"never log"}}}}\n\n'
            ct = 'text/event-stream'
        elif self.path == '/session/status':
            body = json.dumps({'private-id': {'type': 'busy'}, 'another': {'type': 'retry'}}).encode()
            ct = 'application/json'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', ct)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_port
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
    def test_sse_frames_and_reconnect(self):
        for _ in range(2):
            r = probe.sse(self.port, 'Basic test', '/global/event', 2)
            self.assertEqual(r['events'], 3)
            self.assertEqual(r['heartbeat'], 2)
            self.assertEqual(r['tool_updates'], 1)
            self.assertEqual(r['end'], 'eof')
            self.assertNotIn('never log', str(r))
    def test_missing_event(self):
        r = probe.sse(self.port, 'Basic test', '/missing', 1)
        self.assertEqual(r['http'], 404)
        self.assertEqual(r['events'], 0)
    def test_counts_only(self):
        r = probe.status_counts(probe.get_json(self.port, 'Basic test', '/session/status'))
        self.assertEqual(r, dict(idle=0, busy=1, retry=1, unknown=0))
        self.assertNotIn('private-id', str(r))
    def test_invalid_status(self):
        self.assertEqual(probe.status_counts({'x': {'type': []}, 'y': None})['unknown'], 2)
        with self.assertRaises(ValueError):
            probe.status_counts([])
    def test_database_metadata_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proc = root / 'proc'
            fd = proc / '123' / 'fd'
            fd.mkdir(parents=True)
            (fd.parent / 'cmdline').write_bytes(b'/bin/opencode\0serve\0')
            db = root / 'private.db'
            db.write_bytes(b'not sqlite, contents never read')
            wal = root / 'private.db-wal'
            wal.write_bytes(b'wal')
            (fd / '3').symlink_to(db)
            (fd / '4').symlink_to(db)
            (fd / '5').symlink_to(wal)
            r = probe.process_snapshot(proc)
            self.assertEqual(r['server_process_count'], 1)
            self.assertEqual(r['db_fd_count'], 2)
            self.assertEqual(r['db_bytes'], db.stat().st_size)
            self.assertEqual(r['wal_bytes'], 3)
            self.assertNotIn('private.db', str(r))
    def test_bad_auth(self):
        with self.assertRaises(ValueError):
            probe.get_json(self.port, 'Basic wrong', '/session/status')

if __name__ == '__main__':
    unittest.main()
