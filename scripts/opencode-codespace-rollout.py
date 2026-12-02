#!/usr/bin/env python3
"""Read-only preflight and guarded maintenance of the existing OpenCode server."""
import argparse
import base64
from contextlib import closing
from dataclasses import dataclass
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
from urllib.parse import urlencode

PORT = 4096
VERSION = "1.19.6"
STOCK_SHA256 = "aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173"


class Gate(ValueError):
    """Failure safe to print in the public Actions summary."""


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def guardian_audit():
    guardian = Path.home() / ".local/bin/omniroute-guardian.sh"
    if not guardian.exists():
        print("OmniRoute guardian: missing.")
        return
    info = guardian.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        print("OmniRoute guardian: ownership/type checks failed.")
        return
    result = subprocess.run(["bash", "-n", guardian], env={"PATH": os.defpath},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    if result.returncode != 0:
        print("OmniRoute guardian: Bash syntax check failed.")
        return
    raw = guardian.read_bytes()
    code = "\n".join(line.strip() for line in raw.decode().splitlines() if not line.lstrip().startswith("#"))
    indicators = {
        "existing-docker-start": r"\bdocker\s+(?:start|container\s+start)\b",
        "docker-compose": r"\bdocker(?:-compose|\s+compose)\b",
        "process-launch": r"\b(?:nohup|setsid|node|pm2|npm\s+(?:run|start))\b",
        "install-or-fetch": r"\b(?:npx|sudo|apt(?:-get)?|curl|wget)\b|\b(?:npm|pnpm|pip|bun)\s+(?:install|ci)\b|\b(?:git|docker)\s+(?:clone|pull|build)\b",
        "stop-or-delete": r"\b(?:kill|pkill|killall|rm|docker\s+(?:stop|restart|rm|run))\b",
        "sources-or-dynamic-execution": r"(?:^|[;&])\s*(?:source\b|\.\s|eval\b)|\bbash\s+-[a-z]*c\b",
        "port-20128": r"\b20128\b",
    }
    flags = [label for label, pattern in indicators.items() if re.search(pattern, code, re.M | re.I)]
    print("OmniRoute guardian: owner-controlled regular file, Bash syntax OK.")
    print(f"OmniRoute guardian SHA-256: {hashlib.sha256(raw).hexdigest()}")
    print("OmniRoute guardian static indicators: " + (", ".join(flags) or "none"))


def listener_pids():
    rows = subprocess.run(["ss", "-Hltnp", f"sport = :{PORT}"], capture_output=True,
                          text=True, check=True, timeout=5).stdout.splitlines()
    pids = frozenset(int(pid) for row in rows for pid in re.findall(r"\bpid=(\d+)", row))
    if rows and (len(pids) != 1 or any("pid=" not in row for row in rows)):
        raise Gate("The OpenCode listener has an ambiguous or unowned PID.")
    return pids


@dataclass
class Server:
    pid: int
    executable: Path
    cwd: Path
    argv: list
    env: dict

    @classmethod
    def discover(cls):
        pids = listener_pids()
        if not pids:
            raise Gate("The existing OpenCode listener is unavailable.")
        pid = next(iter(pids))
        path = Path("/proc") / str(pid)
        if path.stat().st_uid != os.getuid():
            raise Gate("The server is owned by a different user.")
        argv = [os.fsdecode(value) for value in (path / "cmdline").read_bytes().split(b"\0") if value]
        if not argv or "serve" not in argv[1:] or Path(argv[0]).name != "opencode":
            raise Gate("Port 4096 is not held by a recognized OpenCode serve process.")
        env = dict(os.fsdecode(value).split("=", 1) for value in (path / "environ").read_bytes().split(b"\0") if value)
        executable = (path / "exe").resolve(strict=True)
        return cls(pid, executable, (path / "cwd").resolve(strict=True), argv, env)

    def get(self, route, query=None, anonymous=False, accepted=(200,)):
        connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=12)
        headers = {"Connection": "close"}
        if not anonymous:
            password = self.env.get("OPENCODE_SERVER_PASSWORD")
            if not password:
                raise Gate("The running server does not expose its existing Basic auth configuration to its owner.")
            user = self.env.get("OPENCODE_SERVER_USERNAME", "opencode")
            headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        try:
            connection.request("GET", route + ("?" + urlencode(query) if query else ""), headers=headers)
            response = connection.getresponse()
            if response.status not in accepted:
                raise Gate(f"OpenCode {route} returned HTTP {response.status}.")
            return (response.status, json.loads(response.read(32 * 1024 * 1024))) if response.status == 200 else (response.status, None)
        finally:
            connection.close()

    def health(self):
        self.get("/global/health", anonymous=True, accepted=(401,))
        _, body = self.get("/global/health")
        if body.get("version") != VERSION or body.get("healthy") is not True:
            raise Gate("The server is not a healthy OpenCode 1.19.6 instance.")

    def base(self, category):
        fallback = {"CONFIG": ".config", "DATA": ".local/share", "STATE": ".local/state", "CACHE": ".cache"}
        home = Path(self.env.get("HOME", str(Path.home())))
        return Path(self.env.get(f"XDG_{category}_HOME") or home / fallback[category]) / "opencode"

    def database(self):
        configured = self.env.get("OPENCODE_DB", "opencode.db")
        if configured == ":memory:":
            raise Gate("A persistent OpenCode database is required.")
        return (self.base("DATA") / configured).resolve(strict=True)


