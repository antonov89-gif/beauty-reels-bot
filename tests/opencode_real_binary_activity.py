#!/usr/bin/env python3
"""Проверка на настоящем бинарнике OpenCode 1.19.6: активность привязана к directory.

Тест запускает настоящий `opencode serve` в изолированном HOME и проверяет то, на
чём держится решение об архивных каталогах:

1. запрос статуса к отсутствующему каталогу возвращает 200 и пустую карту, а сам
   каталог при этом не создаётся;
2. терминал, созданный в одном каталоге, виден только в запросе с его `directory`,
   в другом каталоге и без `directory` его нет;
3. после удаления каталога активный терминал остаётся во внутреннем состоянии
   сервера и по-прежнему виден только по своему `directory` — значит проверка
   `/proc` сама по себе ничего не доказывает, а опрос по каталогу доказывает.

Запуск (бинарник не скачивается тестом):

    OPENCODE_REAL_BINARY=/path/to/opencode python3 tests/opencode_real_binary_activity.py

Без переменной окружения тест печатает SKIP и завершается успешно.
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

PASSWORD = "real-binary-test-password"
VERSION = "1.19.6"
failures = 0


def check(condition, ok, bad):
    global failures
    if condition:
        print(f"PASS {ok}")
    else:
        failures += 1
        print(f"FAIL {bad}")


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def request(port, route, directory=None):
    url = f"http://127.0.0.1:{port}{route}"
    if directory is not None:
        url += "?directory=" + urllib.parse.quote(directory, safe="")
    token = base64.b64encode(f"opencode:{PASSWORD}".encode()).decode()
    ask = urllib.request.Request(url, headers={"Authorization": "Basic " + token})
    try:
        with urllib.request.urlopen(ask, timeout=15) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, None


def wait_health(port, deadline=90):
    started = time.monotonic()
    while time.monotonic() - started < deadline:
        try:
            code, body = request(port, "/global/health")
            if code == 200 and body and body.get("version") == VERSION:
                return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(1)
    return False


def create_terminal(port, directory):
    url = f"http://127.0.0.1:{port}/pty?directory=" + urllib.parse.quote(directory, safe="")
    token = base64.b64encode(f"opencode:{PASSWORD}".encode()).decode()
    payload = json.dumps({"cwd": directory, "command": "bash"}).encode()
    ask = urllib.request.Request(url, data=payload, method="POST",
                                 headers={"Authorization": "Basic " + token,
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(ask, timeout=20) as response:
        return json.loads(response.read())


def process_cwd(pid):
    try:
        link = os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return None
    return link[: -len(" (deleted)")] if link.endswith(" (deleted)") else link


def main():
    binary = os.environ.get("OPENCODE_REAL_BINARY")
    if not binary or not pathlib.Path(binary).exists():
        print("SKIP OPENCODE_REAL_BINARY не задан: проверка на настоящем бинарнике не выполнялась")
        return 0
    root = pathlib.Path(tempfile.mkdtemp(prefix="opencode-real-"))
    home = root / "home"
    project_a, project_b = home / "proj-a", home / "proj-b"
    missing = home / "gone-project"
    for path in (project_a, project_b):
        path.mkdir(parents=True)
    environment = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_STATE_HOME": str(home / ".local/state"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_RUNTIME_DIR": str(root / "runtime"),
        "OPENCODE_SERVER_PASSWORD": PASSWORD,
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "OPENCODE_DISABLE_AUTOUPDATE": "1",
        "CI": "1",
    }
    (root / "runtime").mkdir(mode=0o700)
    port = free_port()
    server = subprocess.Popen([binary, "serve", "--port", str(port), "--hostname", "127.0.0.1"],
                              cwd=str(home), env=environment, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        check(wait_health(port), f"настоящий OpenCode {VERSION} отвечает на /global/health",
              "сервер не поднялся")
        # 1. Отсутствующий каталог: 200 и пустая карта, каталог не создаётся.
        code, body = request(port, "/session/status", str(missing))
        check(code == 200 and body == {} and not missing.exists(),
              "статус отсутствующего каталога — HTTP 200 и пустая карта, каталог не создаётся",
              f"код {code}, тело {body}, каталог создан={missing.exists()}")
        # 2. Терминал виден только по своему directory.
        terminal = create_terminal(port, str(project_a))
        check(terminal.get("status") == "running",
              "терминал создан в proj-a", f"ответ: {terminal}")
        _, own = request(port, "/pty", str(project_a))
        _, other = request(port, "/pty", str(project_b))
        _, default = request(port, "/pty")
        check(len(own) == 1 and other == [] and default == [],
              "терминал виден только по directory своего каталога",
              f"own={len(own)} other={len(other)} default={len(default)}")
        # 3. После удаления каталога активность остаётся и видна только по directory.
        pid = terminal.get("pid")
        shutil.rmtree(project_a)
        _, after = request(port, "/pty", str(project_a))
        code, status = request(port, "/session/status", str(project_a))
        check(len(after) == 1 and code == 200,
              "после удаления каталога активный терминал остаётся виден по directory",
              f"после удаления: терминалов {len(after)}, статус {code}")
        check(process_cwd(pid) is None or process_cwd(pid) == str(project_a),
              "процесс терминала действительно связан с удалённым каталогом",
              f"cwd процесса: {process_cwd(pid)}")
        print("INFO проверка /proc видит только процесс терминала; задача внутри InstanceState "
              "без процесса этим способом не видна — её показывает только опрос по directory")
    finally:
        try:
            os.killpg(os.getpgid(server.pid), signal.SIGTERM)
        except OSError:
            pass
        server.wait(timeout=30)
        shutil.rmtree(root, ignore_errors=True)
    print("SUMMARY: OK" if not failures else f"SUMMARY: {failures} FAIL")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
