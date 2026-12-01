#!/usr/bin/env bash
# =============================================================================
# self-close.sh — закрытие публичного окна ИЗНУТРИ Codespace.
#
# Зачем: GitHub Actions `schedule:` запускается только из default branch, а планировщик
# может вообще не сработать. Поэтому срок действия обеспечивается в трёх местах:
#   1) сам шлюз отвечает 503 после своего дедлайна (не зависит ни от каких workflow);
#   2) ЭТОТ скрипт — systemd-таймер пользователя внутри Codespace каждые 5 минут:
#      отключает юнит и убивает шлюз, когда окно истекло или маркера больше нет;
#   3) внешний watchdog-workflow (если он сработал) ставит порту visibility=private.
# Сам он только закрывает: ничего не открывает, к OpenCode на 4096 не прикасается.
#
# Использование: self-close.sh run | install | disable | status
# Коды: 0 — локально ничего не публикуется (закрыто и подтверждено),
#       1 — закрыть не удалось (процесс всё ещё слушает порт),
#       2 — состояние неизвестно (не смогли опросить шлюз и проверить порт),
#       3 — локально закрыто, но visibility на стороне GitHub НЕ подтверждена
#           (это не успех: вызывающий обязан эскалировать, напр. watchdog-workflow).
#
# Переопределения (для тестов): PORT, GATEWAY_EXPIRY_FILE, CURL, SYSTEMCTL, SS,
#   GH_BIN, KILL_GATEWAY (путь к kill-gateway.py), NOW, CODESPACE_NAME_FOR_TEST.
#
# Ошибка команды `ss` означает «состояние неизвестно», а НЕ «порт не слушается».
# Секретов скрипт не использует; CODESPACE_NAME попадает в юнит-файл таймера явно,
# потому что пользовательский systemd-менеджер не наследует окружение Codespace.
# =============================================================================
set -uo pipefail

PORT="${PORT:-4097}"
MARKER="${GATEWAY_EXPIRY_FILE:-$HOME/.config/opencode-browser-gateway/public_until}"
CURL="${CURL:-curl}"
SYSTEMCTL="${SYSTEMCTL:-systemctl}"
SS="${SS:-ss}"
GH="${GH_BIN:-gh}"
UNIT="opencode-browser-gateway.service"
TIMER_UNIT="opencode-gateway-selfclose"
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"

log() { echo "[$(date -u +%H:%M:%S)] self-close: $*" >&2; }

