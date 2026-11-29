#!/usr/bin/env bash
# =============================================================================
# opencode-model-check.sh MODEL_ID [MODE] — запускается ВНУТРИ Codespace.
#
# Проверяет ОДНУ бесплатную модель Zen в одном режиме:
#   plain   — обычное сообщение без агента;
#   build   — с агентом build (как в режиме разработки);
#   minimal — короткий системный промпт, без агента.
#
# Выводит:
#   - ответ OpenCode (HTTP, время, текст, поле ошибки);
#   - строки лога сервера OpenCode по моделям/ошибкам за время теста (без секретов);
#   - прямой зонд к Zen (chat/completions) тем же ключом: HTTP-код и начало тела ответа.
#
# Код 0 только если: HTTP 200, непустой текст, поля ошибки нет. Иначе 1. Не найдено — 2.
# Платные модели не вызываются: id должен быть бесплатным.
# Секреты не печатаются. Тестовые сессии: заголовок "DIAG model-check".
# =============================================================================
set -uo pipefail

MODEL_ID="${1:?usage: opencode-model-check.sh MODEL_ID [plain|build|minimal]}"
MODE="${2:-plain}"
case "$MODEL_ID" in
  big-pickle|hy4-flash-free|*-free) ;;
  *) echo "ОТКАЗ: $MODEL_ID не выглядит как бесплатная модель (платные не тестируются)"; exit 2 ;;
esac
case "$MODE" in plain|build|minimal) ;; *) echo "ОТКАЗ: неизвестный режим $MODE"; exit 2 ;; esac

PORT="${OPENCODE_PORT:-4096}"
BASE="http://127.0.0.1:$PORT"
ENV_FILE="$HOME/.config/opencode-server.env"
LOG_FILE="${OPENCODE_LOG_FILE:-$HOME/.opencode-serve.log}"
AUTH_FILE="$HOME/.local/share/opencode/auth.json"
PROMPT="Ответь одним коротким предложением: какая столица Франции?"
SYNC_MAX="${SYNC_MAX:-150}"

sanitize() {
  sed -E 's/(sk-|nvapi-|nvm-|Bearer |ghp_|github_pat_)[A-Za-z0-9._~+\/=-]+/\1***/g; s/(password|token|secret|apikey|api_key)[^ ,"]*/\1***/Ig'
}

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090  # путь задаётся во время выполнения
  . "$ENV_FILE"
  set +a
fi

api() {
  printf 'user = "opencode:%s"\n' "${OPENCODE_SERVER_PASSWORD:-}" | curl -sS -K - "$@"
}

# Точный id модели среди провайдеров (без угадывания)
PROV_ID="$(api -m 20 "$BASE/config/providers" 2>/dev/null \
  | jq -r --arg m "$MODEL_ID" '[.providers[]? as $p | $p.models | keys[] | select(. == $m) | $p.id] | .[0] // empty')"
if [ -z "$PROV_ID" ]; then
  echo "NOT_FOUND: модель $MODEL_ID не найдена в /config/providers"
  exit 2
fi
echo "провайдер: $PROV_ID, модель: $MODEL_ID, режим: $MODE, предел ожидания: ${SYNC_MAX} с"

SID="$(api -m 20 -H 'Content-Type: application/json' -X POST "$BASE/session" \
  -d '{"title":"DIAG model-check"}' | jq -r '.id // empty')"
if [ -z "$SID" ]; then
  echo "RESULT $MODEL_ID/$MODE=SESSION_FAILED"
  exit 1
fi

# Тело запроса по режиму (поля из SDK 1.19.6: agent, system, tools)
case "$MODE" in
  plain)   EXTRA='{}' ;;
  build)   EXTRA='{"agent":"build"}' ;;
  minimal) EXTRA='{"system":"Отвечай кратко, одним предложением."}' ;;
esac
BODY="$(jq -nc --arg p "$PROV_ID" --arg m "$MODEL_ID" --arg t "$PROMPT" --argjson x "$EXTRA" \
  '{model:{providerID:$p, modelID:$m}, parts:[{type:"text", text:$t}]} + $x')"

LOG_MARK="$(wc -c < "$LOG_FILE" 2>/dev/null || echo 0)"
START="$(date +%s)"
OUT="$(api -m "$SYNC_MAX" -w '\n%{http_code}' -H 'Content-Type: application/json' -X POST \
  "$BASE/session/$SID/message" -d "$BODY" 2>&1)"
CODE="${OUT##*$'\n'}"
JSON="${OUT%$'\n'*}"
EL=$(( $(date +%s) - START ))

TEXT="$(echo "$JSON" | jq -r '[.parts[]? | select(.type=="text") | .text] | join(" ")' 2>/dev/null)"
ERR="$(echo "$JSON" | jq -c '.info.error // null' 2>/dev/null)"

