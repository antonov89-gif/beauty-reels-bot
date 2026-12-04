"""Offline TCP integration tests. No Codespace, model calls or test credentials shared."""
import base64
from contextlib import contextmanager
from http.client import HTTPConnection, IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "fixture-password-for-gateway"
AUTH = "Basic " + base64.b64encode(("opencode:" + PASSWORD).encode()).decode()
PROMPT = "/session/ses_fixture/prompt_async"


class Upstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, status, body=b""):
        self.send_response(status)
        if status != 204:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.posts.append(body)
        self.server.received.set()
        self.server.finish.wait(3)
        if body.get("fail"):
            self.connection.shutdown(socket.SHUT_RDWR)
            self.close_connection = True
        else:
            self.reply(204)

    def do_GET(self):
        if self.path == "/global/health":
            self.reply(200, b'{"healthy":true}')
            return
        if self.path.startswith("/command?"):
            self.server.received.set()
            deadline = time.monotonic() + 2
            while not self.server.finish.is_set() and time.monotonic() < deadline:
                if select.select([self.connection], [], [], 0.02)[0] and not self.connection.recv(1, socket.MSG_PEEK):
                    self.server.command_aborted.set()
                    self.close_connection = True
                    return
            self.reply(200, b"[]")
            return
        self.server.event_ids.append(self.headers.get("Last-Event-ID"))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def chunk(data):
            self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
            self.wfile.flush()

        try:
            if self.path == "/global/event?partial":
                chunk(b'data: {"text":"par')
                time.sleep(0.15)
                chunk(b'tial"}\n\n')
            else:
                chunk(b'id: 2\ndata: {"type":"connected"}\n\n')
            if self.path.endswith("?silent"):
                self.server.finish.wait(3)
            self.wfile.write(b"0\r\n\r\n")
        except OSError:
            pass


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name)
        self.approval = home / "expiry"
        self.approval.write_text(f"EXPIRY={int(time.time()) + 300}\n")
        self.upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        self.upstream.posts, self.upstream.event_ids = [], []
        self.upstream.received, self.upstream.finish = threading.Event(), threading.Event()
        self.upstream.command_aborted = threading.Event()
        threading.Thread(target=self.upstream.serve_forever, daemon=True).start()
        self.addCleanup(self.upstream.server_close)
        self.addCleanup(self.upstream.shutdown)
        self.addCleanup(self.upstream.finish.set)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.env = {
            **os.environ, "HOME": self.tmp.name, "OPENCODE_SERVER_PASSWORD": "upstream-fixture",
            "GATEWAY_PASSWORD": PASSWORD, "GATEWAY_ORIGIN": "https://gateway.test",
            "GATEWAY_PORT": str(self.port), "GATEWAY_BIND": "127.0.0.1",
            "OPENCODE_PORT": str(self.upstream.server_port), "GATEWAY_EXPIRY_FILE": str(self.approval),
            "GATEWAY_SSE_KEEPALIVE_MS": "40", "GATEWAY_SSE_TIMEOUT_MS": "350",
        }
        self.gateway = None
        self.addCleanup(self.stop_gateway)
        self.start_gateway()

    def start_gateway(self):
        self.gateway = subprocess.Popen(["node", ROOT / "scripts/opencode-browser-gateway.js"], env=self.env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                if self.request("GET", "/__oc_gateway_health")[0] == 200:
                    return
            except OSError:
                pass
            if self.gateway.poll() is not None:
                self.fail(self.gateway.stderr.read().decode())
            time.sleep(0.02)
        self.fail("Gateway startup timed out")

    def stop_gateway(self):
        if self.gateway is not None:
            self.gateway.terminate()
            try:
                self.gateway.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.gateway.kill()
                self.gateway.wait(timeout=3)
            self.gateway.stderr.close()

    @contextmanager
    def connection(self):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            yield conn
        finally:
            conn.close()

    def request(self, method, path, body=None, headers=None):
        with self.connection() as conn:
            conn.request(method, path, body=body, headers=headers or {})
            res = conn.getresponse()
            return res.status, dict(res.getheaders()), res.read()

    def prompt(self, body, path=PROMPT, **extra):
        return self.request("POST", path, json.dumps(body),
                            {"Authorization": AUTH, "Content-Type": "application/json", **extra})

    def test_partial_global_sse_is_not_corrupted(self):
        status, headers, body = self.request("GET", "/global/event?partial", headers={"Authorization": AUTH})
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "text/event-stream")
        self.assertEqual(body, b'data: {"text":"partial"}\n\n')

    def test_silent_upstream_disconnects_then_reconnect_forwarding_id(self):
        with self.connection() as conn:
            conn.request("GET", "/event?silent", headers={"Authorization": AUTH})
            res = conn.getresponse()
            self.assertEqual(res.readline(), b"id: 2\n")
            self.assertIn(b"connected", res.readline())
            self.assertEqual(res.readline(), b"\n")
            self.assertEqual(res.readline(), b": oc-keepalive\n")
            self.assertEqual(res.readline(), b"\n")
            with self.assertRaises(IncompleteRead):
                res.read()
        self.assertEqual(self.request("GET", "/event", headers={"Authorization": AUTH, "Last-Event-ID": "2"})[0], 200)
        self.assertEqual(self.upstream.event_ids, [None, "2"])
        self.assertEqual(self.upstream.posts, [])

    def test_disconnected_prompt_is_acknowledged_once_across_restart(self):
        body = {"messageID": "msg_reconnect", "parts": [{"text": "fixture"}]}
        with self.connection() as conn:
            conn.request("POST", PROMPT, json.dumps(body),
                         headers={"Authorization": AUTH, "Content-Type": "application/json"})
            self.assertTrue(self.upstream.received.wait(2))
            self.assertEqual(self.prompt(body, PROMPT + "?directory=%2Ffixture")[0], 409)
        self.upstream.finish.set()
        for _ in range(100):
            status, headers, _ = self.prompt(body)
            if status == 204:
                self.assertEqual(headers["X-Oc-Prompt-Replay"], "1")
                break
            self.assertEqual(status, 409)
            time.sleep(0.02)
        else:
            self.fail("Gateway did not persist the upstream acknowledgement")
        self.stop_gateway()
        self.start_gateway()
        self.assertEqual(self.prompt(body)[1]["X-Oc-Prompt-Replay"], "1")
        self.assertEqual(self.prompt({**body, "parts": []})[0], 409)
        self.assertEqual(self.upstream.posts, [body])

    def test_unknown_outcome_does_not_repeat(self):
        self.upstream.finish.set()
        body = {"fail": True}
        key = {"Idempotency-Key": "fixture-key"}
        self.assertEqual(self.prompt(body, **key)[0], 502)
        self.assertEqual(self.prompt(body, **key)[0], 409)
        self.assertEqual(self.upstream.posts, [body])

    def test_disconnected_command_lookup_does_not_cancel_open_code(self):
        path = "/command?directory=%2Fhome%2Fcodespace%2Fyoutube-factory"
        with self.connection() as conn:
            conn.request("GET", path, headers={"Authorization": AUTH})
            self.assertTrue(self.upstream.received.wait(2))
        self.assertFalse(self.upstream.command_aborted.wait(0.2))
        self.upstream.finish.set()
        self.assertEqual(self.request("GET", path, headers={"Authorization": AUTH})[::2], (200, b"[]"))

    def test_legacy_unkeyed_prompts_and_security(self):
        self.upstream.finish.set()
        self.assertEqual(self.request("GET", "/global/event")[0], 401)
        self.assertEqual(self.prompt({"messageID": "msg_no"}, **{"Sec-Fetch-Site": "cross-site"})[0], 403)
        for _ in range(2):
            self.assertEqual(self.prompt({"parts": []})[0], 204)
        self.assertEqual(len(self.upstream.posts), 2)
        self.approval.unlink()
        self.stop_gateway()
        self.start_gateway()
        self.assertEqual(self.prompt({"messageID": "msg_closed"})[0], 503)
        self.assertEqual(len(self.upstream.posts), 2)


if __name__ == "__main__":
    unittest.main()
