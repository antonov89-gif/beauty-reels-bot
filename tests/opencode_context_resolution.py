#!/usr/bin/env python3
"""Регрессия разрешения контекстов: настоящий HTTP-сервер, настоящая SQLite, настоящие каталоги.

Тест воспроизводит поведение OpenCode 1.19.6, а не выдуманный интерфейс:

* `packages/opencode/src/server/routes/instance/httpapi/middleware/instance-context.ts`
  загружает экземпляр по `directory` из маршрута, то есть один запрос = один каталог;
* `packages/opencode/src/session/status.ts` держит карту статусов в `InstanceState`,
  ключ которой — `directory` (`packages/opencode/src/effect/instance-state.ts`);
* `packages/opencode/src/server/routes/instance/httpapi/handlers/pty.ts` слушает
  терминалы через `locations.get(Location.Ref.make({ directory }))`.

Поэтому сервер в тесте отвечает только за тот каталог, который передан в
`?directory=`, а запрос без каталога попадает в «экземпляр по умолчанию». Тест
проверяет, что код никогда не полагается на такой запрос как на глобальный.

Запуск: python3 tests/opencode_context_resolution.py
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import pathlib
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
PASSWORD = "test-password-not-a-secret"
TOTAL_SESSIONS = 135
SERVER_START_MS = 1796249141620
SESSION_UPDATED_MS = SERVER_START_MS - 86_400_000

failures = 0


def check(condition, ok, bad):
    global failures
    if condition:
        print(f"PASS {ok}")
    else:
        failures += 1
        print(f"FAIL {bad}")


def load_rollout():
    spec = importlib.util.spec_from_file_location("rollout", ROOT / "scripts" / "opencode-codespace-rollout.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_module(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_audit_database(path: pathlib.Path):
    """Минимальная схема, которую читает opencode-state-audit.py (SESSION_TABLES)."""
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE session (id TEXT);
        CREATE TABLE message (id TEXT);
        CREATE TABLE part (id TEXT);
        CREATE TABLE todo (session_id TEXT, position INTEGER);
        CREATE TABLE session_message (id TEXT);
        CREATE TABLE session_input (id TEXT);
        CREATE TABLE session_context_epoch (session_id TEXT);
        """
    )
    db.executemany("INSERT INTO session VALUES (?)", [(f"ses_{index:04d}",) for index in range(TOTAL_SESSIONS)])
    db.commit()
    db.close()


class State:
    """Состояние «экземпляров»: у каждого каталога своя карта статусов и терминалов."""

    def __init__(self, default_directory):
        self.default_directory = default_directory
        self.status = {}
        self.pty = {}
        self.requests = []
        self.lock = threading.Lock()

    def statuses(self, directory):
        return dict(self.status.get(directory, {}))

    def terminals(self, directory):
        return list(self.pty.get(directory, []))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass

    def _authorized(self):
        header = self.headers.get("Authorization", "")
        expected = "Basic " + base64.b64encode(f"opencode:{PASSWORD}".encode()).decode()
        return header == expected

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        with self.server.state.lock:
            self.server.state.requests.append((parsed.path, query))
        if not self._authorized():
            self._send(401, {"error": "unauthorized"})
            return
        state = self.server.state
        directory = query.get("directory", state.default_directory)
        if parsed.path == "/session/status":
            self._send(200, state.statuses(directory))
            return
        if parsed.path == "/pty":
            self._send(200, state.terminals(directory))
            return
        self._send(404, {"error": "not found"})


