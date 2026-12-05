#!/usr/bin/env bash
# =============================================================================
# opencode-diagnose-external.sh — внешний тест через публичный HTTPS-адрес (туннель GitHub).
#
# Использование: opencode-diagnose-external.sh BASE_URL
# Переменные: OPENCODE_SERVER_PASSWORD (секрет, через stdin curl, не печатается),
#             DIAG_MODELS=prov|model;prov|model (из opencode-diagnose.sh)
#
# Критерий успеха: в ответе ВНЕШНЕГО API есть непустой текст ассистента,
# завершённое сообщение и без поля ошибки. HTTP 200 сам по себе — не успех.
# Код возврата: 0 — хотя бы одна модель дала текст через внешний API; иначе 1.
# =============================================================================
set -uo pipefail

BASE="${1:?usage: opencode-diagnose-external.sh BASE_URL}"
BASE="${BASE%/}"
PROMPT="Ответь одним коротким предложением: какая столица Франции?"
WAIT_MAX="${WAIT_MAX:-180}"
PASS_COUNT=0
SUMMARY=""

hr() { echo; echo "===== $* ====="; }

api() {
  printf 'user = "opencode:%s"\n' "${OPENCODE_SERVER_PASSWORD:-}" | curl -sS -K - "$@"
}

hr "1. Внешний health"
api -m 20 -o /dev/null -w 'с паролем: HTTP %{http_code}\n' "$BASE/global/health" || echo "сбой соединения с паролем"
curl -sS -m 20 -o /dev/null -w 'без пароля: HTTP %{http_code} (ожидаем 401)\n' "$BASE/global/health" || echo "сбой соединения без пароля"

if [ -z "${DIAG_MODELS:-}" ]; then
  echo "DIAG_MODELS пуст — модели Nemotron/DeepSeek не найдены. Тест генерации не выполнен."
  exit 1
fi

IFS=';' read -ra MODELS <<< "$DIAG_MODELS"
i=0
for pair in "${MODELS[@]}"; do
  i=$((i + 1))
  prov="${pair%%|*}"
  model="${pair#*|}"
  hr "2.$i Модель $prov/$model: асинхронный запрос + поток SSE + опрос"

  sid="$(api -m 20 -H 'Content-Type: application/json' -X POST "$BASE/session" \
        -d '{"title":"DIAG external"}' | jq -r '.id // empty')"
  if [ -z "$sid" ]; then echo "ОШИБКА: сессия не создана через внешний API"; continue; fi
  echo "сессия: $sid"

  EVENTS="$(mktemp)"
  # Поток событий SSE через туннель; пароль через stdin
  ( printf 'user = "opencode:%s"\n' "${OPENCODE_SERVER_PASSWORD:-}" \
      | curl -sS -N -m $((WAIT_MAX + 30)) -K - "$BASE/event" > "$EVENTS" 2>&1 ) &
  SSE_PID=$!
  sleep 3

  body="$(jq -nc --arg p "$prov" --arg m "$model" --arg t "$PROMPT" \
        '{model:{providerID:$p, modelID:$m}, parts:[{type:"text", text:$t}]}')"
  code="$(api -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -X POST \
        "$BASE/session/$sid/prompt_async" -d "$body" || echo err)"
  echo "prompt_async: HTTP $code"

  start="$(date +%s)"
  result="ТАЙМАУТ"
  last=""
  while [ $(( $(date +%s) - start )) -lt "$WAIT_MAX" ]; do
    sleep 5
    msgs="$(api -m 20 "$BASE/session/$sid/message" 2>/dev/null || true)"
    # Ключи JSON ASCII-only: jq 1.6/1.7 не принимает кириллические идентификаторы без кавычек.
    cur="$(echo "$msgs" | jq -c '[.[] | select(.info.role=="assistant")] | last
          | if . == null then "нет ответа" else
            {completed: (.info.time.completed != null),
             error: (.info.error // null),
             text: ([.parts[]? | select(.type=="text") | .text] | join("") | .[0:300])} end' 2>/dev/null)"
    [ -n "$cur" ] || cur="не удалось разобрать ответ"
    if [ "$cur" != "$last" ]; then
      echo "  t=$(( $(date +%s) - start ))с: $cur"
      last="$cur"
    fi
    done_flag="$(echo "$cur" | jq -r 'if type=="object" then ((.completed and (.error == null) and ((.text|length)>0)) or (.error != null)) else false end' 2>/dev/null)"
    if [ "$done_flag" = "true" ]; then
      if echo "$cur" | jq -e '.error == null and ((.text|length)>0)' >/dev/null 2>&1; then
        result="УСПЕХ"
      else
        result="ОШИБКА МОДЕЛИ"
      fi
      break
    fi
  done
  echo "итог поллинга: $result за $(( $(date +%s) - start )) с"

  kill "$SSE_PID" 2>/dev/null || true
  wait "$SSE_PID" 2>/dev/null || true
  echo "--- SSE через туннель: событий всего=$(grep -c '^data:' "$EVENTS" 2>/dev/null || echo 0)"
  grep '^data:' "$EVENTS" 2>/dev/null | sed 's/^data: *//' | jq -r '.type // "без типа"' 2>/dev/null \
    | sort | uniq -c | sed 's/^/  /' || true
  grep -iE 'session\.error|"error"' "$EVENTS" 2>/dev/null | head -n 3 | cut -c1-300 | sed 's/^/  ошибка в SSE: /' || true
  if [ "$(grep -c '^data:' "$EVENTS" 2>/dev/null || echo 0)" -eq 0 ]; then
    echo "  SSE-события не получены. Первые строки ответа потока:"
    head -c 400 "$EVENTS" | sed 's/^/  /'; echo
  fi
  rm -f "$EVENTS"

  hr "2.$i.b Модель $prov/$model: синхронный запрос через туннель"
  start="$(date +%s)"
  out="$(api -m 150 -w '\n%{http_code}' -H 'Content-Type: application/json' -X POST \
        "$BASE/session/$sid/message" -d "$body" 2>&1 || echo "\nerr")"
  scode="${out##*$'\n'}"
  sjson="${out%$'\n'*}"
  echo "HTTP $scode за $(( $(date +%s) - start )) с"
  echo "текст: $(echo "$sjson" | jq -r '[.parts[]? | select(.type=="text") | .text] | join(" ") | .[0:300]' 2>/dev/null)"
  echo "ошибка: $(echo "$sjson" | jq -c '.info.error // "нет"' 2>/dev/null)"

  SUMMARY="$SUMMARY\nEXTERNAL_RESULT $prov/$model=${result:-НЕТ} sync=${scode:-?} async=$result"
  if [ "$result" = "УСПЕХ" ] && [ "$scode" = "200" ] && [ -n "$(echo "$sjson" | jq -r '[.parts[]?|select(.type=="text")|.text]|join("")' 2>/dev/null)" ]; then
    PASS_COUNT=$((PASS_COUNT + 1))
  fi
done

hr "Итог внешнего теста (по каждой модели отдельно)"
printf '%b\n' "$SUMMARY" | sed '/^$/d'

if [ "$PASS_COUNT" -gt 0 ]; then
  echo "РЕЗУЛЬТАТ: полноценный текстовый ответ получен через внешний API для $PASS_COUNT из ${#MODELS[@]} моделей."
  exit 0
fi
echo "РЕЗУЛЬТАТ: ни одна модель не дала текстовый ответ через внешний API."
exit 1
