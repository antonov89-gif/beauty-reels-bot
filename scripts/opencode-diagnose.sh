#!/usr/bin/env bash
# =============================================================================
# opencode-diagnose.sh — диагностика ВНУТРИ Codespace (только чтение и тестовые запросы).
#
# Не изменяет OpenCode, сессии, модели, MCP, Skills и настройки.
# Создаёт только тестовые сессии с заголовком "DIAG ..." (их можно удалить вручную).
# Значения ключей, токенов и пароля НЕ печатаются.
#
# Вывод строки DIAG_MODELS=prov|model;prov|model — для внешнего теста.
# =============================================================================
set -uo pipefail

PORT="${OPENCODE_PORT:-4096}"
BASE="http://127.0.0.1:$PORT"
ENV_FILE="$HOME/.config/opencode-server.env"
LOG_FILE="$HOME/.opencode-serve.log"
CONF_DIR="$HOME/.config/opencode"
DATA_DIR="$HOME/.local/share/opencode"
PROMPT="Ответь одним коротким предложением: какая столица Франции?"

hr() { echo; echo "===== $* ====="; }

# Скрыть возможные ключи в выводе
redact() {
  sed -E 's/(sk-|nvapi-|nvm-|Bearer |ghp_|github_pat_)[A-Za-z0-9._~+/=-]+/\1***/g' \
    | sed -E 's/((api[_-]?key|apikey|token|secret|password|authorization)[^ :=]*[=: ]+)[^ ,"}]+/\1***/Ig'
}

# Запрос к локальному API с паролем через stdin (пароль не попадает в аргументы)
api() {
  printf 'user = "opencode:%s"\n' "${OPENCODE_SERVER_PASSWORD:-}" | curl -sS -K - "$@"
}

# shellcheck disable=SC1090  # путь к env-файлу задаётся во время выполнения
if [ -f "$ENV_FILE" ]; then set -a; . "$ENV_FILE"; set +a; fi

hr "1. Версии и процессы"
if command -v opencode >/dev/null 2>&1; then
  echo "opencode: $(command -v opencode), версия: $(opencode --version 2>/dev/null || echo н/д)"
else
  echo "opencode: НЕ НАЙДЕН в PATH"
fi
command -v jq >/dev/null 2>&1 && echo "jq: $(jq --version)" || { echo "ОШИБКА: jq не установлен"; exit 1; }
pgrep -af "opencode serve" | redact || echo "процесс 'opencode serve' не найден"

hr "2. Здоровье локального сервера"
api -m 10 -w '\nHTTP %{http_code}\n' "$BASE/global/health" | redact

hr "3. Лог сервера: ошибки и предупреждения (последние строки)"
if [ -f "$LOG_FILE" ]; then
  echo "размер лога: $(wc -c < "$LOG_FILE") байт"
  tail -n 2000 "$LOG_FILE" | redact \
    | grep -iE "error|warn|unauthori|forbidden|401|403|429|rate|quota|timeout|timed out|fail|ECONN|ENOTFOUND|ETIMEDOUT|overload|invalid|denied|retry|retrying|free.?tier|limit|cooldown|abort|network|session.error|unknownerror" \
    | tail -n 60 || echo "(совпадений нет)"
  hr "3b. Последние 30 строк лога (без фильтра)"
  tail -n 30 "$LOG_FILE" | redact
else
  echo "лог не найден: $LOG_FILE"
fi

