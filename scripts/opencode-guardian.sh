#!/usr/bin/env bash
# =============================================================================
# OpenCode Guardian — идемпотентный запуск и контроль сервера OpenCode (V1 API)
# для GitHub Codespace "special halibut".
#
# Что делает:
#   1) читает/создаёт файл пароля ~/.config/opencode-server.env (chmod 600);
#   2) если сервер здоров и пароль не менялся — выходит (ничего не перезапускает);
#   3) иначе запускает `opencode serve` с Basic auth и проверяет результат.
#
# Гарантии сохранности: скрипт НЕ удаляет и НЕ изменяет сессии, модели, Skills,
# MCP и проекты (они лежат в ~/.config/opencode и ~/.local/share/opencode).
# Бинарник берётся только существующий (без npx/загрузки «последней» версии —
# иначе можно незаметно сменить версию, которой написаны данные).
#
# Пароль никогда не попадает в аргументы процессов (curl получает его через
# stdin-конфиг), в лог скрипта или на экран.
#
# Использование:
#   opencode-guardian.sh                        # обычный запуск/проверка
#   opencode-guardian.sh --password-file FILE   # сменить пароль на первую строку FILE
#   opencode-guardian.sh --force-restart        # перезапустить даже здоровый сервер
# =============================================================================
set -euo pipefail

PORT="${OPENCODE_PORT:-4096}"
HOST="${OPENCODE_HOST:-0.0.0.0}"
ENV_FILE="${OPENCODE_ENV_FILE:-$HOME/.config/opencode-server.env}"
LOG_FILE="${OPENCODE_LOG_FILE:-$HOME/.opencode-serve.log}"
PROJECT_DIR_DEFAULT="${OPENCODE_PROJECT_DIR:-/workspaces/youtube-content-factory}"

mkdir -p "$HOME/.config" "$HOME/.local/bin"
[[ "$PORT" =~ ^[1-9][0-9]{0,4}$ ]] && (( PORT <= 65535 )) || exit 2
umask 077
# cron, the user unit, an SSH launch and interactive shells can arrive together.
exec 9>"$HOME/.config/opencode-guardian-$PORT.lock"
flock -w 20 9 || { echo "OpenCode guardian: another check is still running" >&2; exit 1; }

# --- разбор аргументов -------------------------------------------------------
PASSWORD_FILE=""
FORCE_RESTART=0
while [ $# -gt 0 ]; do
  case "$1" in
    --password-file) PASSWORD_FILE="${2:-}"; shift 2 ;;
    --force-restart) FORCE_RESTART=1; shift ;;
    *) echo "Неизвестный аргумент: $1" >&2; exit 2 ;;
  esac
done

# --- загрузка сохранённой конфигурации ---------------------------------------
if [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090
  . "$ENV_FILE"
fi

# --- выбор пароля: файл > переменная окружения > сохранённый > генерация ------
PW_CHANGED=0
if [ -n "$PASSWORD_FILE" ]; then
  [ -f "$PASSWORD_FILE" ] || { echo "Файл пароля не найден: $PASSWORD_FILE" >&2; exit 2; }
  NEW_PW="$(head -n1 "$PASSWORD_FILE" | tr -d '\r')"
  [ -n "$NEW_PW" ] || { echo "Файл пароля пуст" >&2; exit 2; }
  if [ "${OPENCODE_SERVER_PASSWORD:-}" != "$NEW_PW" ]; then PW_CHANGED=1; fi
  OPENCODE_SERVER_PASSWORD="$NEW_PW"
  unset NEW_PW
elif [ -n "${OPENCODE_SERVER_PASSWORD:-}" ]; then
  : # пароль из окружения (например, передан вызывающим шагом)
else
  OPENCODE_SERVER_PASSWORD="$(openssl rand -base64 24 | tr '+/' '-_')"
  PW_CHANGED=1
fi

case "$OPENCODE_SERVER_PASSWORD" in
  *$'\n'*) echo "ОШИБКА: пароль не может содержать перевод строки" >&2; exit 2 ;;
esac

# Значение в env-файле экранируется для shell (одинарные кавычки внутри пароля
# не ломают файл и не позволяют выполнить код при его чтении).
shell_quote() {
  printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}

save_env() {
  local tmp
  tmp="$(mktemp "$ENV_FILE.XXXXXX")"
  chmod 600 "$tmp"
  {
    printf 'OPENCODE_SERVER_PASSWORD=%s\n' "$(shell_quote "$OPENCODE_SERVER_PASSWORD")"
    printf 'OPENCODE_PROJECT_DIR=%s\n' "$(shell_quote "${OPENCODE_PROJECT_DIR:-$PROJECT_DIR_DEFAULT}")"
    printf 'OPENCODE_PORT=%s\n' "$(shell_quote "$PORT")"
  } > "$tmp"
  mv -f "$tmp" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
}

