#!/usr/bin/env bash
# =============================================================================
# gateway-watchdog.sh — гарантированное закрытие публичного порта 4097.
#
# Правила (все ведут только к закрытию, ничего не открывают):
#   public + согласование действует + шлюз здоров       -> оставить (ACTIVE)
#   public + согласование истекло                       -> закрыть (CLOSED_EXPIRED)
#   public + шлюз сообщает expired=true                 -> закрыть (CLOSED_INTERNAL_EXPIRY)
#   public + нет маркера согласования                   -> закрыть (CLOSED_NO_MARKER)
#   public + шлюз не отвечает                           -> закрыть (CLOSED_DEAD)
#   неожиданная видимость (org)                         -> закрыть (CLOSED_UNEXPECTED)
#   не public                                           -> ничего (PRIVATE)
#
# Ошибка чтения GitHub API НИКОГДА не считается подтверждением закрытия:
# в этом случае скрипт пытается закрыть и, если подтвердить не удалось, выходит с кодом 1.
#
# Переменные: CODESPACE_NAME, GH_BIN, PORT (4097).
# Коды возврата: 0 — состояние подтверждено (закрыто или законно открыто),
#                1 — ПОДТВЕРДИТЬ безопасное состояние не удалось.
# =============================================================================
set -uo pipefail

CS="${CODESPACE_NAME:?CODESPACE_NAME не задан}"
GH="${GH_BIN:-gh}"
PORT="${PORT:-4097}"
HERE="$(cd "$(dirname "$0")" && pwd)"
GUARD="$HERE/public-guard.sh"

log() { echo "[$(date -u +%H:%M:%S)] $*" >&2; }

ports_read() {
  local out
  out="$("$GH" codespace ports -c "$CS" --json sourcePort,visibility 2>/dev/null)" || return 2
  printf '%s' "$out" | jq -e -s 'length==1 and (.[0]|type)=="array"' >/dev/null 2>&1 || return 2
  printf '%s' "$out"
}

# visibility: печатает видимость; rc=2 означает «неизвестно», а не «закрыто».
visibility() {
  local out
  out="$(ports_read)" || return 2
  printf '%s' "$out" | jq -r --argjson p "$PORT" '.[] | select(.sourcePort==$p) | .visibility' 2>/dev/null | head -n1
}

health_json() {
  "$GH" codespace ssh -c "$CS" -- "curl -s -m 5 http://127.0.0.1:$PORT/__oc_gateway_health" 2>/dev/null | tail -n1
}

close_port() {
  if [ -f "$GUARD" ]; then
    bash "$GUARD" close
    return $?
  fi
  "$GH" codespace ports visibility "$PORT:private" -c "$CS" >/dev/null 2>&1 || true
  local i vis
  for i in $(seq 1 12); do
    vis="$(visibility)" || { sleep 3; continue; }
    if [ "$vis" = "private" ] || [ -z "$vis" ]; then return 0; fi
    sleep 2
  done
  return 6
}

# verify_closed: 0 только при УСПЕШНОМ чтении API, показывающем private/absent.
verify_closed() {
  local vis
  vis="$(visibility)" || { log "не удалось прочитать состояние портов — закрытие не подтверждено"; return 1; }
  if [ "$vis" = "public" ] || [ "$vis" = "org" ]; then
    log "порт всё ещё '$vis'"
    return 1
  fi
  return 0
}

close_and_verify() {
  local label="$1" rc
  close_port; rc=$?
  if [ "$rc" = "2" ]; then log "закрытие не подтверждено: состояние портов неизвестно"; return 1; fi
  if ! verify_closed; then return 1; fi
  echo "$label"
  return 0
}

vis="$(visibility)"; rc=$?
if [ "$rc" = "2" ]; then
  log "состояние портов неизвестно (ошибка GitHub API) — пытаюсь закрыть и проверить"
  close_and_verify "CLOSED_AFTER_API_ERROR" || exit 1
  exit 0
fi

case "$vis" in
  ""|private)
    echo "PRIVATE"
    exit 0
    ;;
  public) ;;
  *)
    log "неожиданная видимость '$vis' — закрываю"
    close_and_verify "CLOSED_UNEXPECTED" || exit 1
    exit 0
    ;;
esac

# Порт public: сначала спрашиваем шлюз о внутреннем сроке (он не зависит от Actions).
health="$(health_json)"
if printf '%s' "$health" | jq -e '.expired == true' >/dev/null 2>&1; then
  log "шлюз сообщает expired=true (жёсткий срок внутри шлюза)"
  close_and_verify "CLOSED_INTERNAL_EXPIRY" || exit 1
  exit 0
fi

bash "$GUARD" check >/tmp/oc-watchdog-check.$$ 2>&1
guard_rc=$?
state="$(head -n1 /tmp/oc-watchdog-check.$$ 2>/dev/null)"
rm -f /tmp/oc-watchdog-check.$$

case "$guard_rc" in
  0)
    if printf '%s' "$health" | jq -e '.gateway == true' >/dev/null 2>&1; then
      echo "ACTIVE $state"
      exit 0
    fi
    log "шлюз за публичным портом не отвечает — закрываю"
    close_and_verify "CLOSED_DEAD" || exit 1
    exit 0
    ;;
  10) close_and_verify "CLOSED_EXPIRED" || exit 1; exit 0 ;;
  11) close_and_verify "CLOSED_NO_MARKER" || exit 1; exit 0 ;;
  *)
    log "проверка согласования не удалась (код $guard_rc, состояние '$state') — закрываю принудительно"
    close_and_verify "CLOSED_UNKNOWN" || exit 1
    exit 0
    ;;
esac