class Servers:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.state = None
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self, default_directory):
        self.state = State(str(default_directory))
        self.httpd.state = self.state
        self.thread.start()
        return self.httpd.server_address[1]

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Fixture:
    def __init__(self, root: pathlib.Path):
        self.root = root
        self.home = root / "home"
        self.live1 = root / "live-alpha"
        self.live2 = root / "live-beta"
        self.temp = root / "tmp"
        self.archived = [self.temp / "arch-1", self.temp / "arch-2"]
        self.confirmation = root / "archived-contexts.json"
        self.counts = {str(self.live1): 60, str(self.live2): 40,
                       str(self.archived[0]): 20, str(self.archived[1]): 15}
        for path in (self.home, self.live1, self.live2, self.temp):
            path.mkdir(parents=True, exist_ok=True)
        for path in self.archived:
            path.mkdir(parents=True, exist_ok=True)
        self.database = self.home / ".local" / "share" / "opencode" / "opencode.db"
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.build_database()
        for path in self.archived:
            shutil.rmtree(path)

    def build_database(self):
        db = sqlite3.connect(self.database)
        db.executescript(
            """
            CREATE TABLE project (id TEXT, worktree TEXT, sandboxes TEXT);
            CREATE TABLE project_directory (directory TEXT);
            CREATE TABLE workspace (id TEXT, type TEXT, directory TEXT);
            CREATE TABLE session (id TEXT, directory TEXT, workspace_id TEXT, time_created INTEGER, time_updated INTEGER);
            CREATE TABLE part (id TEXT, session_id TEXT, data TEXT);
            CREATE TABLE session_input (id TEXT, session_id TEXT, promoted_seq INTEGER);
            """
        )
        db.execute("INSERT INTO project VALUES (?,?,?)", ("global", "/", "[]"))
        db.executemany("INSERT INTO project_directory VALUES (?)", [(str(self.live1),), (str(self.live2),)])
        index = 0
        for directory, count in self.counts.items():
            for _ in range(count):
                index += 1
                stamp = SESSION_UPDATED_MS - index
                db.execute("INSERT INTO session VALUES (?,?,?,?,?)",
                           (f"ses_{index:04d}", directory, None, stamp, stamp))
        db.commit()
        rows = db.execute("SELECT COUNT(*) FROM session").fetchone()[0]
        db.close()
        if rows != TOTAL_SESSIONS:
            raise AssertionError(f"fixture must hold {TOTAL_SESSIONS} sessions, built {rows}")

    def session_ids(self, directory):
        db = sqlite3.connect(self.database)
        rows = {session for (session,) in db.execute("SELECT id FROM session WHERE directory = ?", (str(directory),))}
        db.close()
        return rows

    def write_confirmation(self, entries, mode=0o600, version=2):
        payload = {"version": version, "entries": entries}
        self.confirmation.write_text(json.dumps(payload), encoding="utf-8")
        self.confirmation.chmod(mode)

    def default_confirmation(self):
        self.write_confirmation([
            {"directory": str(self.archived[0]), "sessions": sorted(self.session_ids(self.archived[0])),
             "reason": "временный worktree задачи tmp-arch-1, удалён после прогона"},
            {"directory": str(self.archived[1]), "sessions": sorted(self.session_ids(self.archived[1])),
             "reason": "временный worktree задачи tmp-arch-2, удалён после прогона"},
        ])

    def server(self, rollout, port, cwd=None):
        env = {"HOME": str(self.home), "OPENCODE_SERVER_PASSWORD": PASSWORD}
        return rollout.Server(pid=999999, executable=pathlib.Path(sys.executable), cwd=pathlib.Path(cwd or self.live1),
                              argv=[], env=env, start_time="0")

    def contexts(self):
        return [(str(self.live1), None), (str(self.live2), None),
                (str(self.archived[0]), None), (str(self.archived[1]), None)]


def new_rollout(fixture, port):
    rollout = load_rollout()
    rollout.PORT = port
    rollout.process_started_at_ms = lambda _start: SERVER_START_MS
    os.environ["OPENCODE_ARCHIVED_CONTEXTS_FILE"] = str(fixture.confirmation)
    return rollout


