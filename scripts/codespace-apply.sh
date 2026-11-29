#!/usr/bin/env bash
# =============================================================================
# codespace-apply.sh — выполняется ВНУТРИ Codespace "special halibut".
# Запускается удалённо:  gh codespace ssh ... -- bash /tmp/oc-setup/scripts/codespace-apply.sh
# или из GitHub Actions (workflow opencode-codespace.yml).
#
# Делает:
#   0) диагностика (версия opencode, что запущено, где данные);
#   1) резервную копию конфигурации и данных OpenCode (локально, chmod 600);
#   2) установку guardian-скрипта в ~/.local/bin/opencode-guardian.sh;
#   3) хуки автозапуска (cron @reboot, ~/.bashrc, systemd --user — что доступно);
#   4) запуск/перезапуск OpenCode с паролем (из --password-file или окружения);
#   5) проверку результата: JSON с паролем, отказ без пароля (если auth есть).
#
# Безопасность данных: сессии, модели, Skills, MCP и проекты НЕ изменяются.
# Скрипт идемпотентен — можно запускать многократно.
# =============================================================================
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
GUARDIAN_SRC="$SCRIPT_DIR/opencode-guardian.sh"
PASSWORD_FILE=""
PORT="${OPENCODE_PORT:-4096}"

while [ $# -gt 0 ]; do
  case "$1" in
    --password-file) PASSWORD_FILE="${2:-}"; shift 2 ;;
    --port) PORT="${2:-4096}"; shift 2 ;;
    *) echo "Неизвестный аргумент: $1" >&2; exit 2 ;;
  esac
done

echo "=== 1. Диагностика ==="
echo "Пользователь: $(whoami)  Дом: $HOME  Дата: $(date -u +%FT%TZ)"
if command -v opencode >/dev/null 2>&1; then
  echo "opencode: $(command -v opencode)  версия: $(opencode --version 2>/dev/null || echo 'н/д')"
else
  echo "opencode: НЕ НАЙДЕН в PATH"
  ls "$HOME/.opencode/bin" "$HOME/.local/bin" 2>/dev/null | head -20 || true
fi
echo "--- запущенные процессы opencode ---"
ps aux | grep -i '[o]pencode' || echo "(нет)"
echo "--- каталоги данных OpenCode ---"
for d in "$HOME/.config/opencode" "$HOME/.local/share/opencode" "$HOME/.opencode"; do
  if [ -d "$d" ]; then echo "есть: $d ($(du -sh "$d" 2>/dev/null | cut -f1))"; fi
done
echo "--- порт $PORT ---"
(ss -ltnp 2>/dev/null || netstat -ltnp 2>/dev/null || true) | grep ":$PORT" || echo "(ничего не слушает)"

echo
echo "=== 2. Резервная копия (локально, не в git) ==="
BACKUP_DIR="$HOME/opencode-backups"
mkdir -p "$BACKUP_DIR"
TS="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_FILE="$BACKUP_DIR/opencode-data-$TS.tar.gz"
TAR_SOURCES=""
for d in .config/opencode .local/share/opencode .opencode .config/opencode-server.env; do
  if [ -e "$HOME/$d" ]; then TAR_SOURCES="$TAR_SOURCES $d"; fi
done
if [ -n "$TAR_SOURCES" ]; then
  # shellcheck disable=SC2086
  tar czf "$BACKUP_FILE" -C "$HOME" $TAR_SOURCES 2>/dev/null && \
    chmod 600 "$BACKUP_FILE" && \
    echo "OK: резервная копия $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"
else
  echo "Данные OpenCode не найдены — копировать нечего"
fi

echo
echo "=== 3. Установка guardian и хуков автозапуска ==="
[ -f "$GUARDIAN_SRC" ] || { echo "ОШИБКА: не найден $GUARDIAN_SRC" >&2; exit 1; }
install -m 755 "$GUARDIAN_SRC" "$HOME/.local/bin/opencode-guardian.sh"
echo "OK: $HOME/.local/bin/opencode-guardian.sh"

