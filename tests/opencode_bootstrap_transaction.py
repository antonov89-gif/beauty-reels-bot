"""Real servers, real iptables in an isolated PID/network namespace. No inference."""
import base64
import http.client
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bootstrap", ROOT / "scripts/opencode-bootstrap-maintenance.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def call(port, route, method="GET", body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        auth = base64.b64encode(b"opencode:fixture-private-password").decode()
        c.request(method, route, json.dumps(body) if body is not None else None,
                  {"Authorization": "Basic " + auth, "Content-Type": "application/json"})
        r = c.getresponse(); data = r.read()
        return r.status, json.loads(data) if data else None
    finally:
        c.close()


def wait(check, timeout=40):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        try:
            result = check()
            if result:
                return result
        except (OSError, m.r.Gate):
            pass
        time.sleep(.15)
    raise AssertionError("Timed out waiting for fixture condition")


def main(stock, candidate):
    assert os.geteuid() == 0
    allow_a = {"permission": "external_directory", "pattern": "/a/*", "action": "allow"}
    allow_b = {"permission": "external_directory", "pattern": "/b/*", "action": "allow"}
    deny_a = {"permission": "external_directory", "pattern": "/a/*", "action": "deny"}
    canonical = lambda rules: m.comparable_agent({"permission": rules})
    assert canonical([allow_a, allow_b, deny_a]) == canonical([allow_b, allow_a, deny_a])
    assert canonical([allow_a, deny_a]) != canonical([deny_a, allow_a])
    assert canonical([allow_a]) != canonical([allow_b])
    print("PASS permission comparison retains rules, scope and deny precedence", flush=True)
    with tempfile.TemporaryDirectory(prefix="bootstrap-test-") as folder:
        root = Path(folder); home = root / "home"; home.mkdir()
        project = home / "youtube-factory"; project.mkdir()
        (project / "state").mkdir()
        (project / "state/progress.json").write_text('{"checkpoint": "preserve"}')
        (project / "AGENTS.md").write_text("Preserve project instructions")
        (project / ".opencode/plugins").mkdir(parents=True)
        (project / ".opencode/plugins/preserved.txt").write_text("Preserve project plugin assets")
        gone = root / "gone-project"; gone.mkdir()
        shared = root / "shared-memory"; shared.mkdir()
        for n in range(7):
            p = shared / "snapshots" / str(n); p.mkdir(parents=True)
            (p / "memory.md").write_text("preserved fixture " + str(n))
        target = root / "opencode"; shutil.copy2(stock, target); target.chmod(0o755)
        config = home / ".config/opencode"; config.mkdir(parents=True)
        # Sixteen on disk plus the existing embedded customize-opencode = 17.
        for n in range(16):
            p = config / "skills" / ("fixture-" + str(n)); p.mkdir(parents=True)
            (p / "SKILL.md").write_text(f"---\nname: fixture-{n}\ndescription: preserved fixture\n---\n\nFixture\n")
        (config / "opencode.json").write_text(json.dumps({"autoupdate": False, "mcp": {
            "fixture": {"type": "local", "command": [sys.executable, str(Path(__file__)), "mcp"]}}}))
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        m.r.PORT = port
        env = {"HOME": str(home), "PATH": os.environ["PATH"], "OPENCODE_SERVER_PASSWORD": "fixture-private-password",
               "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1",
               "OPENCODE_DISABLE_DEFAULT_PLUGINS": "1", "OPENCODE_DISABLE_EXTERNAL_SKILLS": "1"}
        for k, v in (("CONFIG", ".config"), ("DATA", ".local/share"), ("STATE", ".local/state"), ("CACHE", ".cache")):
            env["XDG_" + k + "_HOME"] = str(home / v)
        with (root / "server.log").open("ab") as log, patch.dict(os.environ, {"HOME": str(home)}):
            process = subprocess.Popen([str(target), "serve", "--hostname", "127.0.0.1", "--port", str(port)],
                                       cwd=project, env=env, stdout=log, stderr=log, start_new_session=True)
            try:
                wait(lambda: call(port, "/global/health")[0] == 200)
                _, seed = call(port, "/session?directory=" + str(project), "POST", {"title": "fixture"})
                database = home / ".local/share/opencode/opencode.db"
                with sqlite3.connect(database) as db:
                    db.row_factory = sqlite3.Row
                    row = dict(db.execute("SELECT * FROM session WHERE id=?", (seed["id"],)).fetchone())
                    cols = list(row)
                    for n in range(134):
                        values = dict(row); values["id"] = f"ses_fixture_{n:04d}"
                        values["slug"] = f"fixture-{n}"
                        if n < 9:
                            values["directory"] = str(gone)
                        db.execute("INSERT INTO session (" + ",".join(cols) + ") VALUES (" + ",".join("?" for _ in cols) + ")", tuple(values[k] for k in cols))
                gone.rmdir()
                assert call(port, "/pty?directory=" + str(gone))[0] == 500
                before = m.audit.database_snapshot(database, None)
                # A durable queued input must block before fencing or stopping anything.
                with sqlite3.connect(database) as db:
                    db.execute("INSERT INTO session_input (id,session_id,prompt,delivery,admitted_seq,time_created) VALUES ('queued-fixture',?,'{}','steer',999999,1)", (seed["id"],))
                tx = root / "pending"; tx.mkdir(mode=0o700)
                try:
                    m.transaction(tx, candidate, testing=True)
                    raise AssertionError("Pending work was accepted")
                except m.r.Gate as exc:
                    assert "Unfinished work" in str(exc), str(exc)
                assert process.poll() is None and m.r.digest(target) == m.r.STOCK_SHA256
                with sqlite3.connect(database) as db: db.execute("DELETE FROM session_input WHERE id='queued-fixture'")
                print("PASS queued work refused; original server unchanged", flush=True)
                with sqlite3.connect(database) as db:
                    db.execute("INSERT INTO message VALUES ('msg_running_fixture',?,1,1,'{}')", (seed["id"],))
                    db.execute("INSERT INTO part VALUES ('part_running_fixture','msg_running_fixture',?,1,1,?)", (seed["id"], json.dumps({"type": "tool", "state": {"status": "running"}})))
                tx = root / "running-tool"; tx.mkdir(mode=0o700)
                try:
                    m.transaction(tx, candidate, testing=True)
                    raise AssertionError("Running tool was accepted")
                except m.r.Gate as exc:
                    assert "Unfinished work" in str(exc), str(exc)
                assert process.poll() is None
                with sqlite3.connect(database) as db:
                    db.execute("DELETE FROM part WHERE id='part_running_fixture'")
                    db.execute("DELETE FROM message WHERE id='msg_running_fixture'")
                print("PASS running tool refused and original work preserved", flush=True)
                # The deny rules must cover already connected HTTP clients as well.
                tx = root / "fence-client"; tx.mkdir(mode=0o700)
                client = http.client.HTTPConnection("127.0.0.1", port, timeout=.5)
                auth = "Basic " + base64.b64encode(b"opencode:fixture-private-password").decode()
                client.request("GET", "/global/health", headers={"Authorization": auth})
                reply = client.getresponse(); assert reply.status == 200; reply.read()
                assert client.sock is not None
                fence = m.Fence(tx, [port, port + 1])
                try:
                    client.request("POST", "/session?directory=" + str(project), '{}', {"Authorization": auth, "Content-Type": "application/json"})
                    try:
                        client.getresponse()
                        raise AssertionError("Existing connection bypassed admission fence")
                    except (TimeoutError, socket.timeout): pass
                    assert m.audit.database_snapshot(database, None) == before
                    marked = m.attach(m.r.Server.discover(), fence); marked.health()
                    fence.quiesce()
                finally:
                    client.close(); fence.release()
                time.sleep(.6)
                assert m.audit.database_snapshot(database, None) == before
                print("PASS existing HTTP connection blocked while marked controller remains authorized", flush=True)
                # A running terminal also blocks without interrupting it.
                code, terminal = call(port, "/pty?directory=" + str(project), "POST", {"command": "bash", "cwd": str(project)})
                assert code == 200
                tx = root / "terminal"; tx.mkdir(mode=0o700)
                try:
                    m.transaction(tx, candidate, testing=True)
                    raise AssertionError("Active PTY was accepted")
                except m.r.Gate: pass
                assert process.poll() is None
                call(port, "/pty/" + terminal["id"] + "?directory=" + str(project), "DELETE")
                wait(lambda: m.no_pty_masters(m.r.Server.discover()) is None)
                print("PASS active PTY refused and preserved", flush=True)
                # Actual failure injection before/after replacement and restart.
                for phase in ("before-stop", "after-switch", "after-start"):
                    tx = root / phase; tx.mkdir(mode=0o700)
                    try:
                        m.transaction(tx, candidate, testing=True, fail=phase)
                        raise AssertionError("Failure injection was not executed")
                    except m.r.Gate as exc:
                        assert "Injected" in str(exc), str(exc)
                    wait(lambda: call(port, "/global/health")[0] == 200)
                    assert m.r.digest(target) == m.r.STOCK_SHA256
                    assert m.audit.database_snapshot(database, None) == before
                    assert len(list((shared / "snapshots").iterdir())) == 7
                    print("PASS automatic rollback", phase, "135 sessions and seven snapshots preserved", flush=True)
                # Controller EOF after binary replacement: independent privileged keeper recovers.
                tx = root / "keeper-eof"; tx.mkdir(mode=0o700)
                child = os.fork()
                if child == 0:
                    m.transaction(tx, candidate, testing=True, fail="keeper-eof")
                    os._exit(98)
                _, status = os.waitpid(child, 0); assert os.waitstatus_to_exitcode(status) == 77
                wait(lambda: m.r.digest(target) == m.r.STOCK_SHA256 and call(port, "/global/health")[0] == 200, timeout=90)
                assert m.audit.database_snapshot(database, None) == before
                print("PASS independent keeper rollback after controller death", flush=True)
                tx = root / "success"; tx.mkdir(mode=0o700)
                result = m.transaction(tx, candidate, testing=True)
                assert result["status"] == "passed" and result["sessions"] == 135
                assert m.r.digest(target) == m.CANDIDATE
                assert m.audit.database_snapshot(database, None) == before
                assert call(port, "/pty?directory=" + str(gone)) == (200, [])
                assert call(port, "/command?directory=" + str(project))[0] == 200
                skill_names = {s["name"] for s in call(port, "/skill?directory=" + str(project))[1]}
                assert skill_names == {"customize-opencode"} | {f"fixture-{n}" for n in range(16)}, skill_names
                assert len(call(port, "/agent?directory=" + str(project))[1]) == 7
                assert "fixture" in call(port, "/mcp?directory=" + str(project))[1]
                index = json.loads((tx / "private-files-index.json").read_text())
                assert str(shared) in index
                assert str(project / "state") in index and str(project / "AGENTS.md") in index
                print("PASS fenced install; PTY, command, SSE, MCP, auth, 135 sessions, 17 Skills and seven snapshots", flush=True)
                installed_backup = tx / "binary/opencode.original"
                tx = root / "manual-rollback"; tx.mkdir(mode=0o700)
                result = m.transaction(tx, candidate, testing=True, rollback_source=installed_backup)
                assert result["status"] == "passed" and m.r.digest(target) == m.r.STOCK_SHA256
                assert m.audit.database_snapshot(database, None) == before
                print("PASS explicit rollback to actual installed-original backup; current user data preserved", flush=True)
            finally:
                if m.r.listener_pids():
                    current = m.r.Server.discover(); m.graceful_stop(current)
                process.wait(timeout=20)
    print("SUMMARY: bootstrap transaction OK", flush=True)


def mcp():
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request: continue
        result = {"protocolVersion": request.get("params", {}).get("protocolVersion"), "capabilities": {"tools": {}, "prompts": {}},
                  "serverInfo": {"name": "fixture", "version": "1"}} if request["method"] == "initialize" else {"tools": []} if request["method"] == "tools/list" else {"prompts": []}
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "mcp": mcp()
    else: main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
