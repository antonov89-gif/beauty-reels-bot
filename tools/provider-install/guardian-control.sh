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
umask 077
# Use the existing NVM runtime even during noninteractive container startup.
for runtime in "$HOME/nvm/current/bin" "$HOME/.nvm/current/bin"; do
  if [ -x "$runtime/node" ]; then export PATH="$runtime:$PATH"; break; fi
done
export OPENCODE_DISABLE_AUTOUPDATE=1
mkdir -p "$HOME/.local/state"
# Lock order: startup (caller), controller, guardian; children inherit neither lock.
controller_root="$HOME/.local/state/opencode-rollout"
mkdir -p "$controller_root"
python3 - "$controller_root" <<'CONTROLLERLOCKPY'
import os,stat,sys
from pathlib import Path
p=Path(sys.argv[1]);s=p.lstat()
if p.is_symlink() or not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
 raise SystemExit("Unsafe controller lock directory")
p=p/"controller.lock"
if p.exists() or p.is_symlink():
 s=p.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or stat.S_IMODE(s.st_mode)!=0o600:
  raise SystemExit("Unsafe controller lock")
CONTROLLERLOCKPY
exec 7>>"$controller_root/controller.lock"
flock -n 7 || exit 0
lock="$HOME/.local/state/opencode-guardian.lock"
if [ -L "$lock" ] || { [ -e "$lock" ] && [ ! -O "$lock" ]; }; then
  echo "Refusing an unsafe guardian lock" >&2; exit 1
fi
exec 9>>"$lock"
flock -n 9 || exit 0

PORT="${OPENCODE_PORT:-4096}"
HOST="${OPENCODE_HOST:-0.0.0.0}"
ENV_FILE="${OPENCODE_ENV_FILE:-$HOME/.config/opencode-server.env}"
LOG_FILE="${OPENCODE_LOG_FILE:-$HOME/.opencode-serve.log}"
PROJECT_DIR_DEFAULT="${OPENCODE_PROJECT_DIR:-/workspaces/youtube-content-factory}"

mkdir -p "$HOME/.config" "$HOME/.local/bin"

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

# Recovery must reuse the existing private configuration and password.
if [ ! -f "$ENV_FILE" ] || [ -L "$ENV_FILE" ] || [ ! -O "$ENV_FILE" ] || [ "$(stat -c %a "$ENV_FILE")" != 600 ]; then
  echo "Existing private server configuration required; no password generated" >&2; exit 1
fi
# --- загрузка сохранённой конфигурации ---------------------------------------
if [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090
  . "$ENV_FILE"
fi
PORT="${OPENCODE_PORT:-$PORT}"

if [ -z "${OPENCODE_SERVER_PASSWORD:-}" ]; then
  echo "Saved server password missing; no password generated" >&2; exit 1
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
  if [ "$PW_CHANGED" -eq 0 ] && [ -f "$ENV_FILE" ]; then return 0; fi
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
  # managed-ELF-selection: never fall back to npm once the managed directory exists.
  if [ -d "$HOME/.local/share/opencode-managed" ]; then
    python3 - "$HOME/.local/share/opencode-managed" <<'MANAGEDPY'
import hashlib,json,os,stat,sys
from pathlib import Path
root=Path(sys.argv[1]);binary=root/"opencode";policy=root/"policy.json"
for path in (root,binary,policy):
 info=path.lstat()
 if stat.S_ISLNK(info.st_mode) or info.st_uid!=os.getuid():raise SystemExit("Unsafe managed executable ownership")
 if path==root and (not stat.S_ISDIR(info.st_mode) or info.st_mode&0o077):raise SystemExit("Unsafe managed directory")
 if path!=root and (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o6022):raise SystemExit("Unsafe managed file")
if stat.S_IMODE(policy.stat().st_mode)!=0o600:raise SystemExit("Unsafe managed policy")
data=json.loads(policy.read_text());allowed=data.get("allowed_sha256")
pinned={"aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173","938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478"}
if not isinstance(allowed,list) or not allowed or not set(allowed)<=pinned:raise SystemExit("Unknown managed policy")
with binary.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
if digest not in allowed:raise SystemExit("Managed executable hash differs from reviewed policy; no npm fallback")
print(binary)
MANAGEDPY
    return $?
  fi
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
  OPENCODE_SERVER_PASSWORD="$OPENCODE_SERVER_PASSWORD" python3 - "$PORT" "$1" <<'HEALTHPY'
import base64,http.client,json,os,sys
port=int(sys.argv[1]);mode=sys.argv[2]
def probe(auth):
 c=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
 try:
  headers={}
  if auth:headers["Authorization"]="Basic "+base64.b64encode(("opencode:"+os.environ["OPENCODE_SERVER_PASSWORD"]).encode()).decode()
  c.request("GET","/global/health",headers=headers);r=c.getresponse();return r.status,r.read(4096)
 finally:c.close()
try:
 code,body=probe(mode=="auth")
 good=code==200 and json.loads(body).get("healthy") is True and json.loads(body).get("version")=="1.19.6"
 if mode=="auth":good=good and probe(False)[0]==401
 sys.exit(0 if good else 1)
except (OSError,ValueError,http.client.HTTPException):sys.exit(1)
HEALTHPY
}

