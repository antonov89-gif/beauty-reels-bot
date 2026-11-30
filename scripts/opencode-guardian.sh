#!/usr/bin/env bash
# =============================================================================
# OpenCode Guardian — идемпотентный запуск и контроль сервера OpenCode (V1 API)
# для GitHub Codespace "special halibut".
#
# Что делает:
#   1) читает существующий файл пароля, не создавая и не меняя пароль;
#   2) при здоровом сервере выходит; занятый порт никогда не освобождает силой;
#   3) при подтверждённом свободном порте, отсутствии конфликтующей работы и
#      в пределах лимита запусков запускает `opencode serve` с Basic auth.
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
#   opencode-guardian.sh --password-file FILE   # verify the existing password; never rotate
#   opencode-guardian.sh --force-restart        # never replaces a running server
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
# A free port is required but not sufficient: do not disrupt concurrent work.
# Count starts across both guardian implementations, under the shared lock.
if ! python3 - <<'PY'
import json,os,sys,time
from pathlib import Path
for p in Path('/proc').iterdir():
 if not p.name.isdigit() or int(p.name)==os.getpid():continue
 try:
  args=(p/'cmdline').read_bytes().split(b'\0');exe=os.path.basename(args[0]).lower()
  if b'blender' in exe or b'ffmpeg' in exe or exe in (b'opencode',b'opencode-linux-x64',b'opencode-linux-x64-baseline'):
   print('active_work_refusing_start',file=sys.stderr);sys.exit(1)
 except (OSError,IndexError):pass
root=Path.home()/'.local/state/opencode-guardian';root.mkdir(mode=0o700,parents=True,exist_ok=True)
if root.is_symlink() or root.stat().st_uid!=os.getuid():sys.exit(1)
p=root/'start-attempts.json';now=time.time();history=[]
if p.is_symlink():sys.exit(1)
if p.exists():
 try:
  obj=json.loads(p.read_text())
  if not isinstance(obj,list) or any(not isinstance(x,(int,float)) or x>now+60 for x in obj):sys.exit(1)
  history=[x for x in obj if now-x<900]
 except (OSError,ValueError):sys.exit(1)
if len(history)>=3:print('restart_rate_limited',file=sys.stderr);sys.exit(1)
tmp=root/('attempts-'+os.urandom(12).hex()+'.tmp');fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
try:
 with os.fdopen(fd,'w') as f:json.dump(history+[now],f);f.flush();os.fsync(f.fileno())
 os.replace(tmp,p)
finally:
 if tmp.exists():tmp.unlink()
PY
then
  echo 'ERROR: active work or restart limit; no server started' >&2
  exit 1
fi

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
