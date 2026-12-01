#!/usr/bin/env bash
# =============================================================================
# public-guard.sh — управляемое открытие порта 4097 наружу (только по согласованию).
#
# Ключевое правило: НИКОГДА не считать ошибку чтения GitHub API подтверждением того,
# что порт закрыт. Любое решение «закрыто/private» требует УСПЕШНОГО ответа API.
#
# Подкоманды:
#   open --minutes N --approval PHRASE   открыть 4097 как public на N минут
#        Порядок строгий: фраза -> проверки -> маркер срока -> подтверждение маркера
#        ШЛЮЗОМ (health.deadline) -> и только ПОСЛЕ этого переключение в public.
#        Пока дедлайн не записан и не подтверждён, порт остаётся private.
#   close                                вернуть 4097 в private (с подтверждением)
#   check                                состояние согласования (для watchdog)
#   status                               показать состояние без изменений
#
# Переменные: CODESPACE_NAME, GH_BIN (gh), APPROVAL_PHRASE
#             (по умолчанию "I-APPROVE-PUBLIC-4097"), NOW_OVERRIDE (тесты),
#             EXPIRY_PATH (внутри Codespace, по умолчанию .config/opencode-browser-gateway/public_until).
#
# Коды возврата:
#   0  — успех / согласование действует / порт подтверждённо private
#   2  — НЕ УДАЛОСЬ ПРОЧИТАТЬ состояние портов (неизвестно, не «закрыто»)
#   3  — отказ: нет фразы-согласования
#   4  — отказ: 4096 не private
#   5  — шлюз не отвечает внутри Codespace / порт не зарегистрирован
#   6  — не удалось применить/подтвердить видимость (порт возвращён в private, если удалось)
#   10 — согласование истекло
#   11 — порт public без маркера согласования
# =============================================================================
set -uo pipefail

CS="${CODESPACE_NAME:?CODESPACE_NAME не задан}"
GH="${GH_BIN:-gh}"
PORT="${PORT:-4097}"
OPENCODE_PORT="${OPENCODE_PORT:-4096}"
APPROVAL_PHRASE="${APPROVAL_PHRASE:-I-APPROVE-PUBLIC-4097}"
EXPIRY_PATH="${EXPIRY_PATH:-.config/opencode-browser-gateway/public_until}"
DEFAULT_MINUTES="${PUBLIC_MINUTES:-120}"
READ_ATTEMPTS="${READ_ATTEMPTS:-6}"

log() { echo "[$(date -u +%H:%M:%S)] $*" >&2; }
now_epoch() { if [ -n "${NOW_OVERRIDE:-}" ]; then echo "$NOW_OVERRIDE"; else date +%s; fi; }

# ports_read — печатает JSON-массив портов. rc=2, если прочитать не удалось.
ports_read() {
  local out
  out="$("$GH" codespace ports -c "$CS" --json sourcePort,visibility 2>/dev/null)" || return 2
  printf '%s' "$out" | jq -e -s 'length == 1 and (.[0] | type) == "array"' >/dev/null 2>&1 || return 2
  printf '%s' "$out"
}

# visibility — печатает видимость порта ("" если порта нет).
# rc=2 — состояние НЕИЗВЕСТНО (не путать с «порта нет»).
visibility() {
  local out
  out="$(ports_read)" || return 2
  printf '%s' "$out" | jq -r --argjson p "$PORT" '.[] | select(.sourcePort==$p) | .visibility' 2>/dev/null | head -n1
}

visibility_retry() {
  local i out rc
  for i in $(seq 1 "$READ_ATTEMPTS"); do
    out="$(visibility)"; rc=$?
    if [ "$rc" = "0" ]; then printf '%s' "$out"; return 0; fi
    log "не удалось прочитать состояние портов (попытка $i из $READ_ATTEMPTS)"
    sleep 3
  done
  return 2
}

probe_inside() {
  "$GH" codespace ssh -c "$CS" -- "curl -s -o /dev/null -m 5 -w '%{http_code}' http://127.0.0.1:$PORT/__oc_gateway_health" 2>/dev/null | tail -n1
}

