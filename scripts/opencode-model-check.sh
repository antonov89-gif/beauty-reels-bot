#!/usr/bin/env bash
# =============================================================================
# opencode-model-check.sh MODEL_ID — запускается ВНУТРИ Codespace.
#
# Проверяет ОДНУ бесплатную модель Zen: создаёт отдельную тестовую сессию,
# отправляет короткий вопрос синхронным запросом и сверяет ответ.
#
# Код возврата 0 только если: HTTP 200, есть непустой текст ответа,
# поля ошибки нет. Иначе 1 (с причиной). Модель не найдена — 2.
# Платные модели не вызываются: MODEL_ID должен точно совпадать с бесплатным id.
# Пароль не печатается. Тестовые сессии с заголовком "DIAG model-check".
# =============================================================================
set -uo pipefail

MODEL_ID="${1:?usage: opencode-model-check.sh MODEL_ID}"
case "$MODEL_ID" in
  big-pickle|hy4-flash-free|*-free) ;;
  *) echo "ОТКАЗ: $MODEL_ID не выглядит как бесплатная модель (платные не тестируются)"; exit 2 ;;
esac

PORT="${OPENCODE_PORT:-4096}"
BASE="http://127.0.0.1:$PORT"
ENV_FILE="$HOME/.config/opencode-server.env"
PROMPT="Ответь одним коротким предложением: какая столица Франции?"
SYNC_MAX="${SYNC_MAX:-150}"

if [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090  # путь к env-файлу задаётся во время выполнения
  set -a
  # shellcheck disable=SC1090  # путь задаётся во время выполнения
  . "$ENV_FILE"
  set +a
fi

api() {
  printf 'user = "opencode:%s"\n' "${OPENCODE_SERVER_PASSWORD:-}" | curl -sS -K - "$@"
}

# Поиск точного id модели среди провайдеров (без угадывания провайдера)
PROV_ID="$(api -m 20 "$BASE/config/providers" 2>/dev/null \
  | jq -r --arg m "$MODEL_ID" '[.providers[]? as $p | $p.models | keys[] | select(. == $m) | $p.id] | .[0] // empty')"
if [ -z "$PROV_ID" ]; then
  echo "NOT_FOUND: модель $MODEL_ID не найдена в /config/providers"
  exit 2
fi
echo "провайдер: $PROV_ID, модель: $MODEL_ID"

SID="$(api -m 20 -H 'Content-Type: application/json' -X POST "$BASE/session" \
  -d '{"title":"DIAG model-check"}' | jq -r '.id // empty')"
if [ -z "$SID" ]; then
  echo "FAIL: сессия не создана"
  exit 1
fi

BODY="$(jq -nc --arg p "$PROV_ID" --arg m "$MODEL_ID" --arg t "$PROMPT" \
  '{model:{providerID:$p, modelID:$m}, parts:[{type:"text", text:$t}]}')"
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
echo "ошибка: ${ERR:-null}" | sed -E 's/(sk-|nvapi-|Bearer )[A-Za-z0-9._~+\/=-]+/\1***/g' | head -c 400
echo

if [ "$CODE" = "200" ] && [ -n "$TEXT" ] && { [ "$ERR" = "null" ] || [ -z "$ERR" ]; }; then
  echo "RESULT $MODEL_ID=OK"
  exit 0
fi
if [ "$CODE" = "000" ]; then
  echo "RESULT $MODEL_ID=TIMEOUT_${SYNC_MAX}s"
elif [ -n "$ERR" ] && [ "$ERR" != "null" ]; then
  echo "RESULT $MODEL_ID=MODEL_ERROR"
elif [ -z "$TEXT" ]; then
  echo "RESULT $MODEL_ID=EMPTY_TEXT_HTTP_$CODE"
else
  echo "RESULT $MODEL_ID=HTTP_$CODE"
fi
exit 1