health() { "$CURL" -s -m 5 "http://127.0.0.1:$PORT/__oc_gateway_health" 2>/dev/null | tail -n1; }
listening() {
  # 0 = порт слушается, 1 = точно не слушается, 2 = проверить НЕ удалось.
  # Ошибка самой команды ss (или пустой вывод) — это незнание, а не «закрыто».
  command -v "$SS" >/dev/null 2>&1 || return 2
  local out
  if ! out="$("$SS" -ltn 2>/dev/null)"; then return 2; fi
  [ -n "$out" ] || return 2
  printf '%s\n' "$out" | grep -Eq "[:.]$PORT([[:space:]]|$)" && return 0
  return 1
}
# Имя Codespace нужно только для visibility на стороне GitHub. Пользовательский
# systemd-менеджер НЕ наследует окружение Codespace, поэтому имя явно пишется в юнит
# при install и дублируется в файл codespace_name (читается при `run`).
CS_NAME_FILE="${CS_NAME_FILE:-$HOME/.config/opencode-browser-gateway/codespace_name}"
codespace_name() {
  local v=""
  if [ -n "${CODESPACE_NAME:-}" ]; then v="$CODESPACE_NAME"
  elif [ -n "${GITHUB_CODESPACE_NAME:-}" ]; then v="$GITHUB_CODESPACE_NAME"
  elif [ -s "$CS_NAME_FILE" ]; then v="$(tr -dc 'A-Za-z0-9._-' < "$CS_NAME_FILE" | head -c 64)"
  fi
  [ -n "$v" ] || return 1
  printf '%s' "$v"
}
remember_codespace_name() {
  local v
  v="$(codespace_name)" || return 1
  mkdir -p "$(dirname "$CS_NAME_FILE")" 2>/dev/null || true
  printf '%s\n' "$v" > "$CS_NAME_FILE" 2>/dev/null || return 1
  chmod 600 "$CS_NAME_FILE" 2>/dev/null || true
  return 0
}
marker_epoch() {
  [ -f "$MARKER" ] || { echo 0; return; }
  grep -oE '[0-9]{9,}' "$MARKER" 2>/dev/null | head -n1
}
kill_gateway() {
  local helper="${KILL_GATEWAY:-}"
  if [ -z "$helper" ]; then
    helper="$(ls -dt "$HOME"/.local/share/opencode-browser-gateway.*/scripts/kill-gateway.py 2>/dev/null | head -n1)"
  fi
  if [ -n "${helper:-}" ] && [ -f "$helper" ]; then
    python3 "$helper" >&2 && return 0
  fi
  return 1
}
set_private() {
  # Визибилити живёт на стороне GitHub; внутри Codespace `gh` авторизован владельцем,
  # но полагаться на это нельзя. Успешная ЗАПИСЬ ничего не доказывает: нужен успешный
  # ЧТА-ОТВЕТ (read-back), иначе считаем, что закрытие не подтверждено (код 3).
  local cs i out vis
  cs="$(codespace_name)" || { log "имя Codespace неизвестно — visibility не подтвердить"; return 1; }
  "$GH" codespace ports visibility "$PORT:private" -c "$cs" >/dev/null 2>&1 || true
  for i in 1 2 3 4 5 6; do
    if out="$("$GH" codespace ports -c "$cs" --json sourcePort,visibility 2>/dev/null)"; then
      if printf '%s' "$out" | python3 -c '
import json, sys
port = int(sys.argv[1])
try:
    data = json.load(sys.stdin)
except Exception:
    raise SystemExit(2)
if not isinstance(data, list):
    raise SystemExit(2)
vis = [p.get("visibility") for p in data if p.get("sourcePort") == port]
if not vis or vis[0] == "private":
    raise SystemExit(0)
raise SystemExit(1)
' "$PORT"; then
        return 0
      fi
    fi
    sleep 2
  done
  return 1
}

do_run() {
  local now="${NOW:-$(date +%s)}" body expired=unknown deadline=0 mk
  body="$(health)"
  if printf '%s' "$body" | grep -q '"gateway"'; then
    expired="$(printf '%s' "$body" | python3 -c 'import json,sys
try: d=json.load(sys.stdin)
except Exception: print("unknown"); raise SystemExit
print("true" if d.get("expired") is True else "false")' 2>/dev/null || echo unknown)"
    deadline="$(printf '%s' "$body" | python3 -c 'import json,sys
try: print(int(json.load(sys.stdin).get("deadline") or 0))
except Exception: print(0)' 2>/dev/null || echo 0)"
  fi
  mk="$(marker_epoch)"; [ -n "$mk" ] || mk=0

  local reason=""
  if [ "$expired" = "true" ]; then
    reason="gateway-expired"
  elif [ "$expired" = "false" ] && [ "$mk" = "0" ]; then
    reason="no-marker"
  elif [ "$mk" != "0" ] && [ "$now" -ge "$mk" ]; then
    reason="marker-expired"
  elif [ "$deadline" != "0" ] && [ "$now" -ge "$deadline" ]; then
    reason="deadline-passed"
  fi

  if [ -z "$reason" ]; then
    if [ "$expired" = "true" ] || [ "$expired" = "false" ]; then
      echo "ACTIVE deadline=$deadline"
      return 0
    fi
    # Шлюз не ответил: проверяем, слушается ли порт вообще.
    listening; lrc=$?
    case "$lrc" in
      0)
        reason="gateway-dead"
        log "порт слушается, но шлюз не отвечает — закрываю"
        ;;
      1)
        echo "CLOSED_NOTHING_SERVING"
        return 0
        ;;
      *)
        # ss недоступен или вернул ошибку: это НЕ доказательство, что порт закрыт.
        log "не удалось проверить, слушается ли порт ($SS) — состояние неизвестно"
        echo "CLOSED_UNKNOWN_STATE reason=ss-error"
        return 2
        ;;
    esac
  fi

  log "закрываю локальное окно: $reason"
  rm -f "$MARKER" 2>/dev/null || true
  "$SYSTEMCTL" --user disable --now "$UNIT" >/dev/null 2>&1 || true
  kill_gateway || log "kill-gateway.py недоступен (проверю порт напрямую)"
  local i lrc2 unknown=0
  for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 1
    listening; lrc2=$?
    case "$lrc2" in
      1)
        if set_private; then
          echo "CLOSED_LOCAL_AND_PRIVATE reason=$reason"
        else
          echo "CLOSED_LOCAL_UNCONFIRMED reason=$reason visibility=unconfirmed"
          log "локально закрыто; visibility на стороне GitHub НЕ подтверждена — нужен watchdog или ручное закрытие"
          return 3
        fi
        return 0
        ;;
      0) : ;;
      *) unknown=1; log "проверка порта недоступна (ошибка ss) — продолжаю ждать" ;;
    esac
  done
  if [ "$unknown" = "1" ]; then
    log "ОШИБКА: закрытие не подтверждено — состояние порта неизвестно (ss)"
    echo "CLOSE_UNCONFIRMED reason=$reason unknown-state"
    return 2
  fi
  log "ОШИБКА: порт $PORT всё ещё слушается после остановки шлюза"
  echo "CLOSE_FAILED reason=$reason"
  return 1
}

