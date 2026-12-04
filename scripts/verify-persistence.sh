#!/usr/bin/env bash
# =============================================================================
# verify-persistence.sh — доказать, что шлюз пережил закрытие SSH-сессии.
#
# Проверяется не только «порт отвечает», но и СОВПАДЕНИЕ PID: если процесс
# перезапустился (systemd restart, падение), это не persistence, а новый процесс —
# скрипт обязан это заметить.
#
# Использование: GATEWAY_PID=<pid из шага запуска> verify-persistence.sh
# Коды: 0 — тот же процесс отвечает; 1 — PID изменился/процесс пропал;
#       2 — не удалось получить ответ (транспорт/SSH) после всех попыток.
# =============================================================================
set -uo pipefail

CS="${CODESPACE_NAME:?CODESPACE_NAME не задан}"
GH="${GH_BIN:-gh}"
PORT="${PORT:-4097}"
EXPECTED="${GATEWAY_PID:-}"
ATTEMPTS="${ATTEMPTS:-6}"
POLL="${POLL_DELAY:-5}"

log() { echo "[$(date -u +%H:%M:%S)] $*" >&2; }

case "$EXPECTED" in
  ''|*[!0-9]*) log "GATEWAY_PID не задан или не число — нечего сравнивать"; exit 2 ;;
esac

transport_failures=0
for i in $(seq 1 "$ATTEMPTS"); do
  body="$("$GH" codespace ssh -c "$CS" -- "curl -s -m 5 http://127.0.0.1:$PORT/__oc_gateway_health" 2>/dev/null | tail -n1)"
  if ! printf '%s' "$body" | jq -e '.gateway == true' >/dev/null 2>&1; then
    transport_failures=$((transport_failures + 1))
    log "попытка $i из $ATTEMPTS: шлюз не ответил"
    sleep "$POLL"
    continue
  fi
  current="$(printf '%s' "$body" | jq -r '.pid // empty')"
  if [ ! -n "$current" ]; then
    # pid скрыт -> запрос пришёл не с loopback; для CI это ненормально
    log "ответ без pid (не loopback?) — считаю неподтверждённым"
    transport_failures=$((transport_failures + 1))
    sleep "$POLL"
    continue
  fi
  if [ "$current" != "$EXPECTED" ]; then
    log "ОШИБКА: PID изменился ($EXPECTED -> $current): процесс перезапустился, persistence не доказан"
    echo "PID_CHANGED expected=$EXPECTED got=$current"
    exit 1
  fi
  log "OK: тот же процесс $EXPECTED отвечает в новой SSH-сессии"
  echo "PID_STABLE $current"
  exit 0
done

log "ОШИБКА: шлюз не ответил за $ATTEMPTS попыток (transport_failures=$transport_failures)"
exit 2
