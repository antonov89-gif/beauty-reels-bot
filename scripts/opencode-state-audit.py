#!/usr/bin/env python3
"""Capture and compare OpenCode session history, memory, Skills, and MCP during maintenance."""
import argparse
import base64
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlencode

VERSION = "1.19.6"
SESSION_TABLES = {
    "session": "id",
    "message": "id",
    "part": "id",
    "todo": "session_id, position",
    "session_message": "id",
    "session_input": "id",
    "session_context_epoch": "session_id",
}
SECTIONS = ("sessions", "memory", "skills", "mcp", "projects")


def file_hash(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def inspect_paths(paths):
    def visit(path, ancestors):
        target = path.resolve(strict=True)
        link = str(target) if path.is_symlink() else None
        if target.is_file():
            return {"sha256": file_hash(target), "link": link}
        if not target.is_dir() or target in ancestors:
            raise ValueError("Cannot fingerprint a special file or cyclic directory link.")
        return {"files": {entry.name: visit(entry, ancestors | {target}) for entry in sorted(path.iterdir())},
                "link": link}

    return {str(path.absolute()): visit(path.absolute(), set()) for path in paths}


def database_snapshot(database, backup):
    uri = database.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as source:
        if backup:
            deadline = time.monotonic() + 120

            def progress(_status, _remaining, _total):
                if time.monotonic() > deadline:
                    raise TimeoutError("Session database backup exceeded 120 seconds.")

            with closing(sqlite3.connect(backup)) as destination:
                source.backup(destination, pages=256, progress=progress)
            return database_snapshot(backup, None)
        source.execute("BEGIN")
        if source.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Session database failed SQLite quick_check.")
        tables = {}
        for table, order in SESSION_TABLES.items():
            digest = hashlib.sha256()
            count = 0
            for row in source.execute(f'SELECT * FROM "{table}" ORDER BY {order}'):
                digest.update(repr(row).encode("utf-8") + b"\n")
                count += 1
            tables[table] = {"count": count, "sha256": digest.hexdigest()}
        return tables


def project_snapshot(port, projects):
    password = os.environ.get("OPENCODE_SERVER_PASSWORD")
    if not password:
        raise ValueError("Export the existing OpenCode Basic auth credentials before capturing.")
    username = os.environ.get("OPENCODE_SERVER_USERNAME", "opencode")
    auth = "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()

    def get(path, headers, expected=200):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET", path, headers={"Connection": "close", "Accept": "*/*", **headers})
            response = conn.getresponse()
            if response.status != expected:
                raise ValueError(f"OpenCode {path.split('?')[0]} returned {response.status}; expected {expected}.")
            if expected == 200:
                return json.loads(response.read())
        except TimeoutError as error:
            raise ValueError(f"OpenCode {path.split('?')[0]} did not respond before the timeout.") from error
        finally:
            conn.close()

    headers = {"Authorization": auth}
    get("/global/health", {}, expected=401)
    health = get("/global/health", headers)
    if health.get("version") != VERSION or health.get("healthy") is not True:
        raise ValueError(f"Expected a healthy OpenCode {VERSION} server.")
    snapshots = {}
    for project in projects:
        directory = project.resolve(strict=True)
        if not directory.is_dir():
            raise ValueError("Each project must be an existing directory.")
        query = "?" + urlencode({"directory": str(directory)})
        active = get("/session/status" + query, headers)
        if not isinstance(active, dict) or any(item["type"] != "idle" for item in active.values()):
            raise ValueError("Project has active sessions. Capture after the work finishes.")
        sessions = get("/session" + query, headers)
        skills = get("/skill" + query, headers)
        mcp = get("/mcp" + query, headers)
        if not isinstance(sessions, list) or not isinstance(skills, list) or not isinstance(mcp, dict):
            raise ValueError("Unexpected session, Skills, or MCP response shape.")
        snapshots[str(directory)] = {
            "sessions": sorted(session["id"] for session in sessions),
            "skills": {
                skill["name"]: hashlib.sha256(json.dumps(skill, sort_keys=True).encode()).hexdigest()
                for skill in skills
            },
            "mcp": {name: state["status"] for name, state in mcp.items()},
        }
    return snapshots


def capture(args):
    paths = {"memory": args.memory, "skills": args.skills, "mcp": args.mcp_config}
    output = args.output_dir.resolve()
    for entries in paths.values():
        if any(output.is_relative_to(entry.resolve(strict=True)) for entry in entries):
            raise ValueError("Snapshot directory must be outside the audited paths.")
    projects = project_snapshot(args.port, args.project)
    files = {name: inspect_paths(entries) for name, entries in paths.items()}
    args.output_dir.mkdir(mode=0o700)
    backup = output / "opencode.db" if args.backup_db else None
    sessions = database_snapshot(args.database, backup)
    manifest = {"version": VERSION, "sessions": sessions, **files, "projects": projects}
    with (output / "state.json").open("x") as handle:
        json.dump(manifest, handle, sort_keys=True, indent=2)
        handle.write("\n")
    print("Captured sessions, memory, Skills, MCP, and authenticated local API state.")


def compare(before, after):
    if before.resolve(strict=True) == after.resolve(strict=True):
        raise ValueError("Provide two separate snapshots.")
    snapshots = [json.loads((folder / "state.json").read_text()) for folder in (before, after)]
    for snapshot in snapshots:
        if snapshot.get("version") != VERSION or any(not snapshot.get(section) for section in SECTIONS):
            raise ValueError(f"Expected two complete OpenCode {VERSION} snapshots.")
    changed = [section for section in SECTIONS if snapshots[0][section] != snapshots[1][section]]
    if changed:
        raise ValueError("Snapshot differences in " + ", ".join(changed) + ".")
    print("Session history, memory, Skills, MCP, and project API inventories match.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    snapshot = commands.add_parser("capture")
    snapshot.add_argument("output_dir", type=Path)
    snapshot.add_argument("--database", type=Path, required=True)
    snapshot.add_argument("--port", type=int, default=4096)
    for name in ("project", "memory", "skills", "mcp-config"):
        snapshot.add_argument("--" + name, type=Path, action="append", required=True)
    snapshot.add_argument("--backup-db", action="store_true")
    diff = commands.add_parser("compare")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "capture":
            capture(args)
        else:
            compare(args.before, args.after)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError,
            sqlite3.Error, http.client.HTTPException) as error:
        parser.exit(1, f"OpenCode state audit stopped: {error}\n")


if __name__ == "__main__":
    main()