def inventory(server):
    database = server.database()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        workspaces = {key: (kind, directory) for key, kind, directory in db.execute("SELECT id,type,directory FROM workspace")}
        contexts = {(str(server.cwd), None)}
        for key, root, sandboxes in db.execute("SELECT id,worktree,sandboxes FROM project"):
            if (key, root) != ("global", "/"):
                contexts.add((root, None))
            contexts.update((path, None) for path in json.loads(sandboxes))
        contexts.update((root, None) for (root,) in db.execute("SELECT directory FROM project_directory WHERE directory != '/'"))
        for directory, workspace in db.execute("SELECT DISTINCT directory,workspace_id FROM session"):
            if directory:
                contexts.add((directory, workspace))
            elif workspace is None:
                raise Gate("Some session directories are unknown. Cross-project idleness cannot be confirmed.")
            if workspace and workspace not in workspaces:
                raise Gate("A session references an unknown workspace.")
        for key, (kind, directory) in workspaces.items():
            if kind != "worktree" or not directory or not Path(directory).is_dir():
                raise Gate("A remote or unavailable workspace prevents a complete activity check.")
            contexts.add((directory, key))
        if any(not isinstance(directory, str) or not Path(directory).is_absolute() for directory, _ in contexts):
            raise Gate("A registered project has an invalid directory.")
        return sorted(contexts, key=lambda item: (item[0], item[1] or ""))


def query_for(context):
    directory, workspace = context
    query = {"directory": directory}
    if workspace:
        query["workspace"] = workspace
    return query


def require_idle(server, contexts):
    busy = 0
    for context in contexts:
        _, states = server.get("/session/status", query_for(context))
        if not isinstance(states, dict) or any(not isinstance(item, dict) or "type" not in item for item in states.values()):
            raise Gate("OpenCode session status has an unexpected shape.")
        busy += sum(item["type"] != "idle" for item in states.values())
    if busy:
        raise Gate(f"Active OpenCode session statuses found: {busy}.")


def preflight():
    guardian_audit()
    server = Server.discover()
    server.health()
    print(f"Installed OpenCode {VERSION} SHA-256: {digest(server.executable)}")
    print("OpenCode Basic auth and health: HTTP 401/200.")
    contexts = inventory(server)
    require_idle(server, contexts)
    print(f"Idle local project/worktree contexts: {len(contexts)}.")
    status, _ = server.get("/command", {"directory": str(server.cwd)}, accepted=(200, 499))
    print(f"Current /command: HTTP {status}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check",))
    parser.parse_args()
    try:
        preflight()
    except Gate as error:
        parser.exit(1, f"Preflight blocked: {error}\n")
    except (OSError, ValueError, TypeError, sqlite3.Error, subprocess.SubprocessError, http.client.HTTPException) as error:
        parser.exit(1, f"Preflight blocked ({type(error).__name__}).\n")


if __name__ == "__main__":
    main()
