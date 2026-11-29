#!/usr/bin/env bash
# =============================================================================
# opencode-tune-free.sh — запускается ВНУТРИ Codespace.
#
# Задаёт предел ожидания между частями потока для провайдера opencode (Zen):
#   provider.opencode.options.chunkTimeout = 90000 мс
# чтобы зависший запрос завершался ошибкой в интерфейсе, а не висел бесконечно.
#
# Как меняется конфиг:
#   - opencode.json (чистый JSON): ключ добавляется слиянием, остальное не трогается;
#   - opencode.jsonc (с комментариями): строка вставляется сразу после корневой "{",
#     весь файл и комментарии сохраняются. Если в файле уже есть ключ "provider",
#     изменение НЕ делается (код 3) — его нужно добавить вручную.
#
# Безопасность: резервная копия до изменения; после перезапуска проверяются health
# с паролем и число моделей провайдера opencode. При ошибке — откат из копии и
# повторный перезапуск (код 4). Если откат не удался — код 5.
# Пароль не печатается. Код 0 — применено (или уже задано).
# =============================================================================
set -uo pipefail

CONF_DIR="$HOME/.config/opencode"
ENV_FILE="$HOME/.config/opencode-server.env"
PORT="${OPENCODE_PORT:-4096}"
BASE="http://127.0.0.1:$PORT"
CHUNK_TIMEOUT_MS="${CHUNK_TIMEOUT_MS:-90000}"
GUARDIAN="${GUARDIAN:-$(dirname "$0")/opencode-guardian.sh}"

log() { echo "[tune] $*"; }

if [ -f "$ENV_FILE" ]; then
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
  local n
  n="$(api_json /config/providers | jq -r '[.providers[]? | select(.id=="opencode") | .models | length] | (.[0] // 0)' 2>/dev/null)"
  case "$n" in
    ''|*[!0-9]*) echo 0 ;;
    *) echo "$n" ;;
  esac
}

healthy() {
  api_json /global/health | jq -e '.healthy == true' >/dev/null 2>&1
}

restart_server() {
  local out
  out="$(bash "$GUARDIAN" --force-restart 2>&1)"
  local rc=$?
  echo "$out" | tail -n 2 | sed 's/^/[guardian] /'
  return $rc
}

# Режим отката: --revert восстанавливает конфиг из последней резервной копии
if [ "${1:-}" = "--revert" ]; then
  BAK="$(ls -t "$CONF_DIR"/opencode.json.bak-* "$CONF_DIR"/opencode.jsonc.bak-* 2>/dev/null | head -n1)"
  if [ -z "$BAK" ]; then
    log "резервная копия не найдена (код 3)"
    exit 3
  fi
  TARGET="${BAK%.bak-*}"
  cp -p "$BAK" "$TARGET"
  log "восстановлено: $TARGET из $BAK"
  restart_server
  if healthy && [ "$(opencode_model_count)" -gt 0 ]; then
    log "откат конфига выполнен, сервер отвечает, моделей $(opencode_model_count) (код 0)"
    exit 0
  fi
  log "ОШИБКА: после отката сервер не отвечает (код 5)"
  exit 5
fi

# Выбор файла конфига
if [ -f "$CONF_DIR/opencode.json" ]; then
  CONF="$CONF_DIR/opencode.json"; KIND=json
elif [ -f "$CONF_DIR/opencode.jsonc" ]; then
  CONF="$CONF_DIR/opencode.jsonc"; KIND=jsonc
else
  log "конфиг opencode.json / opencode.jsonc не найден (код 3)"
  exit 3
fi
log "файл конфига: $CONF (формат: $KIND)"

# Уже задано — выходим
if [ "$KIND" = json ]; then
  CURRENT="$(jq -r '.provider.opencode.options.chunkTimeout // empty' "$CONF" 2>/dev/null)"
else
  CURRENT=""
  if grep -q 'chunkTimeout' "$CONF"; then CURRENT="yes"; fi
