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
# Use the same lock as the existing safe Python guardian. Acquire it before
# reading credentials or probing so concurrent invocations cannot race.
umask 077
exec 9>>"$HOME/.config/opencode-guardian.lock"
if ! flock -n -x 9; then
  echo 'Guardian already running; no action taken' >&2
  exit 1
fi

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
  if [ -z "${OPENCODE_SERVER_PASSWORD:-}" ] || [ "$OPENCODE_SERVER_PASSWORD" != "$NEW_PW" ]; then
    unset NEW_PW
    echo "ERROR: supplied password differs from stored credentials; refusing rotation" >&2
    exit 1
  fi
  unset NEW_PW
elif [ -n "${OPENCODE_SERVER_PASSWORD:-}" ]; then
  : # пароль из окружения (например, передан вызывающим шагом)
else
  echo "ERROR: stored password unavailable; refusing to create or rotate credentials" >&2
  exit 1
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
  OPENCODE_CHECK_MODE="$1" OPENCODE_CHECK_PORT="$PORT" OPENCODE_SERVER_PASSWORD="$OPENCODE_SERVER_PASSWORD" python3 -c '
import base64,http.client,json,os,sys
try:
 c=http.client.HTTPConnection("127.0.0.1",int(os.environ["OPENCODE_CHECK_PORT"]),timeout=5)
 h={}
 if os.environ["OPENCODE_CHECK_MODE"]=="auth":
  h["Authorization"]="Basic "+base64.b64encode(("opencode:"+os.environ["OPENCODE_SERVER_PASSWORD"]).encode()).decode()
 c.request("GET","/global/health",headers=h);r=c.getresponse();data=r.read(8192);obj=json.loads(data);sys.exit(0 if r.status==200 and isinstance(obj,dict) and obj.get("healthy") is True else 1)
except Exception:sys.exit(1)' 2>/dev/null
}

BIN="$(find_opencode)" || { echo "ОШИБКА: бинарник opencode не найден (запуск без установки новой версии)" >&2; exit 1; }

# --- если сервер здоров и пароль не менялся — выходим -------------------------
if [ "$PW_CHANGED" -eq 0 ] && [ "$FORCE_RESTART" -eq 0 ] && health_json auth; then
  echo "OK: OpenCode уже работает на порту $PORT (JSON /global/health подтверждён)"
  exit 0
fi

# --- запуск ------------------------------------------------------------------
# Never replace a working server. HOME is used only for the known stale legacy default,
# matching the current server; no claim is made that it is the factory directory.
TARGET_DIR="${OPENCODE_PROJECT_DIR:-$PROJECT_DIR_DEFAULT}"
# Match the already running server's observed HOME cwd only for the stale legacy default.
if [ "$TARGET_DIR" = "/workspaces/youtube-content-factory" ] && [ ! -d "$TARGET_DIR" ]; then
  TARGET_DIR="$HOME"
fi
if [ ! -d "$TARGET_DIR" ]; then
  echo "ERROR: configured project directory does not exist; refusing restart" >&2
  exit 1
fi
cd "$TARGET_DIR" || { echo "ERROR: cannot enter project directory; refusing restart" >&2; exit 1; }
# Never kill a server (including one that is busy or uses a different password).
# Serialize guardian attempts; recheck health and port under the lock.
if health_json auth; then
  [ "$PW_CHANGED" -eq 0 ] && [ "$FORCE_RESTART" -eq 0 ] || { echo "ERROR: refusing to replace a running server" >&2; exit 1; }
  echo "OK: existing server preserved"; exit 0
fi
if ! OPENCODE_CHECK_PORT="$PORT" python3 -c 'import os,socket; s=socket.socket(); s.bind(("0.0.0.0",int(os.environ["OPENCODE_CHECK_PORT"]))); s.close()' 2>/dev/null; then
  echo "ERROR: port is occupied or cannot be checked; refusing restart" >&2
  exit 1
fi
save_env

echo "Запуск: $BIN serve --hostname $HOST --port $PORT (каталог: $PWD)"
# Пароль уходит в окружение процесса, а не в его командную строку
OPENCODE_SERVER_PASSWORD="$OPENCODE_SERVER_PASSWORD" \
  setsid nohup $BIN serve --hostname "$HOST" --port "$PORT" \
  >> "$LOG_FILE" 2>&1 < /dev/null 9>&- &
sleep 2

OK=0
for _ in $(seq 1 45); do
  if health_json auth; then OK=1; break; fi
  sleep 1
done

if [ "$OK" -eq 1 ]; then
  echo "OK: OpenCode запущен и отвечает JSON на /global/health (порт $PORT)"
  if health_json noauth; then
    echo "ОШИБКА: сервер отвечает БЕЗ пароля — защита не активна" >&2
    exit 1
  fi
  echo "OK: Basic auth активен (запрос без пароля отклоняется)"
  exit 0
fi

echo "ОШИБКА: сервер не ответил JSON за 45 с. Последние строки лога ($LOG_FILE):" >&2
echo "Server output is retained privately in its log; not printed here." >&2
exit 1
