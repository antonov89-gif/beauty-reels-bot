#!/usr/bin/env python3
"""Read-only preflight and guarded maintenance of the existing OpenCode server."""
import argparse
import base64
from contextlib import closing
from dataclasses import dataclass
import fcntl
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import signal
import shutil
import sqlite3
import stat
import subprocess
import tarfile
import time
from urllib.parse import urlencode

PORT = 4096
VERSION = "1.19.6"
STOCK_SHA256 = "aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173"
CONFIG_FILES = ("opencode.json", "opencode.jsonc", "config.json", "tui.json", "tui.jsonc")


class Gate(ValueError):
    """Failure safe to print in the public Actions summary."""


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()



def guardian_content_summary(code):
    """Coarse static evidence only; no source lines, URLs, or arguments in CI."""
    install = re.compile(r"\b(?:apt(?:-get)?|npm|pnpm|yarn|pip3?|bun|uv)\s+(?:install|ci|add|sync)\b"
                         r"|\b(?:npx|bunx)\b|\bgit\s+clone\b|\bdocker(?:\s+compose)?\s+(?:pull|build)\b", re.I)
    fetch = re.compile(r"\b(?:curl|wget)\b", re.I)
    urls = re.compile(r"""https?://[^\s"'<>;|]+""", re.I)
    loopback = re.compile(r"https?://(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?(?:[/?#]|$)", re.I)
    variables = {}
    for name in ("HOST", "PORT"):
        matches = re.findall(rf"(?m)^\s*(?:export\s+)?{name}\s*=\s*([^;\n]+)", code)
        if not matches:
            continue
        value = matches[-1].strip().strip("'\"")
        default = re.search(r":-([^}]+)", value)
        value = default.group(1).strip("'\"") if default else value
        if name == "HOST" and re.fullmatch(r"[A-Za-z0-9.:-]+", value):
            variables[name.lower()] = value
        elif name == "PORT" and value.isdigit():
            variables[name.lower()] = value
    installs = local = nonlocal_literal = unresolved = 0
    for line in code.splitlines():
        installs += bool(install.search(line))
        if not fetch.search(line):
            continue
        targets = urls.findall(line)
        def is_loopback(url):
            if loopback.match(url):
                return True
            reference = re.search(r"//\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", url)
            return bool(reference and variables.get(reference.group(1).lower())
                        in ("127.0.0.1", "localhost", "::1"))
        local_count = sum(is_loopback(url) for url in targets)
        nonlocal_literal += sum(not is_loopback(url) for url in targets)
        if targets and local_count == len(targets):
            local += 1
        refs = re.findall(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)", line)
        unknown = [ref for ref in refs if ref.lower() not in variables]
        if not targets or unknown or "\x60" in line or "\\" in line:
            unresolved += 1
    print(f"OmniRoute guardian source indicators: install-command-lines={installs} "
          f"loopback-fetch-lines={local} nonloopback-literal-fetch-lines={nonlocal_literal} "
          f"fetch-lines-needing-review={unresolved}. Static evidence only; no command executed.")