fi
if [ -n "$CURRENT" ]; then
  log "chunkTimeout уже задан в конфиге — изменений нет"
  exit 0
fi

# Готовим новое содержимое во временном файле
TMP="$(mktemp "$CONF_DIR/.tune.XXXXXX")"
if [ "$KIND" = json ]; then
  if ! jq -e 'type=="object"' "$CONF" >/dev/null 2>&1; then
    rm -f "$TMP"; log "конфиг не читается как JSON (код 3)"; exit 3
  fi
  jq --argjson t "$CHUNK_TIMEOUT_MS" '
    .provider = (.provider // {})
    | .provider.opencode = (.provider.opencode // {})
    | .provider.opencode.options = (.provider.opencode.options // {})
    | .provider.opencode.options.chunkTimeout = $t' "$CONF" > "$TMP" \
    && jq -e 'type=="object"' "$TMP" >/dev/null 2>&1 \
    || { rm -f "$TMP"; log "не удалось сформировать конфиг (код 3)"; exit 3; }
else
  if grep -qE '"provider"[[:space:]]*:' "$CONF"; then
    rm -f "$TMP"
    log "в jsonc уже есть ключ provider — автоматическое изменение пропущено, добавьте вручную (код 3)"
    exit 3
  fi
  python3 - "$CONF" "$TMP" "$CHUNK_TIMEOUT_MS" <<'PYEOF' || { rm -f "$TMP"; log "вставка не выполнена (код 3)"; exit 3; }
import json, re, sys
src, dst, t = sys.argv[1], sys.argv[2], int(sys.argv[3])
text = open(src, encoding="utf-8").read()
def strip(s):
    # удаляем // и /* */ комментарии вне строк, и запятые перед } или ]
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c == '"':
            j = i + 1
            while j < n and s[j] != '"':
                j += 2 if s[j] == "\\" else 1
            out.append(s[i:j+1]); i = j + 1
        elif s.startswith("//", i):
            j = s.find("\n", i); i = n if j < 0 else j
        elif s.startswith("/*", i):
            j = s.find("*/", i + 2); i = n if j < 0 else j + 2
        else:
            out.append(c); i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))
# корневая "{": первая фигурная скобка вне комментариев
clean = strip(text)
if not clean.lstrip().startswith("{"):
    sys.exit(2)
json.loads(clean)  # исходный файл должен быть разбираемым
# позиция первой '{' в исходном тексте, не внутри комментария
pos, i, n = None, 0, len(text)
while i < n:
    if text.startswith("//", i):
        j = text.find("\n", i); i = n if j < 0 else j
    elif text.startswith("/*", i):
        j = text.find("*/", i + 2); i = n if j < 0 else j + 2
    elif text[i] == "{":
        pos = i; break
    else:
        i += 1
if pos is None:
    sys.exit(2)
rest = text[pos+1:]
empty = re.match(r"\s*(//[^\n]*\n\s*|/\*.*?\*/\s*)*\}", rest, re.S) is not None
ins = '\n  "provider": { "opencode": { "options": { "chunkTimeout": %d } } }%s' % (t, "" if empty else ",")
new = text[:pos+1] + ins + text[pos+1:]
json.loads(strip(new))  # результат тоже должен разбираться
open(dst, "w", encoding="utf-8").write(new)
PYEOF
fi
chmod --reference="$CONF" "$TMP" 2>/dev/null || chmod 600 "$TMP"

# Резервная копия и показатели до изменения
TS="$(date +%Y%m%d-%H%M%S)"
BACKUP="$CONF.bak-$TS"
cp -p "$CONF" "$BACKUP"
log "резервная копия: $BACKUP"
COUNT_BEFORE="$(opencode_model_count)"
log "моделей провайдера opencode до изменения: $COUNT_BEFORE"

mv -f "$TMP" "$CONF"
log "chunkTimeout=$CHUNK_TIMEOUT_MS мс записан в provider.opencode.options"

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