# gateway_deadline — что шлюз РЕАЛЬНО применяет (его health, loopback внутри Codespace).
# Пустое значение = шлюз не ответил/не подтвердил; 0 = окно отсутствует.
gateway_deadline() {
  "$GH" codespace ssh -c "$CS" -- "curl -s -m 5 http://127.0.0.1:$PORT/__oc_gateway_health" 2>/dev/null \
    | tail -n1 \
    | jq -r 'if (.deadline|type)=="number" then (.deadline|tostring) else empty end' 2>/dev/null
}

read_expiry() {
  "$GH" codespace ssh -c "$CS" -- "cat \$HOME/$EXPIRY_PATH 2>/dev/null || true" 2>/dev/null \
    | tr -dc '0-9' | tail -c 20
}

write_expiry() {
  local epoch="$1"
  "$GH" codespace ssh -c "$CS" -- "mkdir -p \$HOME/$(dirname "$EXPIRY_PATH") && printf 'EXPIRY=%s\n' $epoch > \$HOME/$EXPIRY_PATH && chmod 600 \$HOME/$EXPIRY_PATH" >/dev/null 2>&1
}

clear_expiry() {
  "$GH" codespace ssh -c "$CS" -- "rm -f \$HOME/$EXPIRY_PATH" >/dev/null 2>&1
}

# set_private — закрыть порт и ПОДТВЕРДИТЬ это успешным чтением API.
# 0 — подтверждено; 2 — состояние неизвестно; 6 — порт остался открытым.
set_private() {
  local i vis
  "$GH" codespace ports visibility "$PORT:private" -c "$CS" >/dev/null 2>&1 || true
  for i in $(seq 1 12); do
    vis="$(visibility)"; local rc=$?
    if [ "$rc" = "2" ]; then sleep 3; continue; fi
    if [ "$vis" = "private" ] || [ -z "$vis" ]; then return 0; fi
    sleep 2
  done
  # Последняя попытка: если прочитать так и не смогли — это НЕ «закрыто».
  vis="$(visibility)" || return 2
  if [ "$vis" = "private" ] || [ -z "$vis" ]; then return 0; fi
  return 6
}

cmd_open() {
  local minutes="$DEFAULT_MINUTES" phrase=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --minutes) minutes="${2:-}"; shift 2 ;;
      --approval) phrase="${2:-}"; shift 2 ;;
      *) log "неизвестный параметр: $1"; return 2 ;;
    esac
  done
  case "$minutes" in ''|*[!0-9]*) log "неверный --minutes: $minutes"; return 2 ;; esac
  [ "$minutes" -ge 5 ] && [ "$minutes" -le 1440 ] || { log "--minutes должно быть 5..1440"; return 2; }

  if [ "$phrase" != "$APPROVAL_PHRASE" ]; then
    log "ОТКАЗ: публичное открытие требует отдельного согласования владельца (--approval \"$APPROVAL_PHRASE\")"
    return 3
  fi

  local vis rc
  vis="$(visibility_retry)"; rc=$?
  [ "$rc" = "0" ] || { log "состояние портов неизвестно — открытие отменено"; return 2; }
  if [ "$vis" != "private" ]; then
    log "порт $PORT не подтверждён private — открытие запрещено"
    return 5
  fi

  local ports v4096
  ports="$(ports_read)" || { log "состояние портов неизвестно — открытие отменено"; return 2; }
  v4096="$(printf '%s' "$ports" | jq -r --argjson p "$OPENCODE_PORT" '.[] | select(.sourcePort==$p) | .visibility' 2>/dev/null | head -n1)"
  if [ "$v4096" != "private" ]; then
    log "ОТКАЗ: порт $OPENCODE_PORT (OpenCode) имеет видимость '$v4096', должен быть private"
    return 4
  fi

  local code
  code="$(probe_inside)"
  if [ "$code" != "200" ]; then
    log "ОТКАЗ: шлюз не отвечает внутри Codespace (health=$code)"
    return 5
  fi

  # ---- 1) срок пишется и ПОДТВЕРЖДАЕТСЯ до того, как порт станет public.
  local until_epoch amplified now_t
  now_t="$(now_epoch)"
  until_epoch=$(( now_t + minutes * 60 ))
  write_expiry "$until_epoch"
  if [ "$(read_expiry)" != "$until_epoch" ]; then
    log "маркер срока не записался — порт остаётся private"
    clear_expiry
    return 6
  fi
  log "маркер срока записан: EXPIRY=$until_epoch (порт пока private)"

  # ---- 2) шлюз обязан подтвердить, что он применяет ИМЕННО этот дедлайн.
  local i gd
  for i in $(seq 1 6); do
    gd="$(gateway_deadline)"
    [ "$gd" = "$until_epoch" ] && break
    log "шлюз ещё не применяет дедлайн (health.deadline='${gd:-нет ответа}', попытка $i из 6)"
    sleep 2
  done
  if [ "$gd" != "$until_epoch" ]; then
    log "ОТКАЗ: шлюз не подтвердил дедлайн ${until_epoch} (получено '${gd:-нет ответа}') — порт остаётся private"
    clear_expiry
    set_private
    return 6
  fi
  log "шлюз подтвердил дедлайн $until_epoch (жёсткий отказ после срока не зависит от Actions)"

  # ---- 3) только теперь можно открывать порт.
  if ! "$GH" codespace ports visibility "$PORT:public" -c "$CS" >/dev/null 2>&1; then
    log "не удалось выставить $PORT:public"; clear_expiry; set_private; return 6
  fi
  local ok=0
  for i in $(seq 1 12); do
    vis="$(visibility)"; rc=$?
    if [ "$rc" = "2" ]; then sleep 3; continue; fi
    [ "$vis" = "public" ] && { ok=1; break; }
    sleep 2
  done
  if [ "$ok" != "1" ]; then
    log "видимость public не подтвердилась — возвращаю private"
    clear_expiry
    set_private
    return 6
  fi

  # ---- 4) после переключения ещё раз убеждаемся, что маркер и шлюз на месте.
  if [ "$(read_expiry)" != "$until_epoch" ] || [ "$(gateway_deadline)" != "$until_epoch" ]; then
    log "после открытия дедлайн не подтвердился — немедленно закрываю порт"
    clear_expiry
    set_private
    return 6
  fi
  log "OK: порт $PORT public до $(date -u -d "@$until_epoch" '+%Y-%m-%dT%H:%M:%SZ' 2>/dev/null || echo "$until_epoch") (${minutes} мин); шлюз сам откажет после срока"
  echo "https://$CS-$PORT.app.github.dev/"
  return 0
}

