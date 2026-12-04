#!/usr/bin/env bash
# =============================================================================
# check-api.sh — проверка защиты API OpenCode.
#
# Использование:
#   check-api.sh BASE_URL local      # без пароля: все эндпоинты -> 401;
#                                    # если OPENCODE_SERVER_PASSWORD задан — ещё и с паролем: JSON 200
#   check-api.sh BASE_URL external   # без пароля -> 401 на всех эндпоинтах,
#                                    # с паролем -> 200 и JSON на /global/health
#
# Пароль для режима external берётся из переменной окружения
# OPENCODE_SERVER_PASSWORD и передаётся curl через stdin (-K -), не в аргументах.
# Переменные CHECK_ATTEMPTS (по умолчанию 1) и CHECK_DELAY (сек, по умолчанию 5)
# задают повторы — нужны, пока публичный порт «прогревается».
# Код возврата: 0 — все проверки пройдены, иначе 1.
# =============================================================================
set -euo pipefail

BASE="${1:?usage: check-api.sh BASE_URL local|external}"
MODE="${2:?usage: check-api.sh BASE_URL local|external}"
BASE="${BASE%/}"
ATTEMPTS="${CHECK_ATTEMPTS:-1}"
DELAY="${CHECK_DELAY:-5}"
ENDPOINTS="/global/health /session /event /file /doc /config /project /path /find /agent /skill"

case "$MODE" in local|external) ;; *) echo "режим: local|external" >&2; exit 2 ;; esac

TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT

check_noauth() {
  local ep code bad=0
  for ep in $ENDPOINTS; do
    code="$(curl -s -o "$TMP" -w '%{http_code}' -m 15 "$BASE$ep")" || code=000
    echo "без пароля  $ep -> HTTP $code"
    [ "$code" = "401" ] || bad=1
  done
  return $bad
}

check_auth() {
  local code
  if [ -z "${OPENCODE_SERVER_PASSWORD:-}" ]; then
    echo "с паролем: переменная OPENCODE_SERVER_PASSWORD пуста"
    return 1
  fi
  code="$(printf 'user = "opencode:%s"\n' "$OPENCODE_SERVER_PASSWORD" \
    | curl -s -K - -o "$TMP" -w '%{http_code}' -m 15 "$BASE/global/health")" || code=000
  echo "с паролем   /global/health -> HTTP $code"
  [ "$code" = "200" ] && head -c1 "$TMP" | grep -q '{'
}

run_once() {
  local rc=0
  check_noauth || rc=1
  # С паролем проверяем в режиме external всегда, в режиме local — если пароль задан
  if [ "$MODE" = "external" ] || [ -n "${OPENCODE_SERVER_PASSWORD:-}" ]; then
    check_auth || rc=1
  fi
  return $rc
}

for i in $(seq 1 "$ATTEMPTS"); do
  echo "--- попытка $i из $ATTEMPTS ($MODE: $BASE)"
  if run_once; then
    echo "OK: проверка защиты API пройдена ($MODE)"
    exit 0
  fi
  [ "$i" -lt "$ATTEMPTS" ] && sleep "$DELAY"
done

echo "ОШИБКА: проверка защиты API не пройдена ($MODE)" >&2
exit 1
