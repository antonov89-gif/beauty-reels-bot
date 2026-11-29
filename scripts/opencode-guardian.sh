#!/usr/bin/env bash
# =============================================================================
# OpenCode Guardian — идемпотентный запуск и контроль сервера OpenCode (V1 API)
# для GitHub Codespace "special halibut".
#
# Что делает:
#   1) читает/создаёт файл пароля ~/.config/opencode-server.env (chmod 600);
#   2) если сервер здоров — выходит (ничего не перезапускает);
#   3) если нет — запускает `opencode serve` с Basic auth и проверяет результат.
#
# Гарантии сохранности: скрипт НЕ удаляет и НЕ изменяет сессии, модели, Skills,
# MCP и проекты (они лежат в ~/.config/opencode и ~/.local/share/opencode).
#
# Использование:
#   opencode-guardian.sh                        # обычный запуск/проверка
#   opencode-guardian.sh --password-file FILE   # сменить пароль на содержимое FILE
#   opencode-guardian.sh --force-restart        # перезапустить даже здоровый сервер
# =============================================================================
set -u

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

# --- загрузка сохранённой конфигурации ---------------------------------------
if [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090
  . "$ENV_FILE"
fi

# --- выбор пароля: файл > переменная окружения > сохранённый > генерация ------
PW_CHANGED=0
if [ -n "$PASSWORD_FILE" ]; then
  [ -f "$PASSWORD_FILE" ] || { echo "Файл пароля не найден: $PASSWORD_FILE" >&2; exit 2; }
  NEW_PW="$(head -n1 "$PASSWORD_FILE" | tr -d '\r\n')"
  [ -n "$NEW_PW" ] || { echo "Файл пароля пуст" >&2; exit 2; }
  if [ "${OPENCODE_SERVER_PASSWORD:-}" != "$NEW_PW" ]; then PW_CHANGED=1; fi
  OPENCODE_SERVER_PASSWORD="$NEW_PW"
elif [ -n "${OPENCODE_SERVER_PASSWORD:-}" ]; then
  : # пароль пришёл из окружения (например, из секрета GitHub Actions)
else
  if command -v openssl >/dev/null 2>&1; then
    OPENCODE_SERVER_PASSWORD="$(openssl rand -base64 24 | tr '+/' '-_')"
  else
    OPENCODE_SERVER_PASSWORD="$(head -c 24 /dev/urandom | base64 | tr '+/' '-_')"
  fi
  PW_CHANGED=1
fi

save_env() {
  {
    printf "OPENCODE_SERVER_PASSWORD='%s'\n" "$OPENCODE_SERVER_PASSWORD"
    printf "OPENCODE_PROJECT_DIR='%s'\n" "${OPENCODE_PROJECT_DIR:-$PROJECT_DIR_DEFAULT}"
    printf "OPENCODE_PORT='%s'\n" "$PORT"
  } > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
}

# --- поиск бинарника opencode ------------------------------------------------
find_opencode() {
  if command -v opencode >/dev/null 2>&1; then command -v opencode; return 0; fi
  local c
  for c in "$HOME/.opencode/bin/opencode" "$HOME/.local/bin/opencode" \
           "$HOME/.npm-global/bin/opencode" "$HOME/node_modules/.bin/opencode"; do
    if [ -x "$c" ]; then echo "$c"; return 0; fi
  done
  # npx как последний вариант
  if command -v npx >/dev/null 2>&1; then echo "npx --yes opencode-ai"; return 0; fi
  return 1
}

# --- проверка здоровья: ответ должен быть JSON, а не HTML ---------------------
health_json() {
  # $1 = "auth" | "noauth"
  local out
  if [ "$1" = "auth" ]; then
    out="$(curl -sS -m 8 -u "opencode:${OPENCODE_SERVER_PASSWORD}" \
      "http://127.0.0.1:${PORT}/global/health" 2>/dev/null || true)"
  else
    out="$(curl -sS -m 8 "http://127.0.0.1:${PORT}/global/health" 2>/dev/null || true)"
  fi
  case "$out" in
    \{*) return 0 ;;
    *) return 1 ;;
  esac
}

BIN="$(find_opencode)" || { echo "ОШИБКА: бинарник opencode не найден" >&2; exit 1; }

# --- если сервер здоров и пароль не менялся — выходим -------------------------
if [ "$PW_CHANGED" -eq 0 ] && [ "$FORCE_RESTART" -eq 0 ] && health_json auth; then
  save_env
  echo "OK: OpenCode уже работает на порту $PORT (JSON /global/health подтверждён)"
  exit 0
fi

# --- запуск ------------------------------------------------------------------
# Останавливаем только процессы сервера (не трогая данные и сессии)
pkill -f "opencode serve" 2>/dev/null || true
pkill -f "opencode web" 2>/dev/null || true
sleep 1

cd "${OPENCODE_PROJECT_DIR:-$PROJECT_DIR_DEFAULT}" 2>/dev/null || cd "$HOME" || true
save_env

echo "Запуск: $BIN serve --hostname $HOST --port $PORT (каталог: $PWD)"
# shellcheck disable=SC2086
setsid nohup env OPENCODE_SERVER_PASSWORD="$OPENCODE_SERVER_PASSWORD" \
  $BIN serve --hostname "$HOST" --port "$PORT" \
  >> "$LOG_FILE" 2>&1 < /dev/null &
sleep 2

OK=0
for _ in $(seq 1 45); do
  if health_json auth; then OK=1; break; fi
  sleep 1
done

if [ "$OK" -eq 1 ]; then
  echo "OK: OpenCode запущен и отвечает JSON на /global/health (порт $PORT)"
  # Контроль включённости Basic auth: без пароля должен быть отказ (401),
  # если сервер поддерживает аутентификацию. Не критично, если нет.
  if health_json noauth; then
    echo "ПРЕДУПРЕЖДЕНИЕ: сервер отвечает и БЕЗ пароля (аутентификация не активна)"
  else
    echo "OK: Basic auth активен (запрос без пароля отклоняется)"
  fi
  exit 0
fi

echo "ОШИБКА: сервер не ответил JSON за 45 с. Последние строки лога ($LOG_FILE):" >&2
tail -n 30 "$LOG_FILE" >&2 || true
exit 1