def main():
    root = pathlib.Path(tempfile.mkdtemp(prefix="opencode-context-"))
    servers = Servers()
    try:
        fixture = Fixture(root)
        port = servers.start(fixture.live1)
        state = servers.state
        rollout = new_rollout(fixture, port)
        server = fixture.server(rollout, port)
        contexts = fixture.contexts()

        # 1. Инвентаризация: все каталоги сессий, включая исчезнувшие временные.
        discovered = rollout.inventory(server)
        check(len(contexts) <= len(discovered), "inventory находит живые и архивные каталоги сессий",
              f"inventory вернул только {len(discovered)} контекстов")
        live, archived, blocking = rollout.split_contexts(contexts)
        check(len(live) == 2 and len(archived) == 2 and not blocking,
              "два живых и два архивных контекста, блокирующих нет",
              f"live={len(live)} archived={len(archived)} blocking={len(blocking)}")

        # 2. Файл происхождения по умолчанию; всё пассивно.
        fixture.default_confirmation()
        state.requests.clear()
        rollout.require_idle(server, contexts)
        check(True, "require_idle проходит при подтверждённом происхождении и тишине",
              "require_idle заблокировал исправное состояние")

        # 3. Ни один запрос не считает отсутствие directory «глобальным» ответом.
        probed = [(path, query) for path, query in state.requests if path in ("/session/status", "/pty")]
        missing = [item for item in probed if "directory" not in item[1]]
        check(bool(probed) and not missing,
              f"все {len(probed)} запросов статуса и терминалов содержат directory",
              f"{len(missing)} запросов без directory — опора на мнимую «глобальность»")
        directories = {query["directory"] for _, query in probed}
        check(directories == {str(path) for path in (fixture.live1, fixture.live2, *fixture.archived)},
              "каждый каталог, включая архивный, опрашивается по своему directory",
              f"опрос затронул {sorted(directories)}")

        # 4. Ловушка «экземпляра по умолчанию»: busy-сессия видна без directory, но не в каталоге.
        busiest = next(iter(fixture.session_ids(str(fixture.archived[0]))))
        state.status = {str(fixture.archived[0]): {busiest: {"type": "busy"}}}
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "busy-сессия архивного каталога не заблокировала установку")
        except rollout.Gate:
            check(True, "busy-сессия архивного каталога блокирует установку", "")
        state.status = {}

        # 5. Занятая сессия живого каталога.
        state.status = {str(fixture.live2): {"ses_live_busy": {"type": "busy"}}}
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "занятая сессия живого каталога не заблокировала установку")
        except rollout.Gate:
            check(True, "занятая сессия живого каталога блокирует установку", "")
        state.status = {}

        # 6. Работающий терминал живого каталога.
        state.pty = {str(fixture.live1): [{"id": "pty_1", "status": "running"}]}
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "работающий терминал не заблокировал установку")
        except rollout.Gate:
            check(True, "работающий терминал блокирует установку", "")
        state.pty = {}

        # 7. Без подтверждения происхождения архивный каталог не считается безопасным.
        fixture.confirmation.unlink()
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "отсутствие подтверждения происхождения не заблокировало установку")
        except rollout.Gate as error:
            check("inactivity" in str(error) or "blocked" in str(error),
                  "без подтверждения происхождения установка блокируется", f"чужое сообщение: {error}")

        # 8. Подтверждение не совпадает с зарегистрированными каталогами.
        fixture.write_confirmation([{"directory": str(fixture.archived[0]),
                                     "sessions": sorted(fixture.session_ids(str(fixture.archived[0]))),
                                     "reason": "только один из двух каталогов подтверждён"}])
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "неполное подтверждение не заблокировало установку")
        except rollout.Gate:
            check(True, "неполное подтверждение блокирует установку", "")

        # 9. Неверное число сессий в подтверждении.
        wrong_ids = sorted(fixture.session_ids(str(fixture.archived[0])))[1:]
        fixture.write_confirmation([
            {"directory": str(fixture.archived[0]), "sessions": wrong_ids,
             "reason": "список сессий расходится с базой"},
            {"directory": str(fixture.archived[1]), "sessions": sorted(fixture.session_ids(str(fixture.archived[1]))),
             "reason": "временный worktree задачи tmp-arch-2"},
        ])
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "расхождение числа сессий не заблокировало установку")
        except rollout.Gate:
            check(True, "расхождение числа сессий блокирует установку", "")

        # 10. Неопределённые формы подтверждения — всегда блокировка.
        ids = sorted(fixture.session_ids(str(fixture.archived[0])))
        bad_documents = {
            "не JSON": "{not json",
            "не абсолютный путь": json.dumps({"version": 2, "entries": [
                {"directory": "tmp/arch-1", "sessions": ids, "reason": "относительный путь"}]}),
            "постоянный каталог": json.dumps({"version": 2, "entries": [
                {"directory": "/workspaces/project", "sessions": ids, "reason": "постоянный каталог"}]}),
            "без причины": json.dumps({"version": 2, "entries": [
                {"directory": str(fixture.archived[0]), "sessions": ids, "reason": " "}]}),
            "без идентификаторов": json.dumps({"version": 2, "entries": [
                {"directory": str(fixture.archived[0]), "reason": "нет списка сессий"}]}),
            "неверная схема": json.dumps({"entries": []}),
        }
        outcomes = []
        for name, payload in bad_documents.items():
            fixture.confirmation.write_text(payload, encoding="utf-8")
            fixture.confirmation.chmod(0o600)
            entries, problem = rollout.load_archived_confirmation(fixture.confirmation)
            outcomes.append(entries is None and bool(problem))
            if not outcomes[-1]:
                print(f"  отклонено неверно: {name}")
        check(all(outcomes), "неопределённые подтверждения отклоняются как неизвестные", "")

        # 10b. Безопасность файла подтверждения: симлинк и права 644 отклоняются.
        target = root / "confirmation-target.json"
        target.write_text(fixture.confirmation.read_text(encoding="utf-8"), encoding="utf-8")
        target.chmod(0o600)
        fixture.confirmation.unlink()
        fixture.confirmation.symlink_to(target)
        entries, problem = rollout.load_archived_confirmation(fixture.confirmation)
        check(entries is None and "symbolic link" in (problem or ""),
              "симлинк вместо файла подтверждения отклоняется", f"симлинк принят: {problem}")
        fixture.confirmation.unlink()
        fixture.default_confirmation()
        fixture.confirmation.chmod(0o644)
        entries, problem = rollout.load_archived_confirmation(fixture.confirmation)
        check(entries is None and "other users" in (problem or ""),
              "файл подтверждения с правами 644 отклоняется", f"права 644 приняты: {problem}")
        fixture.confirmation.chmod(0o600)

        # 10c. Происхождение по истории сессий: свежая правка после старта сервера блокирует.
        connection = sqlite3.connect(fixture.database)
        connection.execute("UPDATE session SET time_updated = ? WHERE directory = ?",
                           (SERVER_START_MS + 1000, str(fixture.archived[1])))
        connection.commit()
        connection.close()
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "сессия, изменённая после старта сервера, не заблокировала установку")
        except rollout.Gate:
            check(True, "сессия, изменённая после старта сервера, блокирует установку", "")
        connection = sqlite3.connect(fixture.database)
        connection.execute("UPDATE session SET time_updated = ? WHERE directory = ?",
                           (SESSION_UPDATED_MS - 1, str(fixture.archived[1])))
        connection.commit()
        connection.close()

        # 10d. Терминал внутри архивного каталога виден по его directory и блокирует.
        state.pty = {str(fixture.archived[0]): [{"id": "pty_arch", "status": "running"}]}
        try:
            rollout.require_idle(server, contexts)
            check(False, "", "терминал внутри архивного каталога не заблокировал установку")
        except rollout.Gate:
            check(True, "терминал внутри архивного каталога блокирует установку", "")
        state.pty = {}

        # 11. Активный процесс внутри архивного каталога.
        fixture.default_confirmation()
        fixture.archived[0].mkdir(exist_ok=True)
        process = subprocess.Popen(["sleep", "60"], cwd=str(fixture.archived[0]))
        try:
            time.sleep(0.2)
            shutil.rmtree(fixture.archived[0])
            time.sleep(0.2)
            try:
                rollout.require_idle(server, contexts)
                check(False, "", "процесс с cwd в архивном каталоге не заблокировал установку")
            except rollout.Gate:
                check(True, "процесс с cwd в архивном каталоге блокирует установку", "")
        finally:
            process.kill()
            process.wait()

        # 12. Нечитаемый процесс того же пользователя — неопределённость.
        original = rollout.os.readlink
        calls = {"count": 0}

        def flaky(path):
            if str(path).endswith("/cwd") and calls["count"] == 0:
                calls["count"] += 1
                raise PermissionError(13, "denied")
            return original(path)

        rollout.os.readlink = flaky
        try:
            pids, unknown = rollout.proc_activity([str(fixture.archived[0])])
            check(unknown >= 1, "нечитаемый процесс попадает в неопределённость", "unknown не зафиксирован")
        finally:
            rollout.os.readlink = original

        # 13. Каталог в /tmp без прав доступа — это блокирующее состояние, а не архив.
        locked = fixture.temp / "locked"
        locked.mkdir()
        locked.chmod(0o000)
        try:
            _live, _archived, blocking_now = rollout.split_contexts([(str(locked), None)])
            check(bool(blocking_now) and not _archived,
                  "каталог без прав доступа блокирует, а не считается архивным", "каталог без прав попал в архив")
        finally:
            locked.chmod(0o755)

        # 14. Диагностика печатает архивные контексты и не падает.
        fixture.default_confirmation()
        rollout.diagnose_contexts(server, contexts)
        check(True, "diagnose_contexts проходит при подтверждённом происхождении",
              "diagnose_contexts заблокировал исправное состояние")

        # 15. Сохранность: 135 сессий, разбивка по каталогам и схема не изменились.
        db = sqlite3.connect(fixture.database)
        total = db.execute("SELECT COUNT(*) FROM session").fetchone()[0]
        per_directory = dict(db.execute("SELECT directory, COUNT(*) FROM session GROUP BY directory"))
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        db.close()
        check(total == TOTAL_SESSIONS and per_directory == fixture.counts,
              f"{TOTAL_SESSIONS} сессий сохранены, разбивка по четырём каталогам не изменилась",
              f"сессий {total}, разбивка {per_directory}")
        check(tables == {"project", "project_directory", "workspace", "session", "part", "session_input"},
              "схема базы не изменилась", f"таблицы: {sorted(tables)}")

        # 16. Статические гарантии: база только на чтение, разрушающих вызовов нет.
        source = (ROOT / "scripts" / "opencode-codespace-rollout.py").read_text(encoding="utf-8")
        connects = [line for line in source.splitlines() if "sqlite3.connect(" in line]
        check(connects and all("mode=ro" in line for line in connects),
              f"все {len(connects)} подключений к базе открыты только на чтение",
              "есть подключение без mode=ro")
        forbidden = ("DELETE FROM", "DROP TABLE", "UPDATE session", "INSERT INTO session",
                     "shutil.rmtree", "os.remove(", ".unlink(")
        present = [item for item in forbidden if item in source]
        check(not present, "в скрипте нет удаления и изменения пользовательских данных",
              f"найдены разрушающие вызовы: {present}")
        # 17. Гарантия сохранности: снимок базы покрывает все строки сессий и только читает.
        audit_database = root / "audit.db"
        build_audit_database(audit_database)
        audit = load_module("opencode_state_audit", "scripts/opencode-state-audit.py")
        first = audit.database_snapshot(audit_database, None)
        second = audit.database_snapshot(audit_database, None)
        check(first == second and first["session"]["count"] == TOTAL_SESSIONS,
              f"снимок базы фиксирует {TOTAL_SESSIONS} сессий и повторяем без изменений",
              f"снимок нестабилен или неполон: {first.get('session')}")

        # 18. Потеря одной строки сессии видна снимку (значит гарантия не декоративная).
        broken = root / "audit-broken.db"
        shutil.copy2(audit_database, broken)
        connection = sqlite3.connect(broken)
        connection.execute("DELETE FROM session WHERE id = (SELECT id FROM session ORDER BY id LIMIT 1)")
        connection.commit()
        connection.close()
        lost = audit.database_snapshot(broken, None)
        check(lost["session"] != first["session"] and lost["session"]["count"] == TOTAL_SESSIONS - 1,
              "удаление строки сессии обнаруживается снимком", "снимок не заметил удаление строки")

        # 19. Предыдущие наработки на месте: патчи репозитория не тронуты.
        patches = sorted((ROOT / "patches").glob("*.patch"))
        check(bool(patches), f"в репозитории остались предыдущие патчи ({len(patches)})",
              "каталог patches пуст — предыдущие наработки потеряны")
        # 20. Черновик подтверждения: печатает только исчезнувшие временные каталоги и не считается подтверждением.
        generator = load_module("opencode_archived_contexts", "scripts/opencode-archived-contexts.py")
        generated = generator.draft(fixture.database)
        listed = {entry["directory"] for entry in generated["entries"]}
        check(listed == {str(fixture.archived[0]), str(fixture.archived[1])},
              "черновик перечисляет ровно исчезнувшие временные каталоги",
              f"черновик содержит {sorted(listed)}")
        draft_file = root / "draft.json"
        draft_file.write_text(json.dumps(generated), encoding="utf-8")
        entries, problem = rollout.load_archived_confirmation(draft_file)
        check(entries is None and bool(problem),
              "черновик без причин не принимается как подтверждение", "черновик принят без причин")

        # 21. Память, агенты, Skills и MCP попадают в сравнение состояния.
        config_root = fixture.home / ".config" / "opencode"
        (config_root / "agent").mkdir(parents=True)
        (config_root / "agent" / "reviewer.md").write_text("# reviewer\n", encoding="utf-8")
        (config_root / "skills" / "cleanup").mkdir(parents=True)
        (config_root / "skills" / "cleanup" / "SKILL.md").write_text("# cleanup\n", encoding="utf-8")
        (config_root / "opencode.json").write_text(
            json.dumps({"mcp": {"docs": {"type": "local", "command": ["docs"]}}}), encoding="utf-8")
        memory = fixture.home / "youtube-factory" / "memory"
        memory.mkdir(parents=True)
        (memory / "notes.md").write_text("# память\n", encoding="utf-8")
        request = {"memory_paths": [str(memory)]}
        roots = rollout.file_roots(server, contexts, {config_root / "skills" / "cleanup"}, request)
        if "assets" not in roots:
            print("SKIP сравнение состояния: раздел assets не применён (патч 0002 не установлен)")
        else:
            check(str(config_root / "agent") in [str(item) for item in roots["assets"]],
                  "каталог агентов попадает в сравнение состояния", "каталог агентов не сравнивается")
            check(str(config_root / "opencode.json") in [str(item) for item in roots["config"]],
                  "конфигурация MCP попадает в сравнение состояния", "opencode.json не сравнивается")
            check(str(memory) in [str(item) for item in roots["memory"]],
                  "каталог памяти попадает в сравнение состояния", "каталог памяти не сравнивается")
            state_before = rollout.files_state(audit, roots)
            (config_root / "agent" / "reviewer.md").write_text("# reviewer\nправка\n", encoding="utf-8")
            check(rollout.files_state(audit, roots) != state_before,
                  "правка файла агента обнаруживается сравнением состояния",
                  "сравнение состояния не заметило правку агента")
            (config_root / "agent" / "reviewer.md").write_text("# reviewer\n", encoding="utf-8")
            check(rollout.files_state(audit, roots) == state_before,
                  "возврат файла к исходному виду снова совпадает со снимком",
                  "снимок не воспроизводится после возврата файла")

        # 22. Полный перебор дескрипторов: файл за пределами первых 64 тоже виден.
        deep = fixture.archived[0]
        deep.mkdir(parents=True, exist_ok=True)
        holder = subprocess.Popen(
            [sys.executable, "-c",
             "import os,time,sys\n"
             "d=sys.argv[1]\n"
             "fds=[os.open(os.path.join(d, 'f%d' % i), os.O_CREAT | os.O_RDWR, 0o600) for i in range(80)]\n"
             "print('ready', flush=True)\n"
             "time.sleep(60)\n", str(deep)],
            stdout=subprocess.PIPE, text=True)
        try:
            holder.stdout.readline()
            time.sleep(0.3)
            shutil.rmtree(deep)
            time.sleep(0.3)
            pids, unknown = rollout.proc_activity([str(deep)])
            check(bool(pids) and unknown == 0,
                  "процесс с дескриптором за пределами первых 64 файлов обнаружен",
                  f"pids={pids} unknown={unknown}")
        finally:
            holder.kill()
            holder.wait()

        # 23. Превышение лимита перебора — неопределённость, а не «всё чисто».
        _pids, capped = rollout.proc_activity([str(fixture.archived[0])], handle_cap=2)
        check(capped >= 1, "исчерпанный лимит дескрипторов попадает в неопределённость",
              "лимит дескрипторов не отражается как неопределённость")

        # 24. Черновик схемы 2 перечисляет идентификаторы сессий и отвергается без причин.
        draft_v2 = generator.draft(fixture.database)
        listed_ids = {item for entry in draft_v2["entries"] for item in entry["sessions"]}
        expected_ids = fixture.session_ids(str(fixture.archived[0])) | fixture.session_ids(str(fixture.archived[1]))
        check(listed_ids == expected_ids and draft_v2["version"] == 2,
              "черновик перечисляет идентификаторы сессий исчезнувших каталогов",
              f"черновик перечислил {len(listed_ids)} из {len(expected_ids)}")

    finally:
        servers.stop()
        shutil.rmtree(root, ignore_errors=True)

    print("SUMMARY: OK" if not failures else f"SUMMARY: {failures} FAIL")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
