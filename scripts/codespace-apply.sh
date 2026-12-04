#!/usr/bin/env bash
# =============================================================================
# codespace-apply.sh — выполняется ВНУТРИ Codespace "special halibut"
# (из GitHub Actions workflow opencode-codespace.yml или вручную).
#
# Делает:
#   0) диагностика (версия opencode, что запущено, где данные);
#   1) резервную копию данных OpenCode (локально, chmod 600). Если данные есть,
#      но бэкап не создан — скрипт останавливается и ничего не меняет;
#   2) установку guardian-скрипта и хуков автозапуска;
#   3) запуск/перезапуск OpenCode с паролем (--password-file);
#   4) локальную проверку: без пароля все эндпоинты -> 401, с паролем -> JSON.
#
# Порт НЕ открывает: публичность выставляет workflow ПОСЛЕ внешней проверки.
# Сессии, модели, Skills, MCP и проекты не удаляются и не изменяются.
# Файл пароля удаляется всегда (trap), даже при ошибке.
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
GUARDIAN_SRC="$SCRIPT_DIR/opencode-guardian.sh"
CHECK_SRC="$SCRIPT_DIR/check-api.sh"
PASSWORD_FILE=""
PORT="${OPENCODE_PORT:-4096}"

while [ $# -gt 0 ]; do
  case "$1" in
    --password-file) PASSWORD_FILE="${2:-}"; shift 2 ;;
    --port) PORT="${2:-4096}"; shift 2 ;;
    *) echo "Неизвестный аргумент: $1" >&2; exit 2 ;;
  esac
done

cleanup() {
  if [ -n "$PASSWORD_FILE" ] && [ -f "$PASSWORD_FILE" ]; then
    shred -u "$PASSWORD_FILE" 2>/dev/null || rm -f "$PASSWORD_FILE"
  fi
}
trap cleanup EXIT

echo "=== 1. Диагностика ==="
echo "Пользователь: $(whoami)  Дом: $HOME  Дата: $(date -u +%FT%TZ)"
if command -v opencode >/dev/null 2>&1; then
  echo "opencode: $(command -v opencode)  версия: $(opencode --version 2>/dev/null || echo 'н/д')"
else
  echo "opencode: НЕ НАЙДЕН в PATH (guardian проверит ~/.opencode/bin и др.)"
fi
echo "--- каталоги данных OpenCode ---"
for d in "$HOME/.config/opencode" "$HOME/.local/share/opencode" "$HOME/.opencode"; do
  if [ -d "$d" ]; then echo "есть: $d ($(du -sh "$d" 2>/dev/null | cut -f1))"; fi
done

echo
echo "=== 2. Резервная копия данных (локально, не в git) ==="
BACKUP_DIR="$HOME/opencode-backups"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
TS="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_FILE="$BACKUP_DIR/opencode-data-$TS.tar.gz"
# Файл server.env с паролем в бэкап не кладём: пароль меняется, старый не нужен.
SOURCES=()
for d in .config/opencode .local/share/opencode .local/state/opencode .opencode; do
  if [ -e "$HOME/$d" ]; then SOURCES+=("$d"); fi
done
if [ "${#SOURCES[@]}" -gt 0 ]; then
  umask 077
  if tar czf "$BACKUP_FILE" -C "$HOME" "${SOURCES[@]}"; then
    chmod 600 "$BACKUP_FILE"
    echo "OK: резервная копия $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"
  else
    rm -f "$BACKUP_FILE"
    echo "ОШИБКА: резервная копия не создана — установка прервана, данные не тронуты" >&2
    exit 1
  fi
else
  echo "Данные OpenCode не найдены — копировать нечего"
fi

echo
echo "=== 3. Установка guardian и хуков автозапуска ==="
[ -f "$GUARDIAN_SRC" ] || { echo "ОШИБКА: не найден $GUARDIAN_SRC" >&2; exit 1; }
install -m 755 "$GUARDIAN_SRC" "$HOME/.local/bin/opencode-guardian.sh"
echo "OK: $HOME/.local/bin/opencode-guardian.sh"

if command -v crontab >/dev/null 2>&1; then
  ( crontab -l 2>/dev/null | grep -v 'opencode-guardian.sh' || true
    echo "@reboot $HOME/.local/bin/opencode-guardian.sh >> $HOME/.opencode-guardian-cron.log 2>&1"
  ) | crontab - && echo "OK: задача cron @reboot" \
    || echo "ПРЕДУПРЕЖДЕНИЕ: crontab не принял задачу (не критично)"
else
  echo "crontab недоступен — пропускаю (не критично)"
fi

BASHRC="$HOME/.bashrc"
MARK_BEGIN="# >>> opencode-guardian >>>"
MARK_END="# <<< opencode-guardian <<<"
if [ -f "$BASHRC" ] && ! grep -qF "$MARK_BEGIN" "$BASHRC"; then
  {
    echo "$MARK_BEGIN"
    echo '[ -x "$HOME/.local/bin/opencode-guardian.sh" ] && "$HOME/.local/bin/opencode-guardian.sh" >/dev/null 2>&1 &'
    echo "$MARK_END"
  } >> "$BASHRC"
  echo "OK: хук добавлен в ~/.bashrc"
else
  echo "$HOME/.bashrc: хук уже есть или файл недоступен"
fi

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/opencode-guardian.service" <<'UNIT'
[Unit]
Description=OpenCode server guardian (Codespace)
After=network.target

[Service]
Type=oneshot
ExecStart=%h/.local/bin/opencode-guardian.sh
RemainAfterExit=yes

[Install]
WantedBy=default.target
UNIT
  systemctl --user daemon-reload 2>/dev/null && \
  systemctl --user enable --now opencode-guardian.service 2>/dev/null && \
  echo "OK: systemd user-сервис включён" || echo "systemd user-сервис не включился (не критично)"
else
  echo "systemd --user недоступен — пропускаю (не критично)"
fi

echo
echo "=== 4. Запуск OpenCode с паролем ==="
GUARDIAN_ARGS=()
if [ -n "$PASSWORD_FILE" ]; then
  [ -f "$PASSWORD_FILE" ] || { echo "ОШИБКА: нет файла пароля $PASSWORD_FILE" >&2; exit 1; }
  GUARDIAN_ARGS=(--password-file "$PASSWORD_FILE")
fi
# Ошибка guardian останавливает скрипт (set -e); файл пароля удалит trap.
"$HOME/.local/bin/opencode-guardian.sh" "${GUARDIAN_ARGS[@]}"

echo
echo "=== 5. Локальная проверка защиты API (до открытия порта) ==="
# Пароль здесь не нужен: проверяем только отказ без пароля (401).
# Проверка с паролем выполняется workflow снаружи, после открытия порта.
CHECK_ATTEMPTS=3 CHECK_DELAY=3 bash "$CHECK_SRC" "http://127.0.0.1:$PORT" local
echo "OK: локально все эндпоинты без пароля отвечают 401"
echo
echo "Порт НЕ открыт. Публичность выставит workflow после внешней проверки."