cmd_close() {
  local rc
  set_private; rc=$?
  case "$rc" in
    0) clear_expiry; log "OK: порт $PORT подтверждённо private, маркер снят"; return 0 ;;
    2) log "ОШИБКА: не удалось прочитать состояние портов — закрытие НЕ подтверждено"; return 2 ;;
    *) log "ОШИБКА: порт $PORT не удалось вернуть в private"; return 6 ;;
  esac
}

cmd_check() {
  local vis rc
  vis="$(visibility)"; rc=$?
  if [ "$rc" = "2" ]; then
    log "состояние портов неизвестно (API) — это НЕ подтверждение закрытия"
    echo "UNKNOWN"
    return 2
  fi
  if [ "$vis" != "public" ]; then
    log "порт $PORT не public (${vis:-отсутствует}) — закрывать нечего"
    echo "PRIVATE"
    return 0
  fi
  local exp now
  exp="$(read_expiry)"
  now="$(now_epoch)"
  if [ -z "$exp" ]; then
    log "ПОРТ PUBLIC БЕЗ СОГЛАСОВАНИЯ (нет маркера)"
    echo "NO_MARKER"
    return 11
  fi
  if [ "$now" -ge "$exp" ]; then
    log "согласование истекло ($exp <= $now)"
    echo "EXPIRED"
    return 10
  fi
  log "согласование действует до $exp, сейчас $now"
  echo "ACTIVE $exp"
  return 0
}

cmd_status() {
  local vis rc
  vis="$(visibility)"; rc=$?
  if [ "$rc" = "2" ]; then echo "port=$PORT visibility=UNKNOWN(api error)"; else echo "port=$PORT visibility=${vis:-absent}"; fi
  echo "expiry=$(read_expiry)"
  echo "inside_health=$(probe_inside)"
}

case "${1:-}" in
  open) shift; cmd_open "$@" ;;
  close) cmd_close ;;
  check) cmd_check ;;
  status) cmd_status ;;
  *) echo "usage: public-guard.sh open --minutes N --approval PHRASE | close | check | status" >&2; exit 2 ;;
esac