do_install() {
  local dir="$HOME/.config/systemd/user" cs env_lines=""
  mkdir -p "$dir" || return 1
  # The user manager does not inherit the Codespace environment, so everything the timer
  # needs (Codespace name, port, marker path, PATH for ss/curl/gh/systemctl) is written
  # into the unit explicitly. The name is also remembered on disk as a fallback.
  if remember_codespace_name; then cs="$(codespace_name)"; else cs=""; fi
  # systemd unit values are whitespace-separated, so keep PATH free of spaces.
  local UNIT_PATH="${PATH:-/usr/local/bin:/usr/bin:/bin}"
  case "$UNIT_PATH" in *[[:space:]]*) UNIT_PATH="/usr/local/bin:/usr/bin:/bin" ;; esac
  env_lines="Environment=PORT=$PORT
Environment=GATEWAY_EXPIRY_FILE=$MARKER
Environment=PATH=${UNIT_PATH}"
  if [ -n "$cs" ]; then
    env_lines="$env_lines
Environment=CODESPACE_NAME=$cs"
  else
    log "имя Codespace неизвестно: таймер сможет закрыть локально, visibility подтвердит watchdog"
  fi
  # Runtime import as well, so manual `systemctl --user start` sees the same values.
  "$SYSTEMCTL" --user import-environment CODESPACE_NAME PORT GATEWAY_EXPIRY_FILE PATH >/dev/null 2>&1 || true
  cat > "$dir/$TIMER_UNIT.service" <<UNITFILE
[Unit]
Description=Close the public gateway window inside the Codespace
After=network-online.target
StartLimitIntervalSec=0

[Service]
Type=oneshot
$env_lines
ExecStart=/bin/bash "$SELF" run

[Install]
WantedBy=default.target
UNITFILE
  cat > "$dir/$TIMER_UNIT.timer" <<'TIMERFILE'
[Unit]
Description=Re-check the public gateway window every 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
AccuracySec=30s
Persistent=true

[Install]
WantedBy=timers.target
TIMERFILE
  "$SYSTEMCTL" --user daemon-reload >/dev/null 2>&1 || true
  "$SYSTEMCTL" --user enable --now "$TIMER_UNIT.timer" || return 1
  echo "TIMER_INSTALLED $TIMER_UNIT.timer every5min"
}

do_disable() {
  "$SYSTEMCTL" --user disable --now "$TIMER_UNIT.timer" >/dev/null 2>&1 || true
  rm -f "$HOME/.config/systemd/user/$TIMER_UNIT.service" "$HOME/.config/systemd/user/$TIMER_UNIT.timer" "$CS_NAME_FILE"
  "$SYSTEMCTL" --user daemon-reload >/dev/null 2>&1 || true
  echo "TIMER_REMOVED"
}

do_status() {
  "$SYSTEMCTL" --user is-active "$TIMER_UNIT.timer" 2>/dev/null || echo inactive
}

case "${1:-run}" in
  run) do_run ;;
  install) do_install ;;
  disable) do_disable ;;
  status) do_status ;;
  *) echo "usage: $0 run|install|disable|status" >&2; exit 2 ;;
esac
