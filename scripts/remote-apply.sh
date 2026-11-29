#!/usr/bin/env bash
# =============================================================================
# remote-apply.sh — ТОЛЬКО ЧТЕНИЕ состояния Codespace из агента/терминала.
#
# Раньше этот скрипт открывал порт 4096 до установки пароля. Это исправлено:
# все изменения (запуск, пароль, проверки, открытие порта, откат) выполняет
# workflow .github/workflows/opencode-codespace.yml в правильном порядке.
#
# Использование:
#   scripts/remote-apply.sh          # показать состояние Codespace и порты
# Для применения настройки используйте workflow (Actions → opencode-codespace).
# =============================================================================
set -euo pipefail

CS_NAME="${CODESPACE_NAME:-special-halibut-777qqxv64w662xqgv}"

echo "=== Состояние Codespace $CS_NAME (только чтение) ==="
gh api "/user/codespaces/$CS_NAME" \
  --jq '{name, state, machine: .machine.display_name, idle_timeout_minutes, retention_period_minutes}'

echo
echo "=== Порты (только чтение) ==="
gh codespace ports -c "$CS_NAME"

echo
echo "Изменения вносить через workflow opencode-codespace (Actions → Run workflow)."
