#!/usr/bin/env python3
"""Privileged, temporary deny rules; authenticated controller GETs use SO_MARK.

Runs in a separate process. EOF triggers owner-uid recovery before reopening.
No password, token, response body or environment is printed to Actions.
"""
import http.client
import base64
import fcntl
import json
import os
import select
import socket
import stat
import subprocess
import sys
from pathlib import Path


def main():
    if os.geteuid() != 0:
        raise RuntimeError("Admission fence requires existing noninteractive sudo")
    config = json.loads(sys.stdin.readline())
    folder = Path(config["folder"])
    owner, group = config["uid"], config["gid"]
    info = folder.lstat()
    if info.st_uid != owner or info.st_mode & 0o077 or folder.is_symlink():
        raise RuntimeError("Unsafe transaction folder")
    ports = config["ports"]
    if len(ports) != 2 or any(not isinstance(p, int) or not 1024 <= p <= 65535 for p in ports):
        raise RuntimeError("Invalid fenced ports")
    mark = config["mark"]
    if not isinstance(mark, int) or not 1 <= mark < 2**31:
        raise RuntimeError("Invalid controller mark")
    chain = "OCM_" + format(mark, "08x")
    installed, linked = [], []
    release = False

    # The keeper owns the existing guardian lock for the entire fenced interval,
    # including recovery after controller/SSH death. A check-and-release would
    # leave a launch race at stop/switch, and a controller-only lock would die
    # before this independent keeper has completed rollback.
    journal = json.loads((folder / "journal.json").read_text())
    managed = Path(journal["server"]["env"]["HOME"]) / ".local/share/opencode-managed/opencode"
    if (journal["original"] != journal["intended"]
            and Path(journal["server"]["executable"]) != managed):
        raise RuntimeError("Binary replacement is restricted to the approved managed path")
    state = Path(journal["server"]["env"]["HOME"]) / ".local/state"
    state_info = state.lstat()
    if (not stat.S_ISDIR(state_info.st_mode) or state.is_symlink()
            or state_info.st_uid != owner or state_info.st_mode & 0o022):
        raise RuntimeError("Unsafe existing guardian lock directory")
    lock_path = state / "opencode-guardian.lock"
    try:
        lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        os.fchown(lock_fd, owner, group)
    except FileExistsError:
        lock_fd = os.open(lock_path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    lock_info = os.fstat(lock_fd)
    if (not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != owner
            or lock_info.st_nlink != 1 or stat.S_IMODE(lock_info.st_mode) != 0o600):
        raise RuntimeError("Unsafe existing guardian lock")
    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def command(binary, *args):
        subprocess.run([binary, "--wait", "5", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    def reply(value):
        print(json.dumps(value), flush=True)

    def recover():
        def drop():
            os.setgroups([])
            os.setgid(group)
            os.setuid(owner)
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("opencode-bootstrap-maintenance.py")),
                                 "recover", str(folder)], preexec_fn=drop, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=90)
        if result.returncode != 0:
            return False
        journal = json.loads((folder / "journal.json").read_text())
        env = journal["server"]["env"]
        credentials = env.get("OPENCODE_SERVER_USERNAME", "opencode") + ":" + env["OPENCODE_SERVER_PASSWORD"]
        auth = "Basic " + base64.b64encode(credentials.encode()).decode()
        for headers, expected in (({}, 401), ({"Authorization": auth}, 200)):
            c = http.client.HTTPConnection("127.0.0.1", ports[0], timeout=15)
            try:
                s = socket.socket(); s.settimeout(15)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_MARK, mark)
                s.connect(("127.0.0.1", ports[0])); c.sock = s
                c.request("GET", "/global/health", headers=headers)
                response = c.getresponse(); body = response.read(4096)
                if response.status != expected or (expected == 200 and json.loads(body).get("healthy") is not True):
                    return False
            finally:
                c.close()
        result = {"status": "passed" if journal.get("committed") else "rolled-back",
                  "detail": "Independent keeper completed recovery after controller exit",
                  "sha256": journal["intended"] if journal.get("committed") else journal["original"]}
        # Durable keeper evidence remains available if the controller later writes
        # a generic blocked result, or dies before writing any final result.
        if not journal.get("committed"):
            closure = folder / ".keeper-closed.tmp"
            with closure.open("w") as f:
                json.dump({"status": "rolled-back", "sha256": journal["original"],
                           "authenticated_health": True}, f)
                f.flush(); os.fsync(f.fileno())
            os.chmod(closure, 0o600); os.chown(closure, owner, group)
            os.replace(closure, folder / "keeper-closed.json")
            directory_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try: os.fsync(directory_fd)
            finally: os.close(directory_fd)
        temporary = folder / ".keeper-result.tmp"
        with temporary.open("w") as f:
            json.dump(result, f); f.flush(); os.fsync(f.fileno())
        os.chmod(temporary, 0o600); os.chown(temporary, owner, group)
        os.replace(temporary, folder / "result.json")
        return True

    try:
        for binary in ("iptables", "ip6tables"):
            command(binary, "-N", chain)
            installed.append(binary)
            command(binary, "-A", chain, "-m", "mark", "--mark", str(mark), "-j", "RETURN")
            command(binary, "-A", chain, "-p", "tcp", "-m", "multiport", "--dports", ",".join(map(str, ports)), "-j", "DROP")
            command(binary, "-I", "INPUT", "1", "-j", chain)
            linked.append(binary)
        reply({"ready": True})
        # Bounded maintenance; no Codespace keepalive or idle timeout changes.
        deadline = __import__("time").monotonic() + 540
        while True:
            remaining = deadline - __import__("time").monotonic()
            if remaining <= 0 or not select.select([sys.stdin], [], [], remaining)[0]:
                break
            line = sys.stdin.readline()
            if not line:
                break
            request = json.loads(line)
            if request.get("op") == "release":
                current = json.loads((folder / "journal.json").read_text())
                release = bool(current.get("committed")) or recover()
                if not release:
                    raise RuntimeError("Recovery closure not confirmed; admission remains closed")
                reply({"released": True})
                return
            if request.get("op") == "quiesce":
                # Only after the controller has proved idleness. Discard existing
                # keepalive buffers so blocked packets cannot replay on reopening.
                for port in ports:
                    subprocess.run(["ss", "-K", "sport", "=", ":" + str(port)], check=True,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                reply({"quiesced": True})
                continue
            if request.get("op") != "get":
                raise RuntimeError("Unknown fence request")
            route = request["route"]
            if not isinstance(route, str) or not route.startswith("/") or "\r" in route or "\n" in route:
                raise RuntimeError("Invalid controller route")
            timeout = 3 if route == "/global/health" else 15
            connection = http.client.HTTPConnection("127.0.0.1", ports[0], timeout=timeout)
            try:
                sock = socket.socket()
                sock.settimeout(timeout)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_MARK, mark)
                sock.connect(("127.0.0.1", ports[0]))
                connection.sock = sock
                connection.request("GET", route, headers=request.get("headers", {}))
                response = connection.getresponse()
                if route.split("?", 1)[0] == "/event":
                    # HTTPResponse.readline decodes chunked transfer framing; .fp does not.
                    lines = []
                    for _ in range(16):
                        line = response.readline(8192)
                        if not line: break
                        lines.append(line.decode(errors="replace"))
                        if line.startswith(b"data:"): break
                    body = "".join(lines)
                else:
                    body = response.read(32*1024*1024).decode()
                reply({"status": response.status, "body": body, "content_type": response.getheader("Content-Type", "")})
            except Exception as error:
                reply({"error": type(error).__name__})
            finally:
                connection.close()
        release = recover()
    except Exception:
        # Partial rule installation is safe to unwind before the controller can mutate.
        release = len(linked) < 2 or recover()
        raise
    finally:
        if release or len(linked) < 2:
            for binary in reversed(linked):
                command(binary, "-D", "INPUT", "-j", chain)
            for binary in reversed(installed):
                command(binary, "-F", chain)
                command(binary, "-X", chain)
        # A failed recovery deliberately leaves deny rules in place for operator recovery.


if __name__ == "__main__":
    main()