# --- поиск существующего бинарника opencode (без загрузки новых версий) -------
find_opencode() {
  if command -v opencode >/dev/null 2>&1; then command -v opencode; return 0; fi
  local c
  for c in "$HOME/.opencode/bin/opencode" "$HOME/.local/bin/opencode" \
           "$HOME/.npm-global/bin/opencode" "$HOME/node_modules/.bin/opencode"; do
    if [ -x "$c" ]; then echo "$c"; return 0; fi
  done
  return 1
}

# --- проверка здоровья: ответ должен быть JSON, а не HTML ---------------------
health_json() {
  OPENCODE_SERVER_PASSWORD="$OPENCODE_SERVER_PASSWORD" python3 - "$PORT" <<'PY'
import base64, http.client, json, os, sys

def probe(headers):
    connection = http.client.HTTPConnection("127.0.0.1", int(sys.argv[1]), timeout=2)
    try:
        connection.request("GET", "/global/health", headers=headers)
        response = connection.getresponse()
        return response.status, response.read(4096)
    finally:
        connection.close()

try:
    if probe({})[0] != 401:
        sys.exit(1)
    username = os.environ.get("OPENCODE_SERVER_USERNAME", "opencode")
    token = base64.b64encode((username + ":" + os.environ["OPENCODE_SERVER_PASSWORD"]).encode())
    status, body = probe({"Authorization": "Basic " + token.decode()})
    sys.exit(0 if status == 200 and json.loads(body).get("healthy") is True else 1)
except (OSError, http.client.HTTPException, ValueError, AttributeError):
    sys.exit(1)
PY
}

BIN="$(find_opencode)" || { echo "ОШИБКА: бинарник opencode не найден (запуск без установки новой версии)" >&2; exit 1; }

# --- если сервер здоров и пароль не менялся — выходим -------------------------
if [ "$PW_CHANGED" -eq 0 ] && [ "$FORCE_RESTART" -eq 0 ] && health_json; then
  echo "OK: OpenCode уже работает на порту $PORT (JSON /global/health подтверждён)"
  exit 0
fi

# --- запуск ------------------------------------------------------------------
listeners="$(ss -Hltnp "sport = :$PORT")"
if [ -n "$listeners" ]; then
  if [ "$FORCE_RESTART" -eq 0 ] && [ -z "$PASSWORD_FILE" ]; then
    echo "OpenCode guardian: occupied port failed health check; no process stopped" >&2
    exit 1
  fi
  # Explicit maintenance can stop only the verified owner of this listening port.
  # A pidfd avoids signalling a different process after PID reuse.
  python3 - "$PORT" "$listeners" <<'PY'
import os, pathlib, re, signal, sys

port, listeners = sys.argv[1:]
pids = set(re.findall(r"\bpid=(\d+)", listeners))
if len(pids) != 1 or any("pid=" not in line for line in listeners.splitlines()):
    sys.exit("OpenCode guardian: listening process cannot be identified")
pid = int(pids.pop())
with os.fdopen(os.pidfd_open(pid), "rb") as process:
    proc = pathlib.Path("/proc") / str(pid)
    argv = (proc / "cmdline").read_bytes().split(b"\0")
    if proc.stat().st_uid != os.getuid() or len(argv) < 4 or (
        pathlib.Path(os.fsdecode(argv[0])).name, argv[1]
    ) != ("opencode", b"serve") or [argv[i + 1] for i in range(2, len(argv) - 1) if argv[i] == b"--port"] != [port.encode()]:
        sys.exit("OpenCode guardian: refusing to stop an unrelated listener")
    signal.pidfd_send_signal(process.fileno(), signal.SIGTERM)
PY
  for _ in $(seq 1 10); do
    [ -z "$(ss -Hltn "sport = :$PORT")" ] && break
    sleep 1
  done
  [ -z "$(ss -Hltn "sport = :$PORT")" ] || { echo "OpenCode guardian: port still occupied" >&2; exit 1; }
fi

cd "${OPENCODE_PROJECT_DIR:-$PROJECT_DIR_DEFAULT}" 2>/dev/null || cd "$HOME"
save_env

echo "Запуск: $BIN serve --hostname $HOST --port $PORT (каталог: $PWD)"
# Пароль уходит в окружение процесса, а не в его командную строку
OPENCODE_SERVER_PASSWORD="$OPENCODE_SERVER_PASSWORD" \
  setsid nohup "$BIN" serve --hostname "$HOST" --port "$PORT" \
  >> "$LOG_FILE" 2>&1 < /dev/null 9>&- &
sleep 2

OK=0
deadline=$((SECONDS + 45))
while (( SECONDS < deadline )); do
  if health_json; then OK=1; break; fi
  sleep 1
done

if [ "$OK" -eq 1 ]; then
  echo "OK: OpenCode запущен и отвечает JSON на /global/health (порт $PORT)"
  echo "OK: Basic auth активен (запрос без пароля отклоняется)"
  exit 0
fi

echo "ОШИБКА: OpenCode не подтвердил 401/200. Локальный журнал: $LOG_FILE" >&2
exit 1
