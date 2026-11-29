#!/usr/bin/env bash
# =============================================================================
# opencode-tune-free.sh — запускается ВНУТРИ Codespace.
#
# Ставит предел ожидания между частями потока для провайдера opencode (Zen),
# чтобы зависший запрос к бесплатной модели завершался ошибкой в интерфейсе,
# а не висел бесконечно.
#
# Что меняется: только ключ provider.opencode.options.chunkTimeout, и только
# если его нет в конфиге. Остальные ключи, сессии, модели, MCP, Skills,
# плагины и auth.json не трогаются.
#
# Безопасность:
#   - перед изменением делается резервная копия конфига;
#   - если конфиг не является чистым JSON (например, .jsonc с комментариями),
#     скрипт ничего не меняет и завершается с кодом 3;
#   - после перезапуска проверяются: health с паролем и число моделей провайдера
#     opencode. Если что-то не так — конфиг возвращается из копии, сервер
#     перезапускается, код возврата 4.
#
# Пароль не печатается. Код возврата: 0 — применено; 3 — конфиг не изменён;
# 4 — откат выполнен; 5 — откат не удался (сервер нужно поднять через ensure-running).
# =============================================================================
set -uo pipefail

CONF_DIR="$HOME/.config/opencode"
CONF="$CONF_DIR/opencode.json"
ENV_FILE="$HOME/.config/opencode-server.env"
PORT="${OPENCODE_PORT:-4096}"
BASE="http://127.0.0.1:$PORT"
CHUNK_TIMEOUT_MS="${CHUNK_TIMEOUT_MS:-90000}"
GUARDIAN="${GUARDIAN:-$(dirname "$0")/opencode-guardian.sh}"

log() { echo "[tune] $*"; }

if [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090  # путь к env-файлу задаётся во время выполнения
  set -a
  # shellcheck disable=SC1090  # путь задаётся во время выполнения
  . "$ENV_FILE"
  set +a
fi

api_json() {
  printf 'user = "opencode:%s"\n' "${OPENCODE_SERVER_PASSWORD:-}" \
    | curl -sS -m 15 -K - "$BASE$1" 2>/dev/null || true
}

opencode_model_count() {
  # Всегда число: при недоступном сервере или пустом ответе — 0
  local n
  n="$(api_json /config/providers | jq -r '[.providers[]? | select(.id=="opencode") | .models | length] | (.[0] // 0)' 2>/dev/null)"
  case "$n" in
    ''|*[!0-9]*) echo 0 ;;
    *) echo "$n" ;;
  esac
}

healthy() {
  local out
  out="$(api_json /global/health)"
  echo "$out" | jq -e '.healthy == true' >/dev/null 2>&1
}

restart_server() {
  bash "$GUARDIAN" --force-restart >/tmp/oc-tune-restart.$$ 2>&1
  local rc=$?
  tail -n 3 /tmp/oc-tune-restart.$$ | sed 's/^/[guardian] /'
  rm -f /tmp/oc-tune-restart.$$
  return $rc
}

# 1. Конфиг должен быть чистым JSON
if [ ! -f "$CONF" ]; then
  if [ -f "$CONF_DIR/opencode.jsonc" ]; then
    log "конфиг в формате .jsonc — автоматическое изменение пропущено (код 3)"
  else
    log "файл конфига не найден: $CONF (код 3)"
  fi
  exit 3
fi
if ! jq -e 'type=="object"' "$CONF" >/dev/null 2>&1; then
  log "конфиг $CONF не читается как чистый JSON (комментарии?) — ничего не изменено (код 3)"
  exit 3
fi

# 2. Уже задано — ничего не делаем
CURRENT="$(jq -r '.provider.opencode.options.chunkTimeout // empty' "$CONF")"
if [ -n "$CURRENT" ]; then
  log "chunkTimeout уже задан ($CURRENT мс) — изменений нет"
  exit 0
fi

# 3. Резервная копия и базовые показатели
TS="$(date +%Y%m%d-%H%M%S)"
BACKUP="$CONF.bak-$TS"
cp -p "$CONF" "$BACKUP"
log "резервная копия: $BACKUP"
COUNT_BEFORE="$(opencode_model_count)"
log "моделей провайдера opencode до изменения: $COUNT_BEFORE"

# 4. Слияние без удаления существующих ключей
TMP="$(mktemp "$CONF_DIR/opencode.json.XXXXXX")"
jq --argjson t "$CHUNK_TIMEOUT_MS" '
  .provider = (.provider // {})
  | .provider.opencode = (.provider.opencode // {})
  | .provider.opencode.options = (.provider.opencode.options // {})
  | .provider.opencode.options.chunkTimeout = $t' "$CONF" > "$TMP" \
  && jq -e 'type=="object"' "$TMP" >/dev/null 2>&1 \
  || { rm -f "$TMP"; log "не удалось сформировать конфиг (код 3)"; exit 3; }
chmod --reference="$CONF" "$TMP" 2>/dev/null || chmod 600 "$TMP"
mv -f "$TMP" "$CONF"
log "chunkTimeout=$CHUNK_TIMEOUT_MS мс записан в provider.opencode.options"

# 5. Перезапуск и проверка
restart_server
if healthy && [ "$(opencode_model_count)" -gt 0 ] && [ "$(opencode_model_count)" -ge "$COUNT_BEFORE" ]; then
  log "проверка пройдена: health с паролем OK, моделей $(opencode_model_count)"
  exit 0
fi

log "проверка не пройдена — откат из $BACKUP"
cp -p "$BACKUP" "$CONF"
restart_server
if healthy && [ "$(opencode_model_count)" -gt 0 ]; then
  log "откат выполнен, сервер отвечает (код 4)"
  exit 4
fi
log "ОШИБКА: после отката сервер не отвечает — поднимите через ensure-running (код 5)"
exit 5
