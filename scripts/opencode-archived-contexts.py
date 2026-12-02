#!/usr/bin/env python3
"""Черновик подтверждения происхождения архивных временных каталогов.

Скрипт только читает базу OpenCode и печатает JSON в stdout. Файл он не создаёт и
ничего не меняет: происхождение каталогов подтверждает владелец, вписав причину.

    python3 scripts/opencode-archived-contexts.py           # черновик в stdout
    python3 scripts/opencode-archived-contexts.py --write   # записать черновик
                                                            # (пустые причины
                                                            # остаются невалидными)

Пока в записи нет причины, установка остаётся заблокированной: загрузчик
подтверждений в opencode-codespace-rollout.py отвергает такую запись. Список
идентификаторов сессий берётся из базы и сверяется с ней при проверке, поэтому
подтверждение нельзя «подогнать» количеством.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sqlite3
import sys
from contextlib import closing

EPHEMERAL_ROOTS = ("/tmp", "/var/tmp", "/dev/shm")
TARGET = pathlib.Path.home() / ".local/state/opencode-rollout" / "archived-contexts.json"


def ephemeral_scope(path):
    resolved = os.path.normpath(path)
    for root in EPHEMERAL_ROOTS:
        if resolved == root or resolved.startswith(root + os.sep):
            return root
    return None


def state_of(path):
    try:
        path.stat()
    except FileNotFoundError:
        return "broken-symlink" if path.is_symlink() else "missing-directory"
    except OSError:
        return "unavailable"
    return "accessible" if os.access(path, os.X_OK) else "permission-denied"


def database_path():
    data = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local/share")
    return (data / "opencode" / os.environ.get("OPENCODE_DB", "opencode.db")).resolve(strict=True)


def draft(database):
    """Черновик по данным базы: каталоги, которых нет на диске, и их сессии."""
    missing = {}
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        for directory, session_id, updated in db.execute(
                "SELECT directory, id, time_updated FROM session ORDER BY directory, id"):
            if not directory:
                continue
            path = pathlib.Path(directory)
            if state_of(path) == "missing-directory" and ephemeral_scope(directory):
                entry = missing.setdefault(directory, {"sessions": [], "last_update": 0})
                entry["sessions"].append(session_id)
                entry["last_update"] = max(entry["last_update"], updated or 0)
    entries = [{"directory": directory, "sessions": sorted(data["sessions"]),
                "last_update": data["last_update"], "reason": ""}
               for directory, data in sorted(missing.items())]
    return {"version": 2, "entries": entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="записать черновик в файл подтверждения")
    parser.add_argument("--file", type=pathlib.Path, default=TARGET, help="куда писать (по умолчанию стандартный путь)")
    options = parser.parse_args()
    payload = json.dumps(draft(database_path()), ensure_ascii=False, indent=2) + "\n"
    if not options.write:
        sys.stdout.write(payload)
        return 0
    options.file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        handle = os.open(options.file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print(f"{options.file} уже существует; удалите его вручную, если черновик нужен заново.", file=sys.stderr)
        return 1
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(payload)
    os.chmod(options.file, 0o600)
    print(f"Черновик записан: {options.file}. Впишите причину в каждую запись — "
          f"без причины установка остаётся заблокированной.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
