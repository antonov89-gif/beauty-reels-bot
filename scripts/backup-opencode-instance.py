#!/usr/bin/env python3
"""Create a private, read-only snapshot of OpenCode state before repair."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tarfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import importlib.util

spec = importlib.util.spec_from_file_location("rollout", Path(__file__).with_name("opencode-codespace-rollout.py"))
rollout = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rollout
spec.loader.exec_module(rollout)


def main(run_id):
    if not run_id.isdigit() or len(run_id) > 20:
        raise ValueError("Invalid backup run identifier.")
    server = rollout.Server.discover()
    server.health()
    contexts = rollout.inventory(server)
    database = server.database()
    home = Path(server.env.get("HOME", str(Path.home()))).resolve(strict=True)
    root = home / ".local/state/opencode-stability-backups" / run_id
    root.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.exists() or root.is_symlink():
        raise ValueError("A backup already exists for this run; refusing to overwrite it.")
    root.mkdir(mode=0o700)
    os.chmod(root.parent, 0o700)

    # SQLite's online backup API includes committed WAL data without stopping OpenCode.
    db_copy = root / "opencode.db"
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=10) as source, sqlite3.connect(db_copy) as target:
        deadline = time.monotonic() + 180
        def progress(_status, _remaining, _total):
            if time.monotonic() > deadline:
                raise TimeoutError("SQLite snapshot exceeded its limit.")
        source.backup(target, pages=512, progress=progress)
    os.chmod(db_copy, 0o600)
    with sqlite3.connect(db_copy) as check:
        if check.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Backed-up session database failed SQLite quick_check.")
        session_count = check.execute("SELECT COUNT(*) FROM session").fetchone()[0]

    config_base = server.base("CONFIG")
    data_base = server.base("DATA")
    state_base = server.base("STATE")
    candidates = {
        home / ".config/opencode-server.env",
        config_base,
        data_base / "auth.json",
        data_base / "patches",
        data_base / "memory",
        state_base / "opencode/memory",
        home / ".opencode",
        home / ".agents",
        home / ".codex",
        home / ".config/agents",
        home / ".config/skills",
        home / ".config/omniroute",
        home / ".config/freellmapi",
        home / ".config/antigravity",
        home / ".gemini",
        home / ".config/gemini",
        home / ".local/bin/omniroute-guardian.sh",
        home / ".local/bin/freellmapi-guardian.sh",
        home / "youtube-factory/vendor/omniroute/.env",
        home / "youtube-factory/vendor/omniroute/package.json",
        home / "youtube-factory/vendor/freellmapi/.env",
        home / "youtube-factory/vendor/freellmapi/package.json",
        home / "youtube-factory/vendor/freellmapi/server/package.json",
        home / "youtube-factory/vendor/freellmapi/server/config",
        home / ".local/share/opencode/patches",
    }
    for directory, _workspace in contexts:
        project = Path(directory)
        if project.is_dir():
            candidates.update({project / ".opencode", project / ".agents", project / ".codex",
                               project / "AGENTS.md", project / "patches"})
    # The patch under review and the installed binary are also captured when present.
    candidates.add(server.executable)
    candidates.update(Path(home / ".local/share/opencode/patches").glob("*.patch"))
    candidates.add(Path("/workspaces/.arena-shared-memory"))
    sources = []
    for path in sorted(candidates, key=str):
        try:
            if path.exists() and not path.is_symlink() and (path.is_file() or path.is_dir()):
                resolved = path.resolve(strict=True)
                if resolved == root or root in resolved.parents:
                    raise ValueError("Backup target overlaps the snapshot itself.")
                sources.append(path)
        except OSError:
            raise ValueError("A required backup source could not be inspected.")

    # Fail before archiving if selected sources cannot fit; never prune or delete originals.
    def size(path):
        if path.is_file():
            return path.stat().st_size
        return sum(entry.stat(follow_symlinks=False).st_size for current, dirs, files in os.walk(path, followlinks=False)
                   for entry in [Path(current) / name for name in files] if not entry.is_symlink())
    estimate = sum(size(path) for path in sources)
    free = shutil.disk_usage(root).free
    if estimate * 1.1 + db_copy.stat().st_size > free:
        raise ValueError("Insufficient free disk for a complete selected-state backup.")

    archive_path = root / "state-files.tar"
    index = []
    with tarfile.open(archive_path, "w") as archive:
        for index_number, source in enumerate(sources):
            arcname = f"state/{index_number}"
            archive.add(source, arcname=arcname, recursive=True)
            index.append({"source": str(source), "archive": arcname})
    os.chmod(archive_path, 0o600)
    api = {}
    for context in contexts:
        directory = Path(context[0])
        if not directory.is_dir():
            continue
        query = rollout.query_for(context)
        entry = {}
        for route in ("/session", "/agent", "/skill", "/mcp"):
            try:
                _status, body = server.get(route, query)
                entry[route] = body
            except Exception as error:
                raise ValueError(f"Authenticated inventory failed for {route}: {type(error).__name__}.") from error
        api[str(directory)] = entry
    api_path = root / "api-inventory.json"
    api_path.write_text(json.dumps(api, sort_keys=True, ensure_ascii=False, indent=2) + "\n")
    os.chmod(api_path, 0o600)
    manifest = {
        "format": 1,
        "run_id": run_id,
        "codespace": os.environ.get("CODESPACE_NAME", "existing-codespace"),
        "opencode_version": rollout.VERSION,
        "binary_sha256": rollout.digest(server.executable),
        "database_sha256": rollout.digest(db_copy),
        "database_quick_check": "ok",
        "session_count": session_count,
        "registered_contexts": len(contexts),
        "missing_contexts": [str(Path(path)) for path, _ in contexts if not Path(path).is_dir()],
        "file_sources": index,
        "file_archive_sha256": rollout.digest(archive_path),
        "api_inventory_sha256": rollout.digest(api_path),
        "free_disk_bytes_after": shutil.disk_usage(root).free,
    }
    manifest_path = root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    os.chmod(manifest_path, 0o600)
    print(json.dumps({"status": "backup-created", "run_id": run_id, "session_count": session_count,
                      "contexts": len(contexts), "missing_contexts": len(manifest["missing_contexts"]),
                      "missing_context_paths": manifest["missing_contexts"],
                      "manifest_sha256": rollout.digest(manifest_path), "directory_mode": "0700"}))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main(sys.argv[1])
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, tarfile.TarError, TimeoutError) as error:
        raise SystemExit(f"Backup stopped safely: {error}")