def guardian_audit():
    guardian = Path.home() / ".local/bin/omniroute-guardian.sh"
    try:
        info = guardian.lstat()
    except FileNotFoundError:
        print("OmniRoute guardian: missing.")
        return
    regular = stat.S_ISREG(info.st_mode)
    owner = info.st_uid == os.getuid()
    safe_mode = not (info.st_mode & 0o022)
    print(f"OmniRoute guardian metadata: regular={regular} symlink={stat.S_ISLNK(info.st_mode)} "
          f"owner_matches={owner} mode={stat.S_IMODE(info.st_mode):04o}.")
    trusted_metadata = regular and owner and safe_mode
    if not trusted_metadata:
        print("OmniRoute guardian: ownership/type checks failed.")
    if not (regular and owner):
        return
    # Inspect as untrusted bytes only; never follow a link, execute the script,
    # publish its contents, or emit a trusted SHA for group-writable bytes.
    try:
        fd = os.open(guardian, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as handle:
            current = os.fstat(handle.fileno())
            if ((current.st_dev, current.st_ino, current.st_uid, current.st_mode)
                    != (info.st_dev, info.st_ino, info.st_uid, info.st_mode)):
                print("OmniRoute guardian: changed during inspection.")
                return
            raw = handle.read(64 * 1024 + 1)
            final = os.fstat(handle.fileno())
    except OSError:
        print("OmniRoute guardian: could not read an owner-controlled regular file.")
        return
    if (len(raw) > 64 * 1024 or
            (current.st_mode, current.st_size, current.st_mtime_ns, current.st_ctime_ns)
            != (final.st_mode, final.st_size, final.st_mtime_ns, final.st_ctime_ns)):
        print("OmniRoute guardian: file too large or changed during inspection.")
        return
    try:
        code = "\n".join(line.strip() for line in raw.decode().splitlines() if not line.lstrip().startswith("#"))
    except UnicodeDecodeError:
        print("OmniRoute guardian: not UTF-8 shell text.")
        return
    indicators = {
        "existing-docker-start": r"\bdocker\s+(?:start|container\s+start)\b",
        "docker-compose": r"\bdocker(?:-compose|\s+compose)\b",
        "process-launch": r"\b(?:nohup|setsid|node|pm2|npm\s+(?:run|start))\b",
        "installer-or-package-manager": r"\b(?:npx|sudo|apt(?:-get)?)\b|\b(?:npm|pnpm|pip|bun)\s+(?:install|ci)\b|\b(?:git|docker)\s+(?:clone|pull|build)\b",
        "fetch-command-present": r"\b(?:curl|wget)\b",
        "stop-or-delete": r"\b(?:kill|pkill|killall|rm|docker\s+(?:stop|restart|rm|run))\b",
        "sources-or-dynamic-execution": r"(?:^|[;&])\s*(?:source\b|\.\s|eval\b)|\bbash\s+-[a-z]*c\b",
        "port-20128": r"\b20128\b",
    }
    flags = [label for label, pattern in indicators.items() if re.search(pattern, code, re.M | re.I)]
    print("OmniRoute guardian static indicators (not an execution approval): " + (", ".join(flags) or "none"))
    guardian_content_summary(code)
    if not trusted_metadata:
        print("OmniRoute guardian: no executable invocation or trusted SHA reported.")
        return
    result = subprocess.run(["bash", "-n"], input=raw, env={"PATH": os.defpath},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    if result.returncode != 0:
        print("OmniRoute guardian: Bash syntax check failed.")
        return
    print("OmniRoute guardian: owner-controlled regular file, Bash syntax OK.")
    print(f"OmniRoute guardian SHA-256: {hashlib.sha256(raw).hexdigest()}")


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
    start_time: str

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
        return cls(pid, executable, (path / "cwd").resolve(strict=True), argv, env, pid_start(pid))

    def get(self, route, query=None, anonymous=False, accepted=(200,)):
        connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=12)
        headers = {"Connection": "close", "Accept": "*/*"}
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
    if server.env.get("OPENCODE_WORKSPACE_ID"):
        raise Gate("This endpoint is pinned to one workspace; all-project idleness cannot be proven.")
    database = server.database()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        workspaces = {key: (kind, directory) for key, kind, directory in db.execute("SELECT id,type,directory FROM workspace")}
        contexts = {(str(server.cwd), None)}
        primary = Path(server.env["HOME"]) / "youtube-factory"
        if primary.is_dir():
            contexts.add((str(primary), None))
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
    """Установка начинается только при доказанной пассивности всех контекстов.

    Каждый каталог опрашивается отдельным запросом с ?directory=: состояние
    экземпляра в OpenCode 1.19.6 привязано к directory, поэтому «глобального»
    ответа не существует. Для архивных каталогов запрос работает так же, а
    дополнительно проверяются история сессий и процессы. Любая неопределённость —
    отказ, а не «наверное, всё в порядке».
    """
    live, archived, blocking = split_contexts(contexts)
    if blocking:
        raise Gate("A registered context outside the ephemeral temp scope is unavailable.")
    busy_total = 0
    for context in live:
        busy, terminals = directory_activity(server, context)
        if busy is None:
            raise Gate("OpenCode session status has an unexpected shape.")
        busy_total += len(busy) + terminals
    if busy_total:
        raise Gate(f"Active OpenCode session or terminal statuses found: {busy_total}.")
    if archived:
        try:
            blocked = archived_context_report(server, archived, False)
        except (OSError, ValueError) as error:
            raise Gate(f"Archived temporary contexts could not be inspected ({type(error).__name__}).")
        if blocked:
            raise Gate("Archived temporary contexts did not prove inactivity; installation remains blocked.")
    database = server.database()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        tool_calls = db.execute("""
            SELECT COUNT(*) FROM part
            WHERE json_extract(data, '$.type') = 'tool'
              AND json_extract(data, '$.state.status') IN ('pending', 'running')
        """).fetchone()[0]
        pending = db.execute("SELECT COUNT(*) FROM session_input WHERE promoted_seq IS NULL").fetchone()[0]
    if tool_calls or pending:
        raise Gate(f"Unfinished tool calls or queued inputs remain ({tool_calls} tools, {pending} inputs).")


def pid_start(pid):
    return (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()[19]


def state_root():
    return Path.home() / ".local/state/opencode-rollout"


def memory_roots(server, contexts, requested):
    if not isinstance(requested, list) or any(not isinstance(path, str) or not Path(path).is_absolute() for path in requested):
        raise Gate("memory_paths must be a JSON array of absolute paths.")
    inferred = {Path("/workspaces/.arena-shared-memory"), server.base("DATA") / "memory", server.base("CONFIG") / "memory", server.base("STATE") / "memory"}
    inferred.update(Path(directory) / ".opencode/memory" for directory, _ in contexts if directory != "/")
    paths = {Path(path) for path in requested} | {path for path in inferred if path.exists()}
    if any(path == Path("/") or not path.exists() for path in paths):
        raise Gate("A declared memory path is invalid or missing.")
    return paths


def describe_context_path(path):
    try:
        info = path.stat()
    except PermissionError:
        return "permission-denied"
    except FileNotFoundError:
        if path.is_symlink():
            return "broken-symlink"
        try:
            path.parent.stat()
        except FileNotFoundError:
            return "missing-parent"
        except PermissionError:
            return "permission-denied"
        except OSError:
            return "stat-error"
        return "missing-directory"
    except NotADirectoryError:
        return "non-directory-ancestor"
    except OSError:
        return "stat-error"
    if not stat.S_ISDIR(info.st_mode):
        return "not-a-directory"
    return "accessible" if os.access(path, os.X_OK) else "permission-denied"


EPHEMERAL_ROOTS = ("/tmp", "/var/tmp", "/dev/shm")
ARCHIVED_CONFIRMATION_FILE = "archived-contexts.json"
CONFIRMATION_MAX_BYTES = 64 * 1024
MAX_ARCHIVED_ENTRIES = 32


def ephemeral_scope(path):
    """Возвращает корень временной ФС, если путь под ним, иначе None."""
    resolved = os.path.normpath(str(path))
    for root in EPHEMERAL_ROOTS:
        if resolved == root or resolved.startswith(root + os.sep):
            return root
    return None


def is_ephemeral_missing(path, state):
    return state in ("missing-directory", "missing-parent", "broken-symlink") and bool(ephemeral_scope(path))


def archived_confirmation_path():
    override = os.environ.get("OPENCODE_ARCHIVED_CONTEXTS_FILE")
    if override:
        return Path(override)
    return Path.home() / ".local/state/opencode-rollout" / ARCHIVED_CONFIRMATION_FILE


def confirmation_file_problem(path):
    """Файл подтверждения — обычный файл владельца с правами 600 и без симлинков."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return f"no origin confirmation ({path.name})"
    except OSError as error:
        return f"unreadable origin confirmation ({type(error).__name__})"
    if stat.S_ISLNK(info.st_mode):
        return "origin confirmation is a symbolic link"
    if not stat.S_ISREG(info.st_mode):
        return "origin confirmation is not a regular file"
    if info.st_uid != os.getuid():
        return "origin confirmation is owned by a different user"
    if info.st_mode & 0o077:
        return "origin confirmation is readable or writable by other users"
    if info.st_size > CONFIRMATION_MAX_BYTES:
        return "origin confirmation is unexpectedly large"
    parent = path.parent
    try:
        parent_info = parent.lstat()
    except OSError:
        return "origin confirmation directory is unavailable"
    if stat.S_ISLNK(parent_info.st_mode) or parent_info.st_uid != os.getuid():
        return "origin confirmation directory is not owned by this user"
    if parent_info.st_mode & 0o022:
        return "origin confirmation directory is writable by other users"
    return None


def load_archived_confirmation(path):
    """Читает подтверждение происхождения архивных каталогов (схема 2).

    {"version": 2, "entries": [{"directory": "/tmp/...", "sessions": ["ses_..."],
    "reason": "..."}]}. Список идентификаторов обязателен: он сверяется с базой,
    поэтому подтверждение нельзя «подогнать» числом. Любое отклонение — отказ.
    """
    problem = confirmation_file_problem(path)
    if problem:
        return None, problem
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None, "origin confirmation is not valid JSON"
    except OSError as error:
        return None, f"unreadable origin confirmation ({type(error).__name__})"
    if not isinstance(document, dict) or document.get("version") != 2:
        return None, "origin confirmation has an unexpected schema"
    entries = document.get("entries")
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_ARCHIVED_ENTRIES:
        return None, "origin confirmation has an unexpected entry count"
    confirmed = {}
    for entry in entries:
        if not isinstance(entry, dict):
            return None, "origin confirmation entry is not an object"
        directory, reason, sessions = entry.get("directory"), entry.get("reason"), entry.get("sessions")
        if not isinstance(directory, str) or not os.path.isabs(directory):
            return None, "origin confirmation has a non-absolute directory"
        if not ephemeral_scope(directory):
            return None, "origin confirmation names a directory outside the temporary filesystem"
        if not isinstance(reason, str) or len(reason.strip()) < 8:
            return None, "origin confirmation has an entry without a reason"
        if (not isinstance(sessions, list) or not sessions
                or any(not isinstance(item, str) or not item for item in sessions)
                or len(set(sessions)) != len(sessions)):
            return None, "origin confirmation has an entry without a session identifier list"
        if directory in confirmed:
            return None, "origin confirmation repeats a directory"
        confirmed[directory] = {"directory": directory, "reason": reason.strip(), "sessions": sorted(sessions)}
    return confirmed, None


def split_contexts(contexts):
    """Делит контексты на живые, архивные и блокирующие.

    Архивный контекст — запись в SQLite, чей каталог был во временной ФС и исчез.
    Его по-прежнему можно опросить по HTTP: сервер 1.19.6 создаёт экземпляр для
    отсутствующего каталога и не создаёт сам каталог (проверено на настоящем
    бинарнике), поэтому активность внутри InstanceState видна. Всё, что вне
    временной ФС, блокирует установку.
    """
    live, archived, blocking = [], [], []
    for context in contexts:
        path = Path(context[0])
        state = describe_context_path(path)
        if state == "accessible":
            live.append(context)
        elif is_ephemeral_missing(path, state):
            archived.append((context, state))
        else:
            blocking.append((context, state))
    return live, archived, blocking


def proc_activity(directories, proc_root=None, uid=None, handle_cap=200000):
    """Процессы, чей cwd или любой открытый дескриптор лежит в этих каталогах.

    Дескрипторы перебираются полностью: урезание списка делало проверку неполной.
    Нечитаемый процесс того же uid или превышение лимита — неопределённость
    (unknown), и вызывающий код обязан заблокировать установку.
    """
    proc_root = Path(proc_root or "/proc")
    uid = os.getuid() if uid is None else uid
    wanted = [os.path.normpath(str(directory)) for directory in directories]

    def inside(target):
        target = target[: -len(" (deleted)")] if target.endswith(" (deleted)") else target
        if not target.startswith(os.sep):
            return False
        return any(target == directory or target.startswith(directory + os.sep) for directory in wanted)

    pids, unknown, inspected = [], 0, 0
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return [], 1
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != uid:
                continue
        except OSError:
            continue
        try:
            cwd = os.readlink(entry / "cwd")
        except PermissionError:
            unknown += 1
            continue
        except OSError:
            continue
        if inside(cwd):
            pids.append(entry.name)
            continue
        try:
            handles = os.listdir(entry / "fd")
        except PermissionError:
            unknown += 1
            continue
        except OSError:
            continue
        inspected += len(handles)
        if inspected > handle_cap:
            return pids, unknown + 1
        for handle in handles:
            try:
                link = os.readlink(entry / "fd" / handle)
            except OSError:
                continue
            if inside(link):
                pids.append(entry.name)
                break
    return pids, unknown


def session_rows_by_directory(server, directories):
    wanted = {str(directory): set() for directory in directories}
    if not wanted:
        return wanted
    with closing(sqlite3.connect(server.database().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        for directory, session_id in db.execute("SELECT directory, id FROM session"):
            if directory in wanted:
                wanted[directory].add(session_id)
    return wanted


def boot_epoch_seconds():
    try:
        for line in Path("/proc/stat").read_text().splitlines():
            if line.startswith("btime "):
                return int(line.split()[1])
    except (OSError, ValueError):
        return None
    return None


def process_started_at_ms(start_time):
    """Момент запуска сервера в epoch-миллисекундах.

    pid_start возвращает поле 22 из /proc/<pid>/stat — тики после загрузки, а не
    время. Без пересчёта сравнение с time_updated (epoch-мс) было бы бессмысленным.
    """
    boot = boot_epoch_seconds()
    if boot is None:
        return None
    try:
        ticks = int(start_time)
    except (TypeError, ValueError):
        return None
    return int((boot + ticks / os.sysconf("SC_CLK_TCK")) * 1000)


def session_activity_evidence(server, session_ids):
    """Свежие признаки работы по базе: последняя правка сессии и незавершённые шаги."""
    if not session_ids:
        return None
    marks = ",".join("?" for _ in session_ids)
    with closing(sqlite3.connect(server.database().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        row = db.execute(f"SELECT MAX(time_updated), COUNT(*) FROM session WHERE id IN ({marks})",
                         tuple(session_ids)).fetchone()
        running = db.execute(
            f"""SELECT COUNT(*) FROM part WHERE session_id IN ({marks})
                AND json_extract(data, '$.type') = 'tool'
                AND json_extract(data, '$.state.status') IN ('pending', 'running')""",
            tuple(session_ids)).fetchone()[0]
        queued = db.execute(
            f"SELECT COUNT(*) FROM session_input WHERE promoted_seq IS NULL AND session_id IN ({marks})",
            tuple(session_ids)).fetchone()[0]
    return {"updated": row[0], "rows": row[1], "running": running, "queued": queued}


def directory_activity(server, context):
    """Активность одного экземпляра: запрос идёт с ?directory= именно этого каталога.

    Возвращает (busy_ids, terminal_count) или (None, None), если ответ непригоден.
    """
    try:
        code, states = server.get("/session/status", query_for(context), accepted=(200, 400, 401, 403, 404, 409, 499, 500, 502, 503, 504))
    except (OSError, ValueError, http.client.HTTPException):
        return None, None
    if code != 200 or not isinstance(states, dict):
        return None, None
    if any(not isinstance(item, dict) or item.get("type") not in ("idle", "busy", "retry")
           for item in states.values()):
        return None, None
    try:
        code, terminals = server.get("/pty", query_for(context), accepted=(200, 400, 401, 403, 404, 409, 499, 500, 502, 503, 504))
    except (OSError, ValueError, http.client.HTTPException):
        return None, None
    if code != 200 or not isinstance(terminals, list):
        return None, None
    busy = {key for key, item in states.items() if item.get("type") != "idle"}
    return busy, len(terminals)


def archived_context_report(server, archived, blocked):
    """Проверяет архивные контексты тремя независимыми источниками.

    1. HTTP по ?directory= самого каталога: сервер 1.19.6 отвечает и для
       отсутствующего каталога, причём активный терминал в нём виден (проверено
       на настоящем бинарнике). Пустой статус и пустой список терминалов —
       единственное доказательство отсутствия задачи внутри InstanceState.
    2. История сессий из базы: идентификаторы из подтверждения должны совпасть
       с базой, последняя правка — раньше запуска текущего сервера, незавершённых
       шагов нет.
    3. ОС: ни один процесс этого пользователя не держит cwd или дескриптор
       внутри каталога; неполная проверка процесс-листа блокирует установку.
    Любая неопределённость — блокировка.
    """
    if not archived:
        return blocked
    wanted = {str(context[0]) for context, _ in archived}
    rows = session_rows_by_directory(server, wanted)
    confirmed, problem = load_archived_confirmation(archived_confirmation_path())
    if confirmed is None:
        print(f"Archived contexts: {len(archived)} temporary directories are gone and the origin "
              f"confirmation is unusable ({problem}); installation stays blocked.")
        return True
    if set(confirmed) != wanted:
        print(f"Archived contexts: the origin confirmation lists {len(confirmed)} directories but "
              f"{len(wanted)} are registered; installation stays blocked.")
        return True
    pids, unknown = proc_activity(sorted(wanted))
    if unknown:
        print(f"Archived contexts: {unknown} process or descriptor source(s) of this user could not be "
              f"inspected; installation stays blocked.")
        return True
    if pids:
        print(f"Archived contexts: {len(pids)} process(es) still hold a working directory or descriptor "
              f"inside {len(archived)} archived temporary directories; installation stays blocked.")
        return True
    describe = context_records(server)
    for context, state in archived:
        directory = str(context[0])
        entry = confirmed[directory]
        stored = rows.get(directory, set())
        busy, terminals = directory_activity(server, context)
        evidence = session_activity_evidence(server, sorted(stored))
        problems = []
        if busy is None or terminals is None:
            problems.append("instance-status-unavailable")
        else:
            if busy:
                problems.append(f"busy-sessions={len(busy)}")
            if terminals:
                problems.append(f"terminals={terminals}")
        if sorted(entry["sessions"]) != sorted(stored):
            problems.append("session-identifiers-differ")
        if evidence is None or evidence["rows"] != len(stored):
            problems.append("session-rows-unavailable")
        else:
            if evidence["running"] or evidence["queued"]:
                problems.append(f"unfinished-work={evidence['running'] + evidence['queued']}")
            started_at = process_started_at_ms(server.start_time)
            if started_at is None:
                problems.append("server-start-time-unknown")
            elif evidence["updated"] is not None and evidence["updated"] >= started_at:
                problems.append("session-touched-since-server-start")
        print(f"archived-context directory={state} scope=temporary rows={len(stored)} "
              f"confirmed={len(entry['sessions'])} processes=0 busy={len(busy or ())} "
              f"terminals={terminals if terminals is not None else 'unknown'} "
              f"last_update={evidence['updated'] if evidence else 'unknown'} "
              f"problems={','.join(problems) or 'none'} {describe(Path(directory))}")
        if problems:
            blocked = True
    if blocked:
        print("Archived contexts: at least one archived temporary directory did not prove inactivity; "
              "installation stays blocked.")
        return True
    print(f"Archived contexts: {len(archived)} temporary directories are gone; every instance report is "
          f"empty, session identifiers match the database, last activity predates the running server and "
          f"no process refers to them. Their sessions stay in the database unchanged.")
    return False


def context_records(server):
    """Only names of source tables and aggregate counts may reach public logs."""
    notes = {}
    home = Path(server.env.get("HOME", str(Path.home())))
    with closing(sqlite3.connect(server.database().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        for source, stmt in (("project", "SELECT worktree FROM project"),
                             ("project-directory", "SELECT directory FROM project_directory"),
                             ("workspace", "SELECT directory FROM workspace")):
            for (directory,) in db.execute(stmt):
                if directory:
                    notes.setdefault(directory, {})[source] = 1
        for (sandboxes,) in db.execute("SELECT sandboxes FROM project"):
            for directory in json.loads(sandboxes):
                notes.setdefault(directory, {})["sandbox"] = 1
        for directory, count in db.execute("SELECT directory, COUNT(*) FROM session GROUP BY directory"):
            if directory:
                notes.setdefault(directory, {})["sessions"] = count
    def describe(path):
        scope = ("home" if path.is_relative_to(home) else
                 "workspaces" if path.is_relative_to(Path("/workspaces")) else "other")
        record = notes.get(str(path), {})
        sources = ",".join(sorted(set(record) - {"sessions"})) or "none"
        return f"scope={scope} sources={sources} session_rows={record.get('sessions', 0)}"
    return describe



def indexed_backup_hints(root, missing):
    """Read bounded rollout indexes, not the archived private files."""
    matches = set()
    seen = 0
    limited = False
    try:
        if root.resolve() != root or not root.is_dir():
            return seen, matches, limited
        with os.scandir(root) as entries:
            for index, entry in enumerate(entries):
                if index >= 64:
                    limited = True
                    break
                if not re.fullmatch(r"[0-9]{1,20}", entry.name) or not entry.is_dir(follow_symlinks=False):
                    continue
                folder = Path(entry.path)
                try:
                    if not stat.S_ISREG((folder / "private-files.tar").lstat().st_mode):
                        continue
                    fd = os.open(folder / "private-files-index.json",
                                 os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                    with os.fdopen(fd, "rb") as handle:
                        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                            continue
                        data = handle.read(65537)
                    if len(data) > 65536:
                        limited = True
                        continue
                    paths = json.loads(data)
                    if not isinstance(paths, list):
                        continue
                    seen += 1
                    for item in paths:
                        if isinstance(item, str) and item.startswith("/"):
                            listed = Path(item)
                            if listed != Path("/") and ".." not in listed.parts:
                                matches.update(path for path in missing if path.is_relative_to(listed))
                except FileNotFoundError:
                    continue
                except (OSError, ValueError, RecursionError):
                    limited = True
    except (OSError, RuntimeError):
        limited = True
    return seen, matches, limited


def recovery_hints(contexts, home):
    """Look for candidates, without walking symlinks or publishing paths."""
    missing = sorted({Path(directory) for directory, _ in contexts
                      if describe_context_path(Path(directory)) in
                      ("missing-directory", "missing-parent", "broken-symlink")})
    if not missing:
        print("Recovery search: no missing context directory.")
        return
    roots = [(home / ".local/state/opencode-rollout", "backup"),
             (home / "backups", "backup"), (home / ".backups", "backup"),
             (home / "youtube-factory", "checkout"), (Path("/workspaces"), "checkout")]
    # Do not enumerate arbitrary session-selected parents or read candidate files.
    backups = {path: set() for path in missing}
    moves = {path: set() for path in missing}
    names = {path.name for path in missing}
    # These directories commonly contain dependencies, secrets or caches.
    skip = {".git", ".ssh", ".secrets", "node_modules", ".venv", "__pycache__"}
    budget, errors, limited, scanned = 4000, 0, False, 0
    deadline = time.monotonic() + 8
    def error(_):
        nonlocal errors
        errors += 1
    for root, scope in roots:
        try:
            root_stat = root.lstat()
            if not stat.S_ISDIR(root_stat.st_mode) or root.resolve() != root:
                continue
        except FileNotFoundError:
            continue
        except OSError:
            errors += 1
            continue
        scanned += 1
        for current, dirs, _ in os.walk(root, topdown=True, followlinks=False, onerror=error):
            budget -= 1 + len(dirs)
            if budget < 0 or time.monotonic() >= deadline:
                limited = True
                break
            parent = Path(current)
            dirs[:] = sorted(name for name in dirs if name not in skip and not name.startswith("."))
            for name in names.intersection(dirs):
                candidate = parent / name
                try:
                    if not stat.S_ISDIR(candidate.lstat().st_mode) or candidate.resolve() != candidate:
                        continue
                except OSError:
                    errors += 1
                    continue
                sink = backups if scope == "backup" or any("backup" in part.lower()
                                                          for part in candidate.relative_to(root).parts[:-1]) else moves
                for path in missing:
                    if name == path.name:
                        sink[path].add(candidate)
            if len(parent.relative_to(root).parts) >= 3:
                limited |= bool(dirs)
                dirs[:] = []
        if budget < 0 or time.monotonic() >= deadline:
            break
    indexes, indexed, index_limited = indexed_backup_hints(roots[0][0], missing)
    print(f"Recovery search: missing-directories={len(missing)} roots-scanned={scanned} "
          f"backup-indexes-read={indexes} with-backup-index-coverage={len(indexed)} "
          f"backup-index-limited={index_limited} "
          f"with-backup-name-match={sum(map(bool, backups.values()))} "
          f"with-checkout-name-match={sum(map(bool, moves.values()))} errors={errors} limited={limited}. "
          "Name matches are leads, not verified recoveries; archives were not opened.")


def diagnose_contexts(server, contexts):
    """Report every project, then fail closed if any state is unverified."""
    blocked = False
    print(f"Registered local project/worktree contexts: {len(contexts)}.")
    describe = context_records(server)
    live, archived, blocking = split_contexts(contexts)
    for index, context in enumerate(live, 1):
        directory, workspace = context
        path = Path(directory)
        state = describe_context_path(path)
        parts = [f"context={index}", f"directory={state}", describe(path),
                 f"workspace={'configured' if workspace else 'none'}"]
        blocked |= state != "accessible"
        for route, shape in (("/session/status", dict), ("/pty", list)):
            try:
                code, data = server.get(route, query_for(context), accepted=(200, 400, 401, 403, 404, 409, 499, 500, 502, 503, 504))
                parts.append(f"{route}=HTTP-{code}")
                if code != 200 or not isinstance(data, shape):
                    blocked = True
                elif route == "/pty":
                    parts.append(f"terminal_count={len(data)}")
                    blocked |= bool(data)
                else:
                    valid = all(isinstance(item, dict) and item.get("type") in ("idle", "busy", "retry")
                                for item in data.values())
                    blocked |= not valid or any(isinstance(item, dict) and item.get("type") != "idle"
                                                for item in data.values())
            except (OSError, ValueError, http.client.HTTPException) as error:
                parts.append(f"{route}=error-{type(error).__name__}")
                blocked = True
        print(" ".join(parts))
    for context, state in blocking:
        print(f"blocked-context directory={state} {describe(Path(context[0]))} "
              f"workspace={'configured' if context[1] else 'none'}")
        blocked = True
    blocked = archived_context_report(server, archived, blocked)
    if blocked:
        raise Gate("At least one registered context did not prove idleness; installation remains blocked.")


def diagnose_pty_devices():
    for path in (Path("/dev/ptmx"), Path("/dev/pts/ptmx")):
        try:
            info = path.stat()
            print(f"PTY device {path}: character={stat.S_ISCHR(info.st_mode)} "
                  f"mode={stat.S_IMODE(info.st_mode):04o} rw={os.access(path, os.R_OK | os.W_OK)}.")
        except OSError as error:
            print(f"PTY device {path}: {type(error).__name__}.")
    try:
        is_mounted = any(" - devpts " in line and line.split()[4] == "/dev/pts"
                         for line in Path("/proc/self/mountinfo").read_text().splitlines())
        print(f"PTY /dev/pts mounted in diagnostic namespace: {is_mounted}.")
    except OSError:
        print("PTY /dev/pts mount state unavailable.")


def diagnose_pty_logs(server):
    """Read a bounded log tail and publish only fixed categories, never log content."""
    home = Path(server.env.get("HOME", str(Path.home())))
    log_dir = server.base("DATA") / "log"
    try:
        recent = sorted(log_dir.glob("*.log"), key=lambda path: path.name, reverse=True)[:3]
    except OSError:
        recent = []
    files = [home / ".opencode-serve.log", *recent]
    categories = {
        "missing-path": r"ENOENT|no such file or directory",
        "permissions": r"EACCES|EPERM|permission denied",
        "native-module": r"ERR_DLOPEN_FAILED|dlopen|GLIBC_|cannot find module|failed to load native",
        "resource-limit": r"ENOSPC|EMFILE|ENFILE|resource temporarily unavailable",
        "database": r"SQLITE_[A-Z_]+|database is locked",
        "missing-service": r"service not found|missing service",
        "interrupted": r"interrupt|cancelled|canceled",
    }
    readable = matched = 0
    hits = set()
    for path in dict.fromkeys(files):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as handle:
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                    continue
                handle.seek(max(0, info.st_size - 256 * 1024))
                data = handle.read(256 * 1024).decode(errors="replace")
            readable += 1
        except OSError:
            continue
        lines = data.splitlines()
        for index, line in enumerate(lines):
            if not re.search(r"/pty\b|PtyHttpApi|node-pty|openpty|devpts", line, re.I):
                continue
            matched += 1
            window = "\n".join(lines[max(0, index - 1):index + 6])
            hits.update(label for label, pattern in categories.items() if re.search(pattern, window, re.I))
    print(f"OpenCode PTY log tails: readable={readable} matching_lines={matched} "
          f"categories={','.join(sorted(hits)) or 'none'} (may include earlier requests).")


def diagnose_integrations(server, contexts):
    """Probe local APIs and inventory tools without invoking model inference or printing secrets."""
    accessible = [context for context in contexts if Path(context[0]).is_dir()]
    agents, skills, mcps = set(), set(), {}
    for context in accessible:
        query = query_for(context)
        for route, destination, shape in (("/agent", agents, list), ("/skill", skills, list)):
            _, values = server.get(route, query)
            if not isinstance(values, shape):
                raise Gate(f"OpenCode {route} inventory returned an unexpected response.")
            destination.update(item.get("name", "") for item in values if isinstance(item, dict))
        _, values = server.get("/mcp", query)
        if not isinstance(values, dict):
            raise Gate("OpenCode /mcp inventory returned an unexpected response.")
        for name, entry in values.items():
            if isinstance(entry, dict):
                mcps[name] = entry.get("status", "unknown")
    print(f"Authenticated registries on accessible contexts: agents={len(agents)} skills={len(skills)} "
          f"MCP={len(mcps)} active_mcp={sum(status == 'connected' for status in mcps.values())}.")
    requested = {
        "Graphify": ("graphify",), "Spec Kit": ("spec kit", "speckit", "specify"),
        "OpenMontage": ("openmontage",), "Reverse Engineer Video": ("reverse engineer video", "reverse-engineer-video", "reverse-engineer-youtube-style"),
        "Code Mode": ("code mode", "codemode"), "Context Mode": ("context mode", "contextmode"),
        "RTK": ("rtk",),
    }
    present = [label for label, aliases in requested.items()
               if any(alias in item.casefold() for alias in aliases for item in skills)]
    print("Requested skills present in OpenCode registry: " + (", ".join(present) if present else "none matched"))
    print("OpenCode skill names: " + (", ".join(sorted(skills, key=str.casefold)) if skills else "none"))
    for port in (20128, 3001):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request("GET", "/v1/models", headers={"Connection": "close"})
            response = connection.getresponse()
            if response.status in (401, 403):
                print(f"Local service port {port}: HTTP {response.status}; auth gate active; no inference.")
            elif response.status == 200:
                body = json.loads(response.read(2 * 1024 * 1024))
                data = body.get("data") if isinstance(body, dict) else None
                print(f"Local service port {port}: HTTP 200; catalog entries={len(data) if isinstance(data, list) else 'invalid'}; no inference.")
            else:
                print(f"Local service port {port}: HTTP {response.status}.")
        except OSError:
            print(f"Local service port {port}: no listener or connection error.")
        finally:
            connection.close()
    project = Path(server.env["HOME"]) / "youtube-factory"
    context = next((item for item in accessible if item[0] == str(project)), accessible[0] if accessible else None)
    if context:
        status, _ = server.get("/command", query_for(context), accepted=(200, 499))
        print(f"Read-only GET /command on accessible project: HTTP {status}.")
    binaries = {
        "Antigravity CLI": ("antigravity",), "Antigravity `agy` CLI": ("agy",), "Gemini CLI": ("gemini",),
        "RTK": ("rtk",), "Graphify": ("graphify",), "Spec Kit": ("specify", "spec-kit"),
        "OpenMontage": ("openmontage",), "Codex": ("codex",),
    }
    found = {}
    for label, names in binaries.items():
        found[label] = next((name for name in names if shutil.which(name)), None)
    print("CLI presence (no commands launched): " + ", ".join(
        f"{label}={name if name else 'absent'}" for label, name in found.items()))
    agy = shutil.which("agy")
    if agy:
        try:
            status = subprocess.run([agy, "remote-control", "status"], capture_output=True, text=True,
                                    timeout=30, check=False)
            output = (status.stdout + "\n" + status.stderr).casefold()
            negative = re.search(r"\b(?:not running|not registered|not connected|inactive|stopped|disabled)\b", output)
            active = bool(re.search(r"\b(?:running|active|connected)\b", output)) and not negative
            if active:
                remote_state = "active"
            elif negative:
                remote_state = "inactive"
            elif re.search(r"\bregistered\b", output):
                remote_state = "registered"
            else:
                remote_state = "unknown"
            if re.search(r"\b(?:not signed in|not authenticated|login required|sign in)\b", output):
                auth_state = "needs-sign-in"
            elif re.search(r"\b(?:signed in|authenticated)\b", output):
                auth_state = "authenticated"
            else:
                auth_state = "unknown"
            print(f"Antigravity Remote Control status command: exit={status.returncode}, "
                  f"state={remote_state}, auth={auth_state}; output suppressed.")
        except subprocess.TimeoutExpired:
            print("Antigravity Remote Control status command timed out after 30s; no settings changed.")
        except OSError:
            print("Antigravity Remote Control status command could not start; no settings changed.")
    else:
        print("Antigravity Remote Control status: official `agy` CLI not found; not activated.")
    agy_config = Path(server.env.get("HOME", str(Path.home()))) / ".gemini/config/config.json"
    print(f"Antigravity CLI config file: {'present' if agy_config.is_file() else 'absent'}; contents not read.")
    try:
        with Path("/proc/meminfo").open() as handle:
            memory = {line.split(":", 1)[0]: int(line.split()[1]) for line in handle
                      if line.startswith(("MemTotal:", "MemAvailable:"))}
        usage = shutil.disk_usage(Path(server.env.get("HOME", str(Path.home()))))
        load = os.getloadavg()
        print(f"Resources: RAM total={memory.get('MemTotal', 0)}kB available={memory.get('MemAvailable', 0)}kB; "
              f"disk free={usage.free} bytes; load1={load[0]:.2f}.")
    except (OSError, ValueError):
        print("Resources: bounded snapshot unavailable.")
    counts = {}
    rss = {}
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            name = (proc / "comm").read_text().strip().lower()
            args = (proc / "cmdline").read_bytes().decode(errors="ignore").lower().replace("\x00", " ")
            amount = next((int(line.split()[1]) for line in (proc / "status").read_text().splitlines()
                           if line.startswith("VmRSS:")), 0)
            key = next((item for item in ("opencode", "omniroute", "freellmapi", "antigravity", "gemini", "codex")
                        if item in name or item in args), None)
            if key:
                counts[key] = counts.get(key, 0) + 1
                rss[key] = rss.get(key, 0) + amount
        except (OSError, ValueError, StopIteration):
            continue
    print("Relevant process count/RSS (no argv): " + ", ".join(
        f"{key}={count}/{rss.get(key, 0)}kB" for key, count in sorted(counts.items())) or "none found")
    if shutil.which("gcloud"):
        try:
            result = subprocess.run(["gcloud", "auth", "list", "--filter=status:ACTIVE", "--format=value(account)"],
                                    capture_output=True, text=True, timeout=6, check=False)
            active = sum(bool(line.strip()) for line in result.stdout.splitlines()) if result.returncode == 0 else 0
            print(f"Local Google Cloud CLI active credential count: {active} (email values suppressed; no API call).")
        except (OSError, subprocess.TimeoutExpired):
            print("Local Google Cloud CLI credential check unavailable; no API call.")
    else:
        print("Local Google Cloud CLI credential check unavailable (`gcloud` absent); Google CLI auth unverified.")


def preflight(memory_paths):
    guardian_audit()
    server = Server.discover()
    server.health()
    installed = digest(server.executable)
    print(f"Installed OpenCode {VERSION} SHA-256: {installed}")
    print(f"Official package baseline: {'matches' if installed == STOCK_SHA256 else 'different digest'}.")
    print("OpenCode Basic auth and health: HTTP 401/200.")
    diagnose_pty_devices()
    contexts = inventory(server)
    with closing(sqlite3.connect(server.database().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        print(f"OpenCode session count: {db.execute('SELECT COUNT(*) FROM session').fetchone()[0]}.")
    recovery_hints(contexts, Path.home())
    diagnose_integrations(server, contexts)
    try:
        diagnose_contexts(server, contexts)
    finally:
        diagnose_pty_logs(server)
    require_idle(server, contexts)
    print(f"Idle local project/worktree contexts: {len(contexts)}.")
    count = len(memory_roots(server, contexts, memory_paths))
    print(f"Local memory paths identified: {count}.")
    project = Path(server.env["HOME"]) / "youtube-factory"
    status, _ = server.get("/command", {"directory": str(project if project.is_dir() else server.cwd)},
                           accepted=(200, 499))
    print(f"Current /command: HTTP {status}.")


def module(name):
    path = Path(__file__).with_name(name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def live_state(server, contexts):
    server.health()
    require_idle(server, contexts)
    skill_files = set()
    projects = {}
    for context in contexts:
        if not Path(context[0]).is_dir():
            # The missing directory was already included in the activity check.
            continue
        query = query_for(context)
        _, sessions = server.get("/session", query)
        _, skills = server.get("/skill", query)
        _, mcp = server.get("/mcp", query)
        _, config = server.get("/config", query)
        _, providers = server.get("/provider", query)
        if not isinstance(sessions, list) or not isinstance(skills, list) or not all(
            isinstance(value, dict) for value in (mcp, config, providers)
        ):
            raise Gate("A project returned an unexpected inventory response.")
        for item in skills:
            location = item.get("location")
            if location and Path(location).is_absolute() and Path(location).is_file():
                skill_files.add(Path(location).parent)
        projects[tuple(context)] = {
            "sessions": sorted(item["id"] for item in sessions),
            "skills": {item["name"]: item for item in skills},
            "mcp": {name: value["status"] for name, value in mcp.items()},
            "config": hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
            "models": {
                "providers": {item["id"]: sorted(item["models"]) for item in providers["all"]},
                "default": providers["default"],
                "connected": sorted(providers["connected"]),
            },
        }
    return projects, skill_files


def file_roots(server, contexts, skills, request):
    memory = memory_roots(server, contexts, request["memory_paths"])
    if not memory:
        raise Gate("Specify the persistent memory paths for the mandatory backup and comparison.")
    config_dirs = {server.base("CONFIG")}
    config_dirs.update(Path(directory) / ".opencode" for directory, _ in contexts if Path(directory).is_dir())
    home = Path(server.env["HOME"])
    if server.env.get("OPENCODE_CONFIG_DIR"):
        config_dirs.add(Path(server.env["OPENCODE_CONFIG_DIR"]))
    config = {root / name for root in config_dirs for name in CONFIG_FILES}
    config.update(Path(directory) / name for directory, _ in contexts for name in ("opencode.json", "opencode.jsonc"))
    config.update((home / ".config/opencode-server.env", server.base("DATA") / "auth.json"))
    if server.env.get("OPENCODE_CONFIG"):
        config.add(Path(server.env["OPENCODE_CONFIG"]))
    # Агенты, команды, плагины и инструменты лежат каталогами и не попадают в список
    # конфигурационных файлов, поэтому они добавляются отдельным разделом: без этого
    # сравнение состояния не заметило бы их правку или пропажу.
    asset_dirs = ("agent", "agents", "command", "commands", "plugin", "tool", "skills")
    assets = {root / name for root in config_dirs for name in asset_dirs if (root / name).exists()}
    for directory, _ in contexts:
        base = Path(directory)
        if base.is_dir():
            assets.update(base / ".opencode" / name for name in asset_dirs if (base / ".opencode" / name).exists())
    return {
        "memory": sorted(memory),
        "skills": sorted(skills | {root / "skills" for root in config_dirs if (root / "skills").exists()}),
        "assets": sorted(assets),
        "config": sorted(path for path in config if path.is_file()),
    }


def files_state(audit, paths):
    return {kind: audit.inspect_paths(entries) for kind, entries in paths.items()}


def backup_files(directory, before):
    sources = sorted(set(path for section in before.values() for path in section))
    archive_path = directory / "private-files.tar"
    with tarfile.open(archive_path, "w", dereference=True) as archive:
        for index, path in enumerate(sources):
            archive.add(path, arcname=str(index))
    (directory / "private-files-index.json").write_text(json.dumps(sources))
    indexed = {path: node for section in before.values() for path, node in section.items()}

    def verify(archive, entry, node):
        if "sha256" in node:
            with archive.extractfile(entry) as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != node["sha256"]:
                    raise Gate("A file changed while its private backup was created.")
        else:
            if not archive.getmember(entry).isdir():
                raise Gate("The private file backup contains an unexpected entry.")
            for name, child in node["files"].items():
                verify(archive, entry + "/" + name, child)

    with tarfile.open(archive_path) as archive:
        for index, path in enumerate(sources):
            verify(archive, str(index), indexed[path])


def stop(server, contexts):
    fd = os.pidfd_open(server.pid)
    try:
        if listener_pids() != {server.pid} or pid_start(server.pid) != server.start_time:
            raise Gate("The OpenCode listener changed before maintenance.")
        if inventory(server) != contexts:
            raise Gate("The registered project inventory changed before shutdown.")
        require_idle(server, contexts)
        signal.pidfd_send_signal(fd, signal.SIGTERM)
        poll = select.poll()
        poll.register(fd, select.POLLIN)
        if not poll.poll(20000) or listener_pids():
            raise Gate("The original server did not stop cleanly or a supervisor restarted it.")
    finally:
        os.close(fd)


def start(server, folder):
    with (folder / "server.log").open("ab") as log:
        return subprocess.Popen(server.argv, executable=server.executable, cwd=server.cwd,
                                env=server.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                start_new_session=True)


def wait_health(process):
    deadline = time.monotonic() + 35
    while process.poll() is None and time.monotonic() < deadline:
        try:
            current = Server.discover()
            if current.pid != process.pid:
                raise Gate("A different process took the OpenCode port.")
            current.health()
            return current
        except (OSError, Gate, http.client.HTTPException):
            time.sleep(0.5)
    raise Gate("The restarted server did not reach authenticated health.")


def verify_restart(current, expected, contexts, baseline, paths, audit, command_required):
    if digest(current.executable) != expected:
        raise Gate("The restarted server is using an unexpected executable.")
    if inventory(current) != contexts:
        raise Gate("Registered project/worktree contexts changed during maintenance.")
    for attempt in range(3):
        projects, _ = live_state(current, contexts)
        if projects == baseline["projects"]:
            break
        if attempt == 2:
            raise Gate("Project sessions, Skills, MCP, effective configuration or models differ from baseline.")
        time.sleep(2)
    if (audit.database_snapshot(current.database(), None) != baseline["database"]
            or files_state(audit, paths) != baseline["files"]):
        raise Gate("Session database, memory or configuration files differ from baseline.")
    for context in baseline["projects"]:
        status, commands = current.get("/command", query_for(context),
                                       accepted=(200,) if command_required else (200, 499))
        if status == 200 and not isinstance(commands, list):
            raise Gate("The /command result is not a command list.")


def maintain(folder, request, candidate):
    action = request["mode"]
    binary = module("opencode-binary-maintenance")
    audit = module("opencode-state-audit")
    server = Server.discover()
    server.health()
    target = binary.executable(server.executable)
    binary.check_target(target)
    original = digest(target)
    if action == "apply":
        intended = request["sha256"]
        if original != STOCK_SHA256:
            raise Gate("Installed binary differs from the pinned official distribution; its offline catalog cannot be guaranteed.")
        binary.inspect_candidate(target, binary.executable(candidate), intended)
        prior_backup = None
    else:
        prior_backup = state_root() / request["backup_run_id"] / "binary"
        manifest = json.loads((prior_backup / "manifest.json").read_text())
        if str(target) != manifest["installed"] or original != manifest["candidate_sha256"]:
            raise Gate("The installed binary does not correspond to the requested backup.")
        intended = manifest["original_sha256"]
        if digest(prior_backup / "opencode.original") != intended:
            raise Gate("The rollback executable did not pass SHA-256 verification.")
    contexts = inventory(server)
    projects, skills = live_state(server, contexts)
    paths = file_roots(server, contexts, skills, request)
    if any((folder / "private-files.tar").is_relative_to(path.resolve()) for files in paths.values() for path in files):
        raise Gate("A state scope includes the rollout backup directory.")
    baseline = {
        "database": audit.database_snapshot(server.database(), None),
        "files": files_state(audit, paths),
        "projects": projects,
    }
    stopped = False
    process = None
    stage = "shutdown"
    try:
        stop(server, contexts)
        stopped = True
        stage = "consistent backup"
        if (audit.database_snapshot(server.database(), folder / "opencode.db") != baseline["database"]
                or files_state(audit, paths) != baseline["files"]):
            raise Gate("State changed before the maintenance lockout. The replacement was cancelled.")
        backup_files(folder, baseline["files"])
        (folder / "backup-checksums.json").write_text(json.dumps({
            name: digest(folder / name) for name in ("opencode.db", "private-files.tar", "private-files-index.json")
        }))
        stage = "binary switch"
        if action == "apply":
            binary.apply(target, candidate, intended, folder / "binary")
        else:
            # Preserve the pre-rollback candidate as well so any regression can undo the switch.
            preserved = folder / "previous"
            preserved.mkdir(mode=0o700)
            saved = preserved / "opencode"
            with target.open("rb") as src, saved.open("xb") as dst:
                while chunk := src.read(1024 * 1024):
                    dst.write(chunk)
                dst.flush()
                os.fsync(dst.fileno())
            if digest(saved) != original:
                raise Gate("The pre-rollback executable could not be backed up.")
            binary.rollback(target, prior_backup)
        stage = "restart validation"
        process = start(server, folder)
        current = wait_health(process)
        verify_restart(current, intended, contexts, baseline, paths, audit, command_required=action == "apply")
        return {"status": "passed", "detail": f"{action} verified", "sha256": intended}
    except Exception as error:
        if not stopped and listener_pids() == {server.pid}:
            raise
        detail = str(error) if isinstance(error, Gate) else type(error).__name__
        failure = f"{stage}: {detail}"
        try:
            if process is not None and process.poll() is None:
                if listener_pids() == {process.pid}:
                    current = Server.discover()
                    stop(current, inventory(current))
                else:
                    # Only the child created by this transaction can be stopped without an HTTP listener.
                    process.terminate()
                    process.wait(timeout=15)
            if listener_pids():
                raise Gate("A different listener is present.")
            installed = digest(target)
            if installed != original:
                if installed != intended:
                    raise Gate("The binary changed outside this rollout.")
                if action == "apply":
                    binary.rollback(target, folder / "binary")
                else:
                    with binary.maintenance_lock(target):
                        binary.replace(target, folder / "previous/opencode", original, intended)
            current = wait_health(start(server, folder))
            verify_restart(current, original, contexts, baseline, paths, audit, command_required=False)
            return {"status": "rolled-back", "detail": failure, "sha256": original}
        except Exception as recovery_error:
            reason = str(recovery_error) if isinstance(recovery_error, Gate) else type(recovery_error).__name__
            return {"status": "recovery-needed", "detail": f"{failure}; recovery: {reason}"}


def write_result(folder, result):
    target = folder / "result.json"
    temporary = folder / ".result.tmp"
    temporary.write_text(json.dumps(result) + "\n")
    os.replace(temporary, target)


def worker(request_path):
    request = json.loads(request_path.read_text())
    run_id = request["run_id"]
    mode = request["mode"]
    if not re.fullmatch(r"[0-9]{1,20}", run_id) or mode not in ("apply", "rollback"):
        raise Gate("Invalid rollout operation.")
    if mode == "apply" and not re.fullmatch(r"[0-9a-f]{64}", request["sha256"]):
        raise Gate("Invalid package SHA-256.")
    if mode == "rollback" and not re.fullmatch(r"[0-9]{1,20}", request["backup_run_id"]):
        raise Gate("Invalid backup run ID.")
    root = state_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise Gate("The rollout state directory is not private.")
    folder = root / run_id
    folder.mkdir(mode=0o700)
    write_result(folder, {"status": "running"})
    try:
        fd = os.open(root / "controller.lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = maintain(folder, request, request_path.with_name("opencode"))
    except Exception as error:
        reason = str(error) if isinstance(error, Gate) else type(error).__name__
        result = {"status": "blocked", "detail": reason}
    write_result(folder, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "worker", "result"))
    parser.add_argument("argument", nargs="?")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.mode == "check":
            preflight(json.loads(args.argument or "[]"))
        elif args.mode == "worker":
            worker(Path(args.argument))
        else:
            if not re.fullmatch(r"[0-9]{1,20}", args.argument or ""):
                raise Gate("Invalid run ID.")
            path = state_root() / args.argument / "result.json"
            print(path.read_text().strip() if path.is_file() else '{"status":"waiting"}')
    except Gate as error:
        parser.exit(1, f"Preflight blocked: {error}\n")
    except (OSError, ValueError, TypeError, sqlite3.Error, subprocess.SubprocessError, http.client.HTTPException) as error:
        parser.exit(1, f"Preflight blocked ({type(error).__name__}).\n")


if __name__ == "__main__":
    main()
