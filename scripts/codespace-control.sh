#!/usr/bin/env bash
# =============================================================================
# codespace-control.sh — управление Codespace и портом OpenCode из GitHub Actions.
#
# Подкоманды (переменные окружения: CODESPACE_NAME, GH_TOKEN, RETRY_ATTEMPTS, RETRY_DELAY):
#   ensure-available        — дождаться состояния Available (запуск, если остановлен)
#   ssh-ready               — дождаться, что SSH/туннель Codespace отвечает
#   port-status PORT        — вывести ABSENT или "PRESENT <visibility>"
#   port-set PORT VIS [--require]
#                           — установить видимость (private|public|org).
#                             Порт отсутствует -> без --require выход 0 (менять нечего),
#                             с --require выход 5 (порт обязан существовать).
#   port-wait PORT          — дождаться регистрации порта в туннеле (до ~3 минут)
#
# Коды возврата:
#   0 — успех
#   2 — ОШИБКА ДОСТУПА: API/туннель не отвечает (список портов недоступен)
#   3 — Codespace не в рабочем состоянии / не стал Available
#   4 — SSH к Codespace не отвечает
#   5 — порт отсутствует в туннеле (порт НЕ зарегистрирован, это не ошибка доступа)
#   6 — видимость порта не установилась (проверка после смены не совпала)
#
# Различие «порта нет» и «туннель недоступен»:
#   список портов успешно получен и порта там нет -> ABSENT (код 5 / 0 по режиму);
#   список портов получить не удалось (после повторов) -> ошибка доступа (код 2).
#
# Ничего не удаляет и не пересоздаёт. Не выводит секреты.
# =============================================================================
set -euo pipefail

CS="${CODESPACE_NAME:?CODESPACE_NAME не задан}"
ATTEMPTS="${RETRY_ATTEMPTS:-4}"
DELAY="${RETRY_DELAY:-10}"
POLL="${POLL_DELAY:-10}"

log() { echo "[$(date -u +%H:%M:%S)] $*" >&2; }

# retry КОМАНДА... — повторяет при ошибке (ATTEMPTS попыток, пауза DELAY)
retry() {
  local i=1 rc
  while true; do
    "$@" && return 0
    rc=$?
    if [ "$i" -ge "$ATTEMPTS" ]; then return "$rc"; fi
    log "попытка $i из $ATTEMPTS не удалась (код $rc), повтор через ${DELAY}с"
    sleep "$DELAY"
    i=$((i + 1))
  done
}

# port_json PORT — печатает JSON-объект порта или пусто (порта нет).
# Код 2 — список портов получить не удалось (туннель/API), это НЕ отсутствие порта.
port_json() {
  local p="$1" out
  if ! out="$(retry gh codespace ports -c "$CS" --json sourcePort,visibility)"; then
    log "ОШИБКА ДОСТУПА: список портов Codespace недоступен (туннель/API) после повторов"
    return 2
  fi
  # Пустой или не-JSON ответ — это НЕ «порта нет», а сбой получения списка
  if ! printf '%s' "$out" | jq -e -s 'length == 1 and (.[0] | type) == "array"' >/dev/null 2>&1; then
    log "ОШИБКА ДОСТУПА: список портов получен в неожиданном виде"
    return 2
  fi
  printf '%s' "$out" | jq -c --argjson p "$p" '.[] | select(.sourcePort == $p)' | head -n1
}

cmd_ensure_available() {
  local st
  if ! st="$(retry gh api "/user/codespaces/$CS" --jq .state)"; then
    log "ОШИБКА ДОСТУПА: состояние Codespace не получено (API)"
    exit 2
  fi
  log "состояние Codespace: $st"
  case "$st" in
    Available) return 0 ;;
    Shutdown|Stopped)
      retry gh api -X POST "/user/codespaces/$CS/start" --silent \
        || { log "ОШИБКА: запуск Codespace не принят API"; exit 3; } ;;
    Starting|Queued|Created|Rebuilding) log "Codespace уже запускается — жду" ;;
    *) log "ОШИБКА: состояние '$st' не позволяет автозапуск"; exit 3 ;;
  esac
  for _ in $(seq 1 60); do
    # Единичный сбой запроса состояния не считаем концом — повторяем цикл
    st="$(gh api "/user/codespaces/$CS" --jq .state 2>/dev/null)" || st="ERR"
    log "  состояние: $st"
    [ "$st" = "Available" ] && return 0
    case "$st" in
      Failed|Unavailable|Deleted|Archived|Moved|Exporting|Unknown|Stopping)
        log "ОШИБКА: Codespace в состоянии $st"
        exit 3 ;;
    esac
    sleep "$POLL"
  done
  log "ОШИБКА: Codespace не стал Available за 10 минут"
  exit 3
}

cmd_ssh_ready() {
  local i
  for i in $(seq 1 6); do
    if gh codespace ssh -c "$CS" -- true >/dev/null 2>&1; then
      log "SSH к Codespace отвечает"
      return 0
    fi
    log "SSH ещё не отвечает (попытка $i из 6), жду 20с"
    sleep 20
  done
  log "ОШИБКА: SSH к Codespace не отвечает"
  exit 4
}