hr "4. Конфигурация (без строк с ключами и токенами)"
for f in "$CONF_DIR"/*.json "$CONF_DIR"/*.jsonc; do
  [ -f "$f" ] || continue
  echo "--- $f (значения секретных полей заменены на ***)"
  sed -E 's/("(apiKey|api_key|key|token|secret|password|authorization|access|refresh|accessToken|clientSecret)"[[:space:]]*:[[:space:]]*")[^"]*"/\1***"/Ig' "$f" \
    | redact | head -n 300
done

hr "5. Сохранённая авторизация провайдеров (только имена и длины, без значений)"
if [ -f "$DATA_DIR/auth.json" ]; then
  jq -r 'to_entries[] | "\(.key): type=\(.value.type // "?") длина_ключа=\((.value.key // .value.apiKey // .value.access // "") | length) expires=\(.value.expires // "-")"' \
    "$DATA_DIR/auth.json" 2>/dev/null || echo "auth.json не читается как JSON"
else
  echo "auth.json не найден: $DATA_DIR/auth.json"
fi

hr "6. Провайдеры и модели по локальному API"
PROVS="$(api -m 20 "$BASE/config/providers" 2>/dev/null || true)"
if ! echo "$PROVS" | jq -e '.providers' >/dev/null 2>&1; then
  echo "ОШИБКА: /config/providers не вернул список провайдеров"
  echo "$PROVS" | head -c 300; echo
else
  echo "$PROVS" | jq -r '.providers[] | "провайдер \(.id) (\(.name)), источник=\(.source), моделей=\(.models | length)"'
  echo "default: $(echo "$PROVS" | jq -c '.default')"
  echo "--- модели (провайдер/модель):"
  echo "$PROVS" | jq -r '.providers[] as $p | $p.models | keys[] | "\($p.id)/\(.)"' | head -n 300
fi

hr "7. Достижимость базовых адресов провайдеров (без авторизации)"
URLS="$(grep -ohE '"baseURL"[[:space:]]*:[[:space:]]*"[^"]+"' "$CONF_DIR"/* 2>/dev/null \
  | sed -E 's/.*"(https?:[^"]+)"/\1/' | sort -u)"
URLS="$URLS
https://api.deepseek.com
https://integrate.api.nvidia.com/v1
https://openrouter.ai/api/v1"
echo "$URLS" | sort -u | while read -r u; do
  [ -n "$u" ] || continue
  host="$(echo "$u" | sed -E 's#https?://([^/:]+).*#\1#')"
  dns="$(getent hosts "$host" | head -n1 | awk '{print $1}')"
  code="$(curl -sS -o /dev/null -m 15 -w '%{http_code} за %{time_total}с' "$u" 2>&1 | tail -n1)"
  echo "$u | DNS=${dns:-НЕТ} | HTTP $code"
done

hr "8. Поочерёдный тест моделей: синхронный запрос, полный текст ответа"
# Целевые модели. Каждая тестируется отдельно, с собственной сессией.
# DeepSeek V4.1 Flash Free (бесплатная, лимитированная) и платная версия для сравнения,
# Nemotron 3.5 Lightning Free (работает — эталон), GPT 6.2 Sol и GPT 6.2 Astra
# (ищутся у любого провайдера, через который уже настроена авторизация OpenAI).
TARGET_RE='deepseek-v4\.1-flash|nemotron-3\.5-lightning|gpt-6\.2-(sol|astra)'
SYNC_MAX="${SYNC_MAX:-150}"
CANDIDATES=""
if echo "$PROVS" | jq -e '.providers' >/dev/null 2>&1; then
  CANDIDATES="$(echo "$PROVS" | jq -r --arg re "$TARGET_RE" '.providers[] as $p | $p.models | keys[]
      | select(test($re; "i")) | "\($p.id)|\(.)"' | head -n 12)"
fi
if [ -z "$CANDIDATES" ]; then
  echo "Целевые модели не найдены в /config/providers. Смотрите список моделей в разделе 6."
else
  echo "DIAG_MODELS=$(echo "$CANDIDATES" | paste -sd';' -)"
fi

RESULTS=""
while IFS='|' read -r prov model; do
  [ -n "${prov:-}" ] || continue
  echo
  echo "--- модель $prov/$model"
  sid="$(api -m 20 -H 'Content-Type: application/json' -X POST "$BASE/session" \
        -d "{\"title\":\"DIAG sync $model\"}" | jq -r '.id // empty')"
  if [ -z "$sid" ]; then
    echo "ОШИБКА: не удалось создать тестовую сессию"
    RESULTS="$RESULTS\nMODEL_RESULT $prov/$model=SESSION_FAILED"
    continue
  fi
  body="$(jq -nc --arg p "$prov" --arg m "$model" --arg t "$PROMPT" \
        '{model:{providerID:$p, modelID:$m}, parts:[{type:"text", text:$t}]}')"
  start="$(date +%s)"
  out="$(api -m "$SYNC_MAX" -w '\n%{http_code}' -H 'Content-Type: application/json' -X POST \
        "$BASE/session/$sid/message" -d "$body" 2>&1)"
  code="${out##*$'\n'}"
  json="${out%$'\n'*}"
  el=$(( $(date +%s) - start ))
  text="$(echo "$json" | jq -r '[.parts[]? | select(.type=="text") | .text] | join(" ")' 2>/dev/null)"
  err="$(echo "$json" | jq -c '.info.error // null' 2>/dev/null)"
  echo "HTTP $code за ${el} с, сессия $sid"
  echo "текст (${#text} симв.): $(echo "$text" | head -c 300)"
  echo "ошибка в ответе: ${err:-нет}" | redact
  echo "--- состояние сессии через API:"
  api -m 20 "$BASE/session/$sid/message" 2>/dev/null \
    | jq -r '.[] | "\(.info.role) завершено=\(.info.time.completed // "нет") ошибка=\((.info.error // null) | tostring | .[0:200]) текст=\([.parts[]? | select(.type=="text") | .text] | join("") | length)"' \
    2>/dev/null | redact
  if [ -n "$text" ] && [ "$err" = "null" ] && [ "$code" = "200" ]; then status="OK"
  elif [ "$code" = "000" ]; then status="TIMEOUT_${SYNC_MAX}s"
  elif [ "$err" != "null" ] && [ -n "$err" ]; then status="MODEL_ERROR"
  elif [ -z "$text" ]; then status="EMPTY_TEXT_HTTP_$code"
  else status="HTTP_$code"; fi
  RESULTS="$RESULTS\nMODEL_RESULT $prov/$model=$status (за ${el} с)"
done <<< "$CANDIDATES"

hr "ИТОГ ПО МОДЕЛЯМ (синхронно, по одной модели)"
printf '%b\n' "$RESULTS" | sed '/^$/d'

hr "Диагностика локальной части завершена"
