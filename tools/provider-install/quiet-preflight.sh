#!/usr/bin/env bash
# Same accepted quiet-observer protocol: source guards run after SSH disconnects.
set -euo pipefail
umask 077
sources="${1:?}";label="${2:?}"
[[ "${GITHUB_RUN_ID:?}" =~ ^[0-9]{1,20}$ ]]
case "$label" in before-archive|before-apply);; *) exit 2;; esac
[[ "${CODESPACE_NAME:?}" = special-halibut-777qqxv64w662xqgv ]]
source_dir="$(cd "$(dirname "$0")" && pwd)"
input="$(mktemp -d)";trap 'rm -rf -- "$input"' EXIT
cp "$sources/"*.py "$input/";cp "$source_dir/quiet_check.py" "$input/"
operation="$GITHUB_RUN_ID-$label"
tar -C "$input" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- \
 "set -eu; umask 077; root=\"\$HOME/.local/state/opencode-provider-checks\"; python3 -c 'import os,sys,stat,pathlib; p=pathlib.Path(sys.argv[1]); p.mkdir(mode=0o700,exist_ok=True); s=p.lstat(); assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode & 0o077 and not p.is_symlink()' \"\$root\"; directory=\"\$root/$operation\"; mkdir -m 700 \"\$directory\"; tar -xf - -C \"\$directory\"; python3 -B \"\$directory/quiet_check.py\" launch \"\$directory\""
# Runner-only wait; no SSH, HTTP or Codespace keepalive during the actual check.
for quiet_tick in $(seq 1 2); do sleep 5; done
# An incomplete check fails closed, with its bounded worker and evidence retained.
gh codespace ssh -c "$CODESPACE_NAME" -- \
 "set -eu; directory=\"\$HOME/.local/state/opencode-provider-checks/$operation\"; python3 -B \"\$directory/quiet_check.py\" read \"\$directory\""