cmd_port_status() {
  local p="$1" obj
  obj="$(port_json "$p")" || exit 2
  if [ -z "$obj" ]; then
    echo "ABSENT"
  else
    echo "PRESENT $(printf '%s' "$obj" | jq -r .visibility)"
  fi
}

cmd_port_set() {
  local p="$1" vis="$2" require="${3:-}" obj cur new
  case "$vis" in private|public|org) ;; *) log "неверная видимость: $vis"; return 2 ;; esac
  obj="$(port_json "$p")" || return 2
  if [ -z "$obj" ]; then
    if [ "$require" = "--require" ]; then
      log "ОШИБКА: порт $p не зарегистрирован в туннеле (OpenCode ещё не слушает порт)"
      return 5
    fi
    log "порт $p не зарегистрирован — менять видимость нечего (наружу он не открыт)"
    return 0
  fi
  cur="$(printf '%s' "$obj" | jq -r .visibility)"
  if [ "$cur" = "$vis" ]; then
    log "порт $p уже $vis"
    return 0
  fi
  if ! retry gh codespace ports visibility "$p:$vis" -c "$CS"; then
    log "ОШИБКА: не удалось установить видимость $vis для порта $p"
    return 6
  fi
  obj="$(port_json "$p")" || return 2
  new="$(printf '%s' "$obj" | jq -r .visibility 2>/dev/null || true)"
  if [ "$new" != "$vis" ]; then
    log "ОШИБКА: после смены видимость порта $p = '${new:-нет данных}', ожидалось '$vis'"
    return 6
  fi
  log "порт $p: видимость $vis (проверено)"
}

# Recover tunnel registration independently of the OpenCode process. Never
# authenticate to or start the server until the port is observed private.
cmd_port_recover_private() {
  local p="$1" obj vis localport child i
  [ "$p" = 4096 ] || { log 'only OpenCode port 4096 is allowed'; return 2; }
  obj="$(port_json "$p")" || return 2
  if [ -n "$obj" ]; then
    cmd_port_set "$p" private --require
    return $?
  fi
  localport="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
  timeout 30 gh codespace ports forward "$p:$localport" -c "$CS" >/dev/null 2>&1 &
  child=$!
  for i in $(seq 1 10); do
    obj="$(port_json "$p")" || { kill "$child" 2>/dev/null || true; wait "$child" 2>/dev/null || true; return 2; }
    if [ -n "$obj" ]; then
      vis="$(printf '%s' "$obj" | jq -r .visibility)"
      if [ "$vis" != private ]; then
        if ! cmd_port_set "$p" private --require; then kill "$child" 2>/dev/null || true; wait "$child" 2>/dev/null || true; return 6; fi
      fi
      kill "$child" 2>/dev/null || true; wait "$child" 2>/dev/null || true
      obj="$(port_json "$p")" || return 2
      [ -n "$obj" ] && [ "$(printf '%s' "$obj" | jq -r .visibility)" = private ] || { log 'private registration not persistent'; return 5; }
      log 'OpenCode tunnel port verified private; server was not restarted'
      return 0
    fi
    sleep 2
  done
  kill "$child" 2>/dev/null || true; wait "$child" 2>/dev/null || true
  log 'OpenCode port registration not confirmed'; return 5
}

cmd_port_wait() {
  local p="$1" i obj
  for i in $(seq 1 18); do
    obj="$(port_json "$p")" || exit 2
    if [ -n "$obj" ]; then
      log "порт $p зарегистрирован (видимость: $(printf '%s' "$obj" | jq -r .visibility))"
      return 0
    fi
    if [ "$i" -eq 6 ]; then
      # Однократная попытка явной регистрации: короткий forward на стороне раннера
      log "порт $p всё ещё не зарегистрирован — пробую короткий forward для регистрации"
      timeout 60 gh codespace ports forward "$p:$p" -c "$CS" >/dev/null 2>&1 || true
    fi
    log "порт $p ещё не зарегистрирован (попытка $i из 18)"
    sleep "$POLL"
  done
  log "ОШИБКА: порт $p не появился в туннеле. Проверьте, что OpenCode запущен и слушает порт $p"
  exit 5
}

case "${1:-}" in
  ensure-available) cmd_ensure_available ;;
  ssh-ready) cmd_ssh_ready ;;
  port-status) cmd_port_status "${2:?порт}" ;;
  port-set) cmd_port_set "${2:?порт}" "${3:?видимость}" "${4:-}" ;;
  port-wait) cmd_port_wait "${2:?порт}" ;;
  port-recover-private) cmd_port_recover_private "${2:?порт}" ;;
  *) echo "usage: codespace-control.sh ensure-available|ssh-ready|port-status PORT|port-set PORT VIS [--require]|port-wait PORT" >&2; exit 2 ;;
esac