echo "HTTP $CODE за ${EL} с, сессия $SID"
echo "текст (${#TEXT} симв.): $(echo "$TEXT" | head -c 300)"
echo "ошибка: ${ERR:-null}" | sanitize | head -c 400
echo

# Состояние сессии на сервере (сообщения и их статус)
echo "--- сессия на сервере:"
api -m 20 "$BASE/session/$SID/message" 2>/dev/null \
  | jq -r '.[] | "\(.info.role) завершено=\(.info.time.completed // "нет") ошибка=\((.info.error // null) | tostring | .[0:160]) текст=\([.parts[]? | select(.type=="text") | .text] | join("") | length)"' \
  2>/dev/null | sanitize | head -n 6

# Строки лога сервера, появившиеся за время теста (ошибки, повторы, лимиты)
echo "--- лог сервера за время теста (ошибки/повторы/лимиты):"
if [ -f "$LOG_FILE" ]; then
  tail -c +"$((LOG_MARK + 1))" "$LOG_FILE" 2>/dev/null \
    | grep -iE 'error|warn|retry|retrying|429|limit|quota|free|timeout|abort|unavailable|overload|forbidden|401|403|5[0-9][0-9]' \
    | sanitize | tail -n 15 | cut -c1-260
  echo "(всего строк нового лога: $(tail -c +"$((LOG_MARK + 1))" "$LOG_FILE" 2>/dev/null | wc -l))"
else
  echo "лог не найден: $LOG_FILE"
fi

# Внутренний лог OpenCode (пишется в каталог log, а не в файл сервера)
echo "--- внутренний лог OpenCode по сессии и модели:"
OC_LOG_DIR="$HOME/.local/share/opencode/log"
LATEST="$(ls -t "$OC_LOG_DIR"/*.log 2>/dev/null | head -n1)"
if [ -n "$LATEST" ]; then
  echo "файл: $(basename "$LATEST"), строк по сессии: $(grep -c -F "$SID" "$LATEST" 2>/dev/null || echo 0)"
  grep -E -F -e "$SID" -e "$MODEL_ID" "$LATEST" 2>/dev/null | sanitize | tail -n 25 | cut -c1-260
else
  echo "логи не найдены в $OC_LOG_DIR"
fi

# Имена полей auth.json (значения не печатаются)
echo "--- поля auth.json (имена провайдеров и полей, без значений):"
jq -r 'to_entries[] | "\(.key): \(.value | keys | join(","))"' "$AUTH_FILE" 2>/dev/null | head -n 20 || echo "auth.json не читается"

# Прямой зонд к Zen тем же ключом, минуя сервер OpenCode (ключ не печатается)
echo "--- прямой зонд Zen (chat/completions, без сервера OpenCode):"
ZKEY="$(jq -r '[.. | objects | (.key? // .apiKey? // .access? // empty) | select(type=="string" and length>0)] | .[0] // empty' "$AUTH_FILE" 2>/dev/null)"
if [ -z "$ZKEY" ]; then
  echo "ключ Zen в auth.json не найден (зонд пропущен)"
else
  ZBODY="$(jq -nc --arg m "$MODEL_ID" --arg t "$PROMPT" '{model:$m, messages:[{role:"user", content:$t}], max_tokens:40}')"
  ZBODY_FILE="$(mktemp)"
  ZCODE="$(printf 'header = "Authorization: Bearer %s"\nheader = "Content-Type: application/json"\n' "$ZKEY" \
    | curl -sS -m 60 -K - -X POST https://opencode.ai/zen/v1/chat/completions -d "$ZBODY" \
      -o "$ZBODY_FILE" -w '%{http_code} за %{time_total} с' 2>&1 || echo "сбой соединения")"
  echo "HTTP $ZCODE"
  head -c 400 "$ZBODY_FILE" | sanitize
  rm -f "$ZBODY_FILE"
  echo
fi

if [ "$CODE" = "200" ] && [ -n "$TEXT" ] && { [ "$ERR" = "null" ] || [ -z "$ERR" ]; }; then
  echo "RESULT $MODEL_ID/$MODE=OK"
  exit 0
fi
if [ "$CODE" = "000" ]; then
  echo "RESULT $MODEL_ID/$MODE=NO_RESPONSE_${EL}s"
elif [ -n "$ERR" ] && [ "$ERR" != "null" ]; then
  echo "RESULT $MODEL_ID/$MODE=MODEL_ERROR"
elif [ -z "$TEXT" ]; then
  echo "RESULT $MODEL_ID/$MODE=EMPTY_TEXT_HTTP_$CODE"
else
  echo "RESULT $MODEL_ID/$MODE=HTTP_$CODE"
fi
exit 1
