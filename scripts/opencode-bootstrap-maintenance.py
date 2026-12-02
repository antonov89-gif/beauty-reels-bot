#!/usr/bin/env python3
"""Separate, owner-approved bootstrap transaction. Existing live gates stay unchanged."""
import base64
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
from urllib.parse import urlencode


def module(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


r = module("opencode-codespace-rollout")
b = module("opencode-binary-maintenance")
audit = module("opencode-state-audit")
CANDIDATE = "938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478"
MISSING = {"/tmp/arena-deepseek-test-f4615iof", "/tmp/arena-exam-ukh7sevv", "/tmp/opencode/e2e-test",
           "/tmp/opencode/meta-capture", "/tmp/opencode/oc_tool_test", "/tmp/opencode/perm-test"}
SHARED = Path("/workspaces/.arena-shared-memory")


def save(path, value):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as handle:
        json.dump(value, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    b.sync_dir(path.parent)


class Fence:
    def __init__(self, folder, ports):
        # Python's integer setsockopt ABI accepts a signed C int.
        mark = (int.from_bytes(os.urandom(4), "big") & 0x7fffffff) or 1
        config = {"folder": str(folder), "ports": ports, "mark": mark, "uid": os.getuid(), "gid": os.getgid()}
        save(folder / "fence.json", config)
        command = [sys.executable, str(Path(__file__).with_name("opencode-admission-fence.py"))]
        if os.geteuid() != 0:
            command = ["sudo", "-n", *command]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=(folder / "fence.log").open("ab"), text=True, bufsize=1)
        self.rpc(config)

    def rpc(self, value):
        self.process.stdin.write(json.dumps(value) + "\n")
        self.process.stdin.flush()
        if not select.select([self.process.stdout], [], [], 35)[0]:
            raise r.Gate("Admission helper did not answer")
        line = self.process.stdout.readline()
        if not line:
            raise r.Gate("Admission helper unavailable; no shutdown authorized")
        result = json.loads(line)
        if "error" in result:
            raise r.Gate("Controller HTTP failed: " + result["error"])
        return result

    def get(self, server, route, query=None, anonymous=False, accepted=(200,)):
        headers = {"Connection": "close"}
        if not anonymous:
            credentials = server.env.get("OPENCODE_SERVER_USERNAME", "opencode") + ":" + server.env["OPENCODE_SERVER_PASSWORD"]
            headers["Authorization"] = "Basic " + base64.b64encode(credentials.encode()).decode()
        result = self.rpc({"op": "get", "route": route + ("?" + urlencode(query) if query else ""), "headers": headers})
        if result["status"] not in accepted:
            raise r.Gate(f"Controller {route}: HTTP {result['status']}")
        if route == "/event":
            if "text/event-stream" not in result["content_type"] or not any(line.startswith("data:") for line in result["body"].splitlines()):
                raise r.Gate("SSE handshake failed")
            return result["status"], result["body"]
        return result["status"], json.loads(result["body"]) if result["status"] == 200 else None

    def release(self):
        self.rpc({"op": "release"})
        self.process.stdin.close()
        if self.process.wait(timeout=20) != 0:
            raise r.Gate("Admission rules cleanup failed")

    def quiesce(self):
        self.rpc({"op": "quiesce"})


def attach(server, fence):
    server.get = lambda route, query=None, anonymous=False, accepted=(200,): fence.get(server, route, query, anonymous, accepted)
    return server


def archive_scope(server, contexts, testing=False):
    missing = {d for d, _ in contexts if not Path(d).is_dir()}
    if not testing:
        if missing != MISSING:
            raise r.Gate("Archived directory set changed")
        report = Path(server.env["HOME"]) / ".local/state/opencode-archive-diagnostics/46986999248/report.json"
        if r.digest(report) != "88bceead7270524413a5940c7b8cc5c3ef1d39af5eab279a6fbee930c535514f":
            raise r.Gate("Private provenance report mismatch")
        evidence = json.loads(report.read_text())
        stored = r.session_rows_by_directory(server, missing)
        if any(set(s["id"] for s in c["sessions"]) != stored.get(c["directory"], set()) for c in evidence["contexts"]):
            raise r.Gate("Archived session IDs changed")
        if sum(map(len, stored.values())) != 9:
            raise r.Gate("Archived session set changed")
    return missing


def no_pty_masters(server):
    # Independent OS proof, not an interpretation of HTTP 500. Any master blocks.
    folder = Path("/proc") / str(server.pid) / "fd"
    for fd in folder.iterdir():
        try:
            link = os.readlink(fd)
        except FileNotFoundError:
            continue
        except OSError:
            raise r.Gate("OpenCode descriptor inventory incomplete")
        if link in ("/dev/ptmx", "/dev/pts/ptmx") or re.fullmatch(r"/dev/pts/[0-9]+", link):
            raise r.Gate("PTY descriptor present; complete or close terminals before maintenance")


def idle(server, contexts, missing, legacy):
    server.health()
    for context in contexts:
        code, states = server.get("/session/status", r.query_for(context))
        if not isinstance(states, dict) or any(not isinstance(s, dict) or s.get("type") != "idle" for s in states.values()):
            raise r.Gate("Active or unknown session state")
        code, terminals = server.get("/pty", r.query_for(context), accepted=(200, 500))
        if code == 500:
            if not legacy or context[0] not in missing:
                raise r.Gate("Unexpected PTY HTTP 500")
        elif not isinstance(terminals, list) or terminals:
            raise r.Gate("Live PTY or invalid list")
    # HTTP-500 contexts must additionally pass complete independent OS checks.
    no_pty_masters(server)
    processes, unknown = r.proc_activity(sorted(missing))
    if processes or unknown:
        raise r.Gate("Archived process/descriptor references or unreadable sources")
    with sqlite3.connect(server.database().as_uri() + "?mode=ro", uri=True) as db:
        tools = db.execute("SELECT COUNT(*) FROM part WHERE json_extract(data,'$.type')='tool' AND json_extract(data,'$.state.status') IN ('pending','running')").fetchone()[0]
        queued = db.execute("SELECT COUNT(*) FROM session_input WHERE promoted_seq IS NULL").fetchone()[0]
        sessions = db.execute("SELECT COUNT(*) FROM session").fetchone()[0]
        if tools or queued:
            raise r.Gate(f"Unfinished work: {tools} tools, {queued} inputs; no work interrupted")
    return sessions


def project_state(server, contexts):
    projects, skills = {}, set()
    for context in contexts:
        if not Path(context[0]).is_dir():
            continue
        result = {}
        for route in ("/session", "/agent", "/skill", "/mcp", "/config", "/provider"):
            _, value = server.get(route, r.query_for(context))
            if route == "/session":
                result[route] = sorted(item["id"] for item in value)
            elif route in ("/agent", "/skill"):
                result[route] = {item["name"]: comparable_agent(item) if route == "/agent" else item for item in value}
                if len(result[route]) != len(value):
                    raise r.Gate("Duplicate inventory names")
            else:
                result[route] = value
            if route == "/skill":
                skills.update(Path(item["location"]).parent for item in value if item.get("location"))
        projects[json.dumps(context)] = result
    return projects, skills


def comparable_agent(item):
    """Compare commutative allow runs, preserving every rule and all deny boundaries.

    Skill discovery can change the order of consecutive external-directory allow
    entries across restarts. Their action is identical even for overlapping paths.
    This comparison never rewrites actual agent/configuration permissions.
    """
    result = dict(item)
    rules = item.get("permission")
    if not isinstance(rules, list):
        return result
    normalized, run = [], []
    def flush():
        normalized.extend(sorted(run, key=lambda rule: rule["pattern"]))
        run.clear()
    for rule in rules:
        if (isinstance(rule, dict) and set(rule) == {"permission", "pattern", "action"}
                and rule["permission"] == "external_directory" and rule["action"] == "allow"
                and isinstance(rule["pattern"], str)):
            run.append(rule)
        else:
            flush(); normalized.append(rule)
    flush()
    result["permission"] = normalized
    return result


def record_server(server):
    return {"pid": server.pid, "start_time": server.start_time, "executable": str(server.executable),
            "cwd": str(server.cwd), "argv": server.argv, "env": server.env}


def stored_server(value):
    return r.Server(value["pid"], Path(value["executable"]), Path(value["cwd"]), value["argv"], value["env"], value["start_time"])


def graceful_stop(server):
    fd = os.pidfd_open(server.pid)
    try:
        if r.listener_pids() != {server.pid} or r.pid_start(server.pid) != server.start_time:
            raise r.Gate("Server identity changed")
        signal.pidfd_send_signal(fd, signal.SIGTERM)
        poll = select.poll()
        poll.register(fd, select.POLLIN)
        if not poll.poll(20000) or r.listener_pids():
            raise r.Gate("Server did not stop gracefully, or guardian restarted it")
    finally:
        os.close(fd)


def healthy_start(server, folder, fence, journal):
    process = r.start(server, folder)
    journal["candidate_pid"], journal["candidate_start"] = process.pid, r.pid_start(process.pid)
    save(folder / "journal.json", journal)
    deadline = time.monotonic() + 35
    while process.poll() is None and time.monotonic() < deadline:
        try:
            current = attach(r.Server.discover(), fence)
            if current.pid != process.pid:
                raise r.Gate("Unexpected listener after restart")
            current.health()
            return current
        except (OSError, r.Gate):
            time.sleep(.25)
    raise r.Gate("Authenticated restart failed")


def recover(folder):
    journal = json.loads((folder / "journal.json").read_text())
    if journal.get("committed"):
        return
    r.PORT = journal["port"]
    original = stored_server(journal["server"])
    target = original.executable
    candidate_pid = journal.get("candidate_pid")
    if candidate_pid:
        try:
            identity = r.pid_start(candidate_pid)
        except FileNotFoundError:
            identity = None
        if identity == journal.get("candidate_start"):
            fd = os.pidfd_open(candidate_pid)
            try:
                signal.pidfd_send_signal(fd, signal.SIGTERM)
                poll = select.poll(); poll.register(fd, select.POLLIN)
                if not poll.poll(20000):
                    raise r.Gate("Candidate did not stop cleanly for rollback")
            finally:
                os.close(fd)
    if r.listener_pids():
        current = r.Server.discover()
        if current.pid == original.pid and current.start_time == original.start_time:
            return  # No shutdown occurred; active work stays running.
        if (r.digest(current.executable) == journal["original"] and current.argv == original.argv
                and current.cwd == original.cwd and current.env == original.env
                and audit.database_snapshot(current.database(), None) == journal["database"]
                and r.files_state(audit, {k: [Path(p) for p in v] for k, v in journal["paths"].items()}) == journal["files"]):
            return  # A supervisor restored the exact original while admission stayed closed.
        raise r.Gate("Recovery found an unrecognized listener; admission remains closed")
    installed = r.digest(target)
    if installed != journal["original"]:
        if installed != journal["intended"]:
            raise r.Gate("Recovery executable changed outside transaction")
        b.rollback(target, folder / "binary")
    if audit.database_snapshot(original.database(), None) != journal["database"]:
        raise r.Gate("Database changed: preserved for review, never overwritten")
    if r.files_state(audit, {k: [Path(p) for p in v] for k, v in journal["paths"].items()}) != journal["files"]:
        raise r.Gate("Preserved files changed; review required, no file restore attempted")
    with (folder / "server.log").open("ab") as log:
        process = subprocess.Popen(original.argv, executable=target, cwd=original.cwd, env=original.env,
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline and process.poll() is None:
        try:
            current = r.Server.discover()
            if current.pid == process.pid and r.digest(current.executable) == journal["original"]:
                save(folder / "recovery.json", {"status": "original-restarted", "pid": process.pid})
                return
        except (OSError, r.Gate):
            pass
        time.sleep(.25)
    raise r.Gate("Original server recovery failed")


def transaction(folder, candidate, testing=False, fail=None, rollback_source=None):
    server = r.Server.discover()
    server.health()
    target = b.executable(server.executable)
    b.check_target(target)
    if not os.access(target.parent, os.W_OK | os.X_OK):
        raise r.Gate("Installed executable directory is not writable by its owner")
    expected = CANDIDATE if rollback_source else r.STOCK_SHA256
    intended = r.STOCK_SHA256 if rollback_source else CANDIDATE
    if r.digest(target) != expected:
        raise r.Gate("Installed executable does not match the pinned transition")
    if rollback_source:
        candidate = folder / "rollback-candidate"
        shutil.copy2(rollback_source, candidate); candidate.chmod(0o700)
    b.inspect_candidate(target, candidate, intended)
    contexts = r.inventory(server)
    missing = archive_scope(server, contexts, testing)
    # Refuse all known work before installing even a temporary admission fence.
    count = idle(server, contexts, missing, not rollback_source)
    if not testing and count < 135:
        raise r.Gate("Session set unexpectedly smaller than 135")
    if not testing and (not SHARED.is_dir() or len(list((SHARED / "snapshots").iterdir())) < 7):
        raise r.Gate("Complete shared memory or seven snapshots unavailable")
    projects, skills = project_state(server, contexts)
    memory = [str(SHARED)] if not testing else [str(folder.parent / "shared-memory")]
    # Preserve the real project memory/state roots found in the private inventory,
    # as well as complete shared snapshots. ACTIVE.json alone is never sufficient.
    memory.extend(str(p) for directory, _ in contexts if Path(directory).is_dir()
                  for p in (Path(directory) / "state", Path(directory) / "memory", Path(directory) / "AGENTS.md") if p.exists())
    paths = r.file_roots(server, contexts, skills, {"memory_paths": memory})
    config_roots = {server.base("CONFIG")}
    config_roots.update(Path(d) / ".opencode" for d, _ in contexts if (Path(d) / ".opencode").is_dir())
    if server.env.get("OPENCODE_CONFIG_DIR"):
        config_roots.add(Path(server.env["OPENCODE_CONFIG_DIR"]))
    paths["complete-config"] = sorted(config_roots)
    paths["previous-patches"] = [p for p in (server.base("DATA") / "patches", server.base("STATE") / "patches",
        Path(server.env["HOME"]) / "youtube-factory/patches") if p.exists()]
    if any(folder.resolve().is_relative_to(p.resolve()) for entries in paths.values() for p in entries):
        raise r.Gate("A backup source contains this transaction folder")
    journal = {"port": r.PORT, "server": record_server(server), "original": r.digest(target),
               "intended": intended, "committed": False}
    save(folder / "journal.json", journal)
    fence = None
    changed = False
    try:
        fence = Fence(folder, [r.PORT, r.PORT + 1])
        server = attach(server, fence)
        # Ensure unmarked requests, including existing keepalive packets, cannot arrive.
        s = socket.socket(); s.settimeout(.4)
        try:
            s.connect(("127.0.0.1", r.PORT))
            raise r.Gate("Admission fence did not block an ordinary client")
        except (TimeoutError, socket.timeout):
            pass
        finally:
            s.close()
        for _ in range(2):
            idle(server, contexts, missing, not rollback_source)
            time.sleep(1)
        fence.quiesce()
        idle(server, contexts, missing, not rollback_source)
        projects, skills = project_state(server, contexts)
        baseline = {"projects": projects, "database": audit.database_snapshot(server.database(), folder / "opencode.db"),
                    "files": r.files_state(audit, paths)}
        def size(path, node):
            if "sha256" in node:
                return path.stat().st_size
            return sum(size(path / name, child) for name, child in node.get("files", {}).items())
        # Backup must fit without pruning existing sessions, snapshots or earlier backups.
        estimate = sum(size(Path(path), node) for section in baseline["files"].values() for path, node in section.items())
        if shutil.disk_usage(folder).free < estimate * 2 + 3 * target.stat().st_size:
            raise r.Gate("Insufficient free space for consistent backup and atomic executable replacement")
        journal["database"] = baseline["database"]
        journal["paths"] = {k: [str(p) for p in v] for k, v in paths.items()}
        journal["files"] = baseline["files"]
        save(folder / "journal.json", journal)
        r.backup_files(folder, baseline["files"])
        save(folder / "backup-checksums.json", {p: r.digest(folder / p) for p in ("opencode.db", "private-files.tar", "private-files-index.json")})
        idle(server, contexts, missing, not rollback_source)
        if audit.database_snapshot(server.database(), None) != baseline["database"] or r.files_state(audit, paths) != baseline["files"]:
            raise r.Gate("Work or files changed during backup; original remains running")
        if fail == "before-stop":
            raise r.Gate("Injected pre-stop failure")
        graceful_stop(server)
        if audit.database_snapshot(server.database(), None) != baseline["database"]:
            raise r.Gate("Database changed at shutdown; installation cancelled")
        b.apply(target, candidate, intended, folder / "binary")
        changed = True
        if fail == "keeper-eof":
            os._exit(77)  # Isolated-test hook: verify independent keeper recovery.
        if fail == "after-switch":
            raise r.Gate("Injected post-switch failure")
        current = healthy_start(server, folder, fence, journal)
        if fail == "after-start":
            raise r.Gate("Injected validation failure")
        idle(current, contexts, missing, bool(rollback_source))
        after, _ = project_state(current, contexts)
        if after != projects:
            if testing:
                emitted = 0
                for context in projects:
                    for name, previous in projects[context].get("/agent", {}).items():
                        present = after.get(context, {}).get("/agent", {}).get(name, {})
                        for key in set(previous) | set(present):
                            if previous.get(key) != present.get(key) and emitted < 20:
                                print("FIXTURE agent difference", name, key, repr(previous.get(key))[:350], repr(present.get(key))[:350], flush=True)
                                emitted += 1
            changes = sorted({route for context in set(after) | set(projects)
                for route in set(after.get(context, {})) | set(projects.get(context, {}))
                if after.get(context, {}).get(route) != projects.get(context, {}).get(route)})
            raise r.Gate("Project inventory differs: " + ",".join(changes))
        if audit.database_snapshot(current.database(), None) != baseline["database"]:
            raise r.Gate("Session database differs from backup")
        if r.files_state(audit, paths) != baseline["files"]:
            raise r.Gate("Memory or configuration differs from backup")
        for context in contexts:
            current.get("/command", r.query_for(context), accepted=(200, 499) if rollback_source else (200,))
        current.get("/event", r.query_for(contexts[0]))
        journal["committed"] = True
        save(folder / "journal.json", journal)
        fence.release(); fence = None
        return {"status": "passed", "sessions": count, "sha256": intended}
    except Exception:
        # Keeper keeps admission closed until this recovery finishes or it handles EOF.
        recover(folder)
        if fence:
            deadline = time.monotonic() + 35
            while True:
                try:
                    original = attach(r.Server.discover(), fence)
                    original.health()
                    break
                except (OSError, r.Gate):
                    if time.monotonic() >= deadline:
                        raise r.Gate("Original server did not recover authenticated health")
                    time.sleep(.25)
            if r.digest(original.executable) != journal["original"]:
                raise r.Gate("Rollback executable mismatch")
            fence.release(); fence = None
        raise
    finally:
        if fence:
            fence.process.stdin.close()
            fence.process.wait(timeout=100)


def main():
    os.umask(0o077)
    if sys.argv[1] == "check":
        server = r.Server.discover(); server.health()
        if r.digest(server.executable) != r.STOCK_SHA256:
            raise r.Gate("Unexpected installed executable")
        contexts = r.inventory(server)
        missing = archive_scope(server, contexts)
        count = idle(server, contexts, missing, True)
        snapshots = list((SHARED / "snapshots").iterdir())
        if count < 135 or len(snapshots) < 7:
            raise r.Gate("Session or shared-memory snapshot set incomplete")
        command = [sys.executable, "-c", "import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_MARK,1234567); s.close()"]
        if os.geteuid() != 0: command = ["sudo", "-n", *command]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for binary in ("iptables", "ip6tables"):
            prefix = [] if os.geteuid() == 0 else ["sudo", "-n"]
            subprocess.run([*prefix, binary, "--wait", "5", "-S"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Bootstrap read-only preflight passed: {count} sessions; {len(snapshots)} snapshots; no queued work, PTYs or archived process references. Admission capabilities available.")
        return
    if sys.argv[1] == "recover":
        recover(Path(sys.argv[2]))
        return
    request = json.loads(Path(sys.argv[2]).read_text())
    rollback = request.get("operation") == "rollback"
    confirmation = "I-APPROVE-OPENCODE-BOOTSTRAP-ROLLBACK" if rollback else "I-APPROVE-OPENCODE-BOOTSTRAP-46990012307"
    if request.get("approval") != confirmation:
        raise r.Gate("Separate owner confirmation required")
    run = request["run_id"]
    if not re.fullmatch(r"[0-9]{1,20}", run):
        raise r.Gate("Invalid run ID")
    root = r.state_root()
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise r.Gate("Unsafe controller state root")
    folder = root / run
    folder.mkdir(mode=0o700)
    rollback_source = None
    if rollback:
        previous = request.get("backup_run_id", "")
        if not re.fullmatch(r"[0-9]{1,20}", previous):
            raise r.Gate("Invalid apply operation ID")
        rollback_source = root / previous / "binary/opencode.original"
        journal = json.loads((root / previous / "journal.json").read_text())
        if not journal.get("committed") or journal["intended"] != CANDIDATE or r.digest(rollback_source) != r.STOCK_SHA256:
            raise r.Gate("Rollback source does not match a completed bootstrap installation")
    with (root / "controller.lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            result = transaction(folder, Path(sys.argv[2]).with_name("opencode"), rollback_source=rollback_source)
        except Exception as error:
            result = {"status": "blocked-or-rolled-back", "detail": str(error) if isinstance(error, r.Gate) else type(error).__name__}
        save(folder / "result.json", result)


if __name__ == "__main__":
    main()