# 3a) cron @reboot (если cron доступен в контейнере)
if command -v crontab >/dev/null 2>&1; then
  ( crontab -l 2>/dev/null | grep -v 'opencode-guardian.sh' || true; \
    echo "@reboot $HOME/.local/bin/opencode-guardian.sh >> $HOME/.opencode-guardian-cron.log 2>&1" \
  ) | crontab - && echo "OK: добавлена задача cron @reboot" \
    || echo "ПРЕДУПРЕЖДЕНИЕ: crontab не принял задачу"
else
  echo "crontab недоступен — пропускаю (не критично)"
fi

# 3b) ~/.bashrc — срабатывает при открытии терминала/интерактивном входе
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
  echo "~/.bashrc: хук уже есть или файл недоступен"
fi

# 3c) systemd --user service (если systemd доступен)
if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/opencode-guardian.service" <<UNIT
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
GUARDIAN_ARGS=""
if [ -n "$PASSWORD_FILE" ]; then
  [ -f "$PASSWORD_FILE" ] || { echo "ОШИБКА: нет файла пароля $PASSWORD_FILE" >&2; exit 1; }
  GUARDIAN_ARGS="--password-file $PASSWORD_FILE"
fi
# shellcheck disable=SC2086
"$HOME/.local/bin/opencode-guardian.sh" $GUARDIAN_ARGS || exit 1

# Безопасно удаляем переданный файл пароля
if [ -n "$PASSWORD_FILE" ] && [ -f "$PASSWORD_FILE" ]; then
  shred -u "$PASSWORD_FILE" 2>/dev/null || rm -f "$PASSWORD_FILE"
fi

echo
echo "=== 5. Проверка результата (реальные запросы) ==="
# подтягиваем пароль из env-файла
if [ -f "$HOME/.config/opencode-server.env" ]; then
  # shellcheck disable=SC1090
  . "$HOME/.config/opencode-server.env"
fi
PUBLIC_URL="https://$(echo "${CODESPACE_NAME:-special-halibut-777qqxv64w662xqgv}")-${PORT}.app.github.dev"

echo "--- localhost:$PORT/global/health с паролем ---"
curl -sS -m 10 -u "opencode:${OPENCODE_SERVER_PASSWORD}" "http://127.0.0.1:${PORT}/global/health" | head -c 300; echo

echo "--- $PUBLIC_URL/global/health БЕЗ пароля (ожидается отказ 401/403 или стена) ---"
CODE_NOAUTH=$(curl -sS -m 10 -o /tmp/oc-noauth.out -w '%{http_code}' "$PUBLIC_URL/global/health" || echo "err")
echo "HTTP $CODE_NOAUTH"; head -c 200 /tmp/oc-noauth.out; echo

echo "--- $PUBLIC_URL/global/health С паролем (ожидается JSON и код 200) ---"
CODE_AUTH=$(curl -sS -m 10 -o /tmp/oc-auth.out -w '%{http_code}' \
  -u "opencode:${OPENCODE_SERVER_PASSWORD}" "$PUBLIC_URL/global/health" || echo "err")
echo "HTTP $CODE_AUTH"; head -c 300 /tmp/oc-auth.out; echo

if [ "$CODE_AUTH" = "200" ] && head -c1 /tmp/oc-auth.out | grep -q '{'; then
  echo
  echo "ИТОГ: OK — публичный URL отдаёт JSON с паролем. Подключение мобильного приложения возможно."
else
  echo
  echo "ИТОГ: проверка по публичному URL не прошла (HTTP $CODE_AUTH)."
  echo "Возможные причины: порт ещё private (нужен PATCH visibility), Codespace перезапускается,"
  echo "или URL ещё не проброшен. Запустите скрипт повторно через 1–2 минуты."
fi
