#!/usr/bin/env bash
# =============================================================================
# ensure-port.sh — зарегистрировать порт шлюза в туннеле Codespace и задать видимость.
#
# Зачем: Codespace регистрирует порт в туннеле не мгновенно и не всегда сам.
# В scripts/codespace-control.sh (порт 4096) для этого уже используется приём
# "короткий `gh codespace ports forward <p>:<p>`" — здесь он применён как
# штатная эскалация, потому что шлюз на 4097 поднимается автоматически из Actions.
#
# Использование:
#   ensure-port.sh [PORT] [private|public|org]
#     PORT            по умолчанию 4097
#     видимость       по умолчанию private (public — только после согласования владельца)
#
# Переменные: CODESPACE_NAME (обязательно), GH_BIN (по умолчанию gh),
#             ATTEMPTS (по умолчанию 24), POLL_DELAY (5), FORWARD_SECONDS (40).
#
# Коды возврата (совместимы с codespace-control.sh):
#   ro 0 — порт зарегистрирован, видимость соответствует
#   2    — ошибка доступа: список портов получить не удалось
#   5    — порт так и не зарегистрировался в туннеле
#   6    — видимость не установилась
#
# Ничего не удаляет, OpenCode/4096 не трогает, секретов не печатает.
# =============================================================================
set -uo pipefail

PORT="${1:-4097}"
VIS="${2:-private}"
CS="${CODESPACE_NAME:?CODESPACE_NAME не задан}"
GH="${GH_BIN:-gh}"
ATTEMPTS="${ATTEMPTS:-24}"
POLL_DELAY="${POLL_DELAY:-5}"
FORWARD_SECONDS="${FORWARD_SECONDS:-40}"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }
die() { log "ERROR: $*"; exit "${2:-1}"; }

case "$VIS" in private|public|org) ;; *) die "неверная видимость: $VIS" 2 ;; esac
case "$PORT" in ''|*[!0-9]*) die "неверный порт: $PORT" 2 ;; esac

port_visibility() {
  # Печатает видимость порта или пустую строку. Код 2 — список портов недоступен.
  local out
  if ! out="$("$GH" codespace ports -c "$CS" --json sourcePort,visibility 2>/dev/null)"; then
    log "список портов недоступен (API/туннель)"
    return 2
  fi
  if ! printf '%s' "$out" | jq -e -s 'length == 1 and (.[0] | type) == "array"' >/dev/null 2>&1; then
    log "список портов получен в неожиданном виде"
    return 2
  fi
  printf '%s' "$out" | jq -r --argjson p "$PORT" '.[] | select(.sourcePort == $p) | .visibility' | head -n1
}

# Проверка, что порт реально слушается внутри Codespace (заодно будит агент портов).
probe_inside() {
  "$GH" codespace ssh -c "$CS" -- "curl -s -o /dev/null -m 5 -w '%{http_code}' http://127.0.0.1:$PORT/__oc_gateway_health" 2>/dev/null | tail -n1
}

# Короткий явный forward с раннера: регистрирует порт в туннеле (приём из codespace-control.sh).
forward_once() {
  local pid v rounds i
  timeout "$FORWARD_SECONDS" "$GH" codespace ports forward "$PORT:$PORT" -c "$CS" >/dev/null 2>&1 &
  pid=$!
  log "эскалация: короткий forward $PORT:$PORT на ${FORWARD_SECONDS}s (регистрация в туннеле)"
  rounds=$(( FORWARD_SECONDS / POLL_DELAY ))
  [ "$rounds" -lt 1 ] && rounds=1
  for i in $(seq 1 "$rounds"); do
    sleep "$POLL_DELAY"
    v="$(port_visibility)" || continue
    if [ -n "$v" ]; then
      kill "$pid" 2>/dev/null
      wait "$pid" 2>/dev/null
      log "forward сработал: порт $PORT появился в туннеле"
      return 0
    fi
  done
  kill "$pid" 2>/dev/null
  wait "$pid" 2>/dev/null
  return 1
}

api_errors=0
forwarded=0
for attempt in $(seq 1 "$ATTEMPTS"); do
  vis="$(port_visibility)"; rc=$?
  if [ "$rc" = "2" ]; then
    api_errors=$((api_errors + 1))
    [ "$api_errors" -ge 5 ] && die "список портов Codespace недоступен после $api_errors попыток (доступ/туннель)" 2
  elif [ -n "$vis" ]; then
    log "порт $PORT зарегистрирован (видимость: $vis)"
    if [ "$vis" = "$VIS" ]; then
      log "OK: порт $PORT = $VIS"
      exit 0
    fi
    if ! "$GH" codespace ports visibility "$PORT:$VIS" -c "$CS" >/dev/null 2>&1; then
      log "не удалось сменить видимость $PORT на $VIS, повтор"
    else
      for _ in $(seq 1 6); do
        sleep 2
        now="$(port_visibility)" || continue
        if [ "$now" = "$VIS" ]; then log "OK: порт $PORT = $VIS (проверено)"; exit 0; fi
      done
      die "видимость порта $PORT не установилась в $VIS" 6
    fi
  else
    log "порт $PORT ещё не в туннеле (попытка $attempt из $ATTEMPTS)"
    # Эскалация: сначала убеждаемся, что внутри порт слушается, затем форсируем forward.
    if [ "$attempt" = "2" ]; then
      code="$(probe_inside)"
      if [ "$code" != "200" ]; then
        die "внутри Codespace порт $PORT не отвечает (health=$code) — шлюз не слушает" 5
      fi
      log "внутри Codespace порт $PORT отвечает 200"
    fi
    if [ "$attempt" -ge 2 ] && [ "$forwarded" -lt 3 ] && [ $((attempt % 3)) -eq 2 ]; then
      forwarded=$((forwarded + 1))
      forward_once || true
      continue
    fi
  fi
  sleep "$POLL_DELAY"
done

die "порт $PORT не появился в туннеле за $ATTEMPTS попыток (проверьте: шлюз слушает, forward отклонён)" 5
