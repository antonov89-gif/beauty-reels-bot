#!/usr/bin/env bash
# =============================================================================
# close-port.sh — закрыть 4097 и ПОДТВЕРДИТЬ это. Используется шагами откат/stop.
#
# Правило: ошибка чтения GitHub API не считается успехом. Если подтвердить закрытие
# не удалось, скрипт завершается с ненулевым кодом (job должен упасть, а не «сделать вид»).
#
# Использование: close-port.sh [PORT]
# Коды: 0 — подтверждённо закрыто, 1 — порт остался открытым, 2 — не удалось прочитать API.
# =============================================================================
set -uo pipefail

PORT="${1:-${PORT:-4097}}"
CS="${CODESPACE_NAME:?CODESPACE_NAME не задан}"
GH="${GH_BIN:-gh}"
ATTEMPTS="${ATTEMPTS:-12}"
POLL="${POLL_DELAY:-5}"

log() { echo "[$(date -u +%H:%M:%S)] $*" >&2; }

read_visibility() {
  local out
  out="$("$GH" codespace ports -c "$CS" --json sourcePort,visibility 2>/dev/null)" || return 2
  printf '%s' "$out" | jq -e -s 'length==1 and (.[0]|type)=="array"' >/dev/null 2>&1 || return 2
  printf '%s' "$out" | jq -r --argjson p "$PORT" '.[] | select(.sourcePort==$p) | .visibility' 2>/dev/null | head -n1
}

api_ok=0
"$GH" codespace ports visibility "$PORT:private" -c "$CS" >/dev/null 2>&1 || log "команда set-private вернула ошибку (проверяю состояние)"

for i in $(seq 1 "$ATTEMPTS"); do
  vis="$(read_visibility)"; rc=$?
  if [ "$rc" = "0" ]; then
    api_ok=1
    case "$vis" in
      ""|private)
        log "OK: порт $PORT подтверждённо private/отсутствует"
        exit 0
        ;;
      *)
        log "порт $PORT всё ещё '$vis' (попытка $i из $ATTEMPTS)"
        ;;
    esac
  else
    log "не удалось прочитать состояние портов (попытка $i из $ATTEMPTS)"
  fi
  sleep "$POLL"
done

if [ "$api_ok" = "1" ]; then
  log "ОШИБКА: порт $PORT остался открытым после $ATTEMPTS попыток"
  exit 1
fi
log "ОШИБКА: GitHub API недоступен — закрытие порта $PORT НЕ подтверждено"
exit 2