BIN="$(find_opencode)" || { echo "ОШИБКА: бинарник opencode не найден (запуск без установки новой версии)" >&2; exit 1; }

# --- если сервер здоров и пароль не менялся — выходим -------------------------
if [ "$PW_CHANGED" -eq 0 ] && [ "$FORCE_RESTART" -eq 0 ] && health_json auth; then
  save_env
  echo "OK: OpenCode уже работает на порту $PORT (JSON /global/health подтверждён)"
  exit 0
fi

# --- запуск ------------------------------------------------------------------
# Never stop a live server or interfere with another project.
python3 - "$controller_root" <<'TRANSACTIONCHECKPY'
import hashlib,json,os,stat,sys
from pathlib import Path
root=Path(sys.argv[1]);latest={}
def read(path):
 s=path.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or s.st_mode&0o077:
  raise SystemExit("Unsafe private transaction evidence")
 return json.loads(path.read_text())
for folder in root.iterdir():
 if not folder.name.isdigit() or not folder.is_dir():continue
 s=folder.lstat()
 if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
  raise SystemExit("Unsafe transaction directory")
 p=folder/"journal.json"
 if not p.exists():continue
 j=read(p);result=read(folder/"result.json") if (folder/"result.json").exists() else {}
 closed=read(folder/"keeper-closed.json") if (folder/"keeper-closed.json").exists() else {}
 if j.get("committed") is True:expected=j["intended"]
 elif result.get("status")=="rolled-back" and result.get("sha256")==j["original"]:expected=j["original"]
 elif closed.get("status")=="rolled-back" and closed.get("sha256")==j["original"] and closed.get("authenticated_health") is True:
  expected=j["original"]
 else:raise SystemExit("Unresolved maintenance journal; preserve data and complete reviewed recovery first")
 target=Path(j["server"]["executable"])
 if str(target) not in latest or int(folder.name)>latest[str(target)][0]:latest[str(target)]=(int(folder.name),expected)
for name,(_,expected) in latest.items():
 p=Path(name);s=p.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o6022:
  raise SystemExit("Transaction executable ownership or permissions changed")
 with p.open("rb") as f:actual=hashlib.file_digest(f,"sha256").hexdigest()
 if actual!=expected:raise SystemExit("Actual executable conflicts with the latest confirmed transaction")
TRANSACTIONCHECKPY
python3 - "$PORT" <<'IDLEPY'
import os,pathlib,socket,sys
with socket.socket() as s:
 s.settimeout(1)
 if s.connect_ex(("127.0.0.1",int(sys.argv[1])))==0:
  raise SystemExit("Listener exists but protected health is unconfirmed; no restart attempted")
for proc in pathlib.Path("/proc").glob("[0-9]*"):
 try:
  if proc.stat().st_uid!=os.getuid():continue
  args=(proc/"cmdline").read_bytes().split(b"\0")
  if b"serve" in args and any(pathlib.Path(os.fsdecode(a)).name in ("opencode","opencode.exe") for a in args):
   raise SystemExit("Existing OpenCode server process found; no restart attempted")
 except (FileNotFoundError,ProcessLookupError):pass
IDLEPY

cd "${OPENCODE_PROJECT_DIR:-$PROJECT_DIR_DEFAULT}" 2>/dev/null || cd "$HOME"
save_env

echo "Запуск: $BIN serve --hostname $HOST --port $PORT (каталог: $PWD)"
# Пароль уходит в окружение процесса, а не в его командную строку
OPENCODE_SERVER_PASSWORD="$OPENCODE_SERVER_PASSWORD" \
  setsid nohup "$BIN" serve --hostname "$HOST" --port "$PORT" \
  >> "$LOG_FILE" 2>&1 < /dev/null 7>&- 9>&- &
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
tail -n 30 "$LOG_FILE" >&2 || true
exit 1
