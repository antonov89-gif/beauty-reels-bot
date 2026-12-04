#!/usr/bin/env bash
# Existing recovery entrypoint: coordinate the existing guardians once per start.
set -euo pipefail
umask 077
for runtime in "$HOME/nvm/current/bin" "$HOME/.nvm/current/bin"; do
  if [ -x "$runtime/node" ]; then export PATH="$runtime:$PATH"; break; fi
done
state="$HOME/.local/state/opencode-startup"
mkdir -p "$state"
exec 8>>"$state/startup.lock"
flock -n 8 || exit 0
guardian="$HOME/.local/bin/opencode-guardian.sh"
[ -f "$guardian" ] && [ ! -L "$guardian" ] && [ -O "$guardian" ] && [ -x "$guardian" ]
( exec 8>&-; "$guardian" )
for component in freellmapi omniroute; do
  guardian="$HOME/.local/bin/$component-guardian.sh"
  [ -f "$guardian" ] && [ ! -L "$guardian" ] && [ -O "$guardian" ] && [ -x "$guardian" ] || continue
  if [ "$component" = freellmapi ]; then
    env_file="$HOME/youtube-factory/vendor/freellmapi/.env"
    [ -f "$env_file" ] && [ ! -L "$env_file" ] && [ -O "$env_file" ] || { echo "FreeLLMAPI saved environment missing; no credentials generated" >&2; continue; }
    /bin/bash -c 'set -a; . "$1"; test -n "${ENCRYPTION_KEY:-}"' check "$env_file" || { echo "FreeLLMAPI encryption key missing; no credentials generated" >&2; continue; }
  fi
  ( exec 8>&-; "$guardian" ) >>"$state/$component.log" 2>&1 || printf '%s existing guardian failed; inspect private log\n' "$component" >&2
done
