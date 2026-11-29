#!/usr/bin/env bash
# =============================================================================
# remote-apply.sh — запускается ИЗ АГЕНТА (не в Codespace) через GitHub CLI.
# Управляет существующим Codespace "special halibut" удалённо:
#   1) показывает состояние Codespace;
#   2) делает порт 4096 публичным (защита — Basic auth самого OpenCode);
#   3) копирует скрипты настройки в Codespace;
#   4) применяет настройку (автозапуск + пароль + проверки);
#   5) при необходимости выставляет idle-таймаут.
#
# Использование:
#   scripts/remote-apply.sh                 # без смены пароля (генерируется внутри)
#   scripts/remote-apply.sh /path/pw.txt    # сменить пароль на первую строку файла
# =============================================================================
set -euo pipefail

CS_NAME="${CODESPACE_NAME:-special-halibut-777qqxv64w662xqgv}"
PORT="${OPENCODE_PORT:-4096}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PW_FILE="${1:-}"

echo "=== 0. Проверка доступа токена к Codespace ==="
gh codespace list 2>&1 | head -5 || true
if ! gh api "/user/codespaces/$CS_NAME" >/dev/null 2>&1; then
  echo "ОШИБКА: текущий токен не имеет доступа к Codespace '$CS_NAME'."
  echo "Нужно расширить права подключённого GitHub (см. docs/opencode-mobile-runbook.md)."
  exit 1
fi

echo
echo "=== 1. Состояние Codespace ==="
gh api "/user/codespaces/$CS_NAME" \
  --jq '{name: .name, state: .state, machine: .machine.display_name, idle_timeout_minutes, retention_period_minutes, updated_at}'

STATE="$(gh api "/user/codespaces/$CS_NAME" --jq .state)"
if [ "$STATE" != "Available" ]; then
  echo "Codespace в состоянии '$STATE' — пробую запустить..."
  gh api -X POST "/user/codespaces/$CS_NAME/start" >/dev/null || true
  for _ in $(seq 1 60); do
    STATE="$(gh api "/user/codespaces/$CS_NAME" --jq .state)"
    [ "$STATE" = "Available" ] && break
    echo "  состояние: $STATE ..."
    sleep 10
  done
  echo "Состояние: $STATE"
fi

echo
echo "=== 2. Порт $PORT → public (защита: Basic auth OpenCode поверх HTTPS) ==="
gh api -X PATCH "/user/codespaces/$CS_NAME/ports/$PORT" -f visibility=public \
  --jq '{port: .port, visibility: .visibility}' || \
  echo "ПРЕДУПРЕЖДЕНИЕ: не удалось сменить видимость порта"

echo
echo "=== 3. Копирование скриптов настройки в Codespace ==="
tar czf - -C "$REPO_ROOT" scripts/opencode-guardian.sh scripts/codespace-apply.sh | \
  gh codespace ssh -c "$CS_NAME" -- 'mkdir -p /tmp/oc-setup && tar xzf - -C /tmp/oc-setup && echo "OK: скрипты скопированы"'
gh codespace ssh -c "$CS_NAME" -- 'chmod +x /tmp/oc-setup/scripts/*.sh'

echo
echo "=== 4. Применение настройки внутри Codespace ==="
EXTRA_ARGS=""
if [ -n "$PW_FILE" ]; then
  gh codespace cp "$PW_FILE" "$CS_NAME:/home/user/.config/.pw-in"
  EXTRA_ARGS="--password-file /home/user/.config/.pw-in"
  echo "(файл пароля передан, будет удалён внутри после применения)"
fi
# shellcheck disable=SC2086
gh codespace ssh -c "$CS_NAME" -- "bash /tmp/oc-setup/scripts/codespace-apply.sh $EXTRA_ARGS"

echo
echo "=== 5. Рекомендуемые параметры автосохранения соединения ==="
# idle 60 мин (мобильное соединение переживает паузы), хранение остановленного 30 дней
gh api -X PATCH "/user/codespaces/$CS_NAME" \
  -f idle_timeout_minutes=60 -F retention_period_minutes=43200 \
  --jq '{idle_timeout_minutes, retention_period_minutes}' 2>/dev/null || \
  echo "(параметры idle/retention не применились — не критично)"

echo
echo "ГОТОВО. Проверьте подключение из приложения на iPhone:"
echo "  URL:      https://${CS_NAME}-${PORT}.app.github.dev"
echo "  Пользователь: opencode"
echo "  Пароль:   см. способ доставки, выбранный в плане (docs/opencode-mobile-runbook.md)"
