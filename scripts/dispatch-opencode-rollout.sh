#!/usr/bin/env bash
set -euo pipefail
umask 077

request="${MODE:?Maintenance mode required}"
case "$request" in
  check|backup|secure-guardian|recover-services|enable-antigravity-remote-control|check-antigravity-remote-control) ;;
  apply) test "${APPROVAL:-}" = I-APPROVE-OPENCODE-APPLY ;;
  rollback) test "${APPROVAL:-}" = I-APPROVE-OPENCODE-ROLLBACK ;;
  *) exit 2 ;;
esac
[[ "$GITHUB_RUN_ID" =~ ^[0-9]{1,20}$ ]]
jq -e 'type=="array" and all(.[]; type=="string" and startswith("/"))' <<< "$MEMORY_PATHS" >/dev/null
state="$(gh api "/user/codespaces/$CODESPACE_NAME" --jq .state)"
echo "Existing Codespace state: $state"
if [ "$state" != Available ]; then
  echo "::error::Codespace state is $state; this workflow requires an already running Codespace."
  exit 1
fi
source_dir="$(cd "$(dirname "$0")" && pwd)"
ports_private() {
  local ports
  ports="$(gh codespace ports -c "$CODESPACE_NAME" --json sourcePort,visibility)"
  if ! jq -e 'type == "array" and
       ([.[] | select(.sourcePort == 4096 or .sourcePort == 4097)] | all(.[]; .visibility == "private"))' \
      <<< "$ports" >/dev/null; then
    echo "::error::Maintenance requires ports 4096 and 4097 to be private or absent."
    return 1
  fi
}
if [ "$request" = check ]; then
  if [ -n "${BACKUP_RUN_ID:-}" ]; then
    [[ "$BACKUP_RUN_ID" =~ ^[0-9]{1,20}$ ]]
    gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - result "$BACKUP_RUN_ID" \
      < "$source_dir/opencode-codespace-rollout.py" | tee -a "$GITHUB_STEP_SUMMARY"
  fi
  # Pass the JSON through stdin as a Python literal; it is never interpolated into a remote shell command.
  python3 - "$MEMORY_PATHS" "$source_dir/opencode-codespace-rollout.py" <<'PY' \
      | gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - check | tee -a "$GITHUB_STEP_SUMMARY"
import pathlib, sys
print("import sys; sys.argv.append(" + repr(sys.argv[1]) + ")")
print(pathlib.Path(sys.argv[2]).read_text())
PY
  exit 0
fi
if [ "$request" = backup ]; then
  ports_private
  [[ "$GITHUB_RUN_ID" =~ ^[0-9]{1,20}$ ]]
  input="$(mktemp -d)"
  trap 'rm -rf -- "$input"' EXIT
  cp "$source_dir"/{backup-opencode-instance,opencode-codespace-rollout}.py "$input/"
  tar -C "$input" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- \
    "set -eu; umask 077; directory=\$(mktemp -d); trap 'rm -rf -- \"\$directory\"' EXIT; tar -xf - -C \"\$directory\"; python3 -B \"\$directory/backup-opencode-instance.py\" $GITHUB_RUN_ID"
  exit 0
fi
if [ "$request" = secure-guardian ]; then
  ports_private
  [[ "${BACKUP_RUN_ID:-}" =~ ^[0-9]{1,20}$ ]]
  input="$(mktemp -d)"
  trap 'rm -rf -- "$input"' EXIT
  cp "$source_dir/secure-omniroute-guardian.py" "$input/"
  tar -C "$input" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- \
    "set -eu; umask 077; directory=\$(mktemp -d); trap 'rm -rf -- \"\$directory\"' EXIT; tar -xf - -C \"\$directory\"; python3 -B \"\$directory/secure-omniroute-guardian.py\" $BACKUP_RUN_ID"
  exit 0
fi
if [ "$request" = recover-services ]; then
  ports_private
  [[ "${OMNIROUTE_GUARDIAN_SHA256:-}" =~ ^[0-9a-f]{64}$ ]]
  ports="$(gh codespace ports -c "$CODESPACE_NAME" --json sourcePort,visibility)"
  jq -e 'type=="array" and all(.[] | select(.sourcePort==20128 or .sourcePort==3001); .visibility=="private")' \
    <<< "$ports" >/dev/null || { echo "::error::OmniRoute and FreeLLMAPI ports must remain private or absent."; exit 1; }
  python3 - "$OMNIROUTE_GUARDIAN_SHA256" "$source_dir/restore-omniroute.py" <<'PY' \
      | gh codespace ssh -c "$CODESPACE_NAME" -- python3 - | tee -a "$GITHUB_STEP_SUMMARY"
import pathlib, sys
print("import sys; sys.argv.append(" + repr(sys.argv[1]) + ")")
print(pathlib.Path(sys.argv[2]).read_text())
PY
  python3 - "$source_dir/check-freellmapi.py" <<'PY' \
      | gh codespace ssh -c "$CODESPACE_NAME" -- python3 - | tee -a "$GITHUB_STEP_SUMMARY"
import pathlib, sys
print(pathlib.Path(sys.argv[1]).read_text())
PY
  exit 0
fi
if [ "$request" = check-antigravity-remote-control ]; then
  python3 - "$source_dir/check-antigravity-remote-control.py" "${ACCOUNT_PUBLIC_KEY:-}" <<'PY' | gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B -
import pathlib, sys
if sys.argv[2]:
    print("import sys; sys.argv = ['identity-check', " + repr(sys.argv[2]) + "]")
print(pathlib.Path(sys.argv[1]).read_text())
PY
  exit 0
fi
if [ "$request" = enable-antigravity-remote-control ]; then
  ports_private
  input="$(mktemp -d)"
  trap 'rm -rf -- "$input"' EXIT
  cp "$source_dir/enable-antigravity-remote-control.py" "$input/"
  tar -C "$input" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- \
    'set -eu; umask 077; directory=$(mktemp -d); trap '\''rm -rf -- "$directory"'\'' EXIT; tar -xf - -C "$directory"; python3 -B "$directory/enable-antigravity-remote-control.py"'
  exit 0
fi
ports_private

input="$(mktemp -d)"
trap 'rm -rf -- "$input"' EXIT
cp "$source_dir"/{opencode-codespace-rollout,opencode-binary-maintenance,opencode-state-audit}.py "$input/"
if [ "$request" = apply ]; then
  [[ "${PACKAGE_SHA256:-}" =~ ^[0-9a-f]{64}$ ]]
  cp "$RUNNER_TEMP/opencode-selected-package/opencode" "$input/opencode"
  printf '%s  %s\n' "$PACKAGE_SHA256" "$input/opencode" | sha256sum --check
else
  [[ "${BACKUP_RUN_ID:-}" =~ ^[0-9]{1,20}$ ]]
fi
jq -n --arg mode "$request" --arg run_id "$GITHUB_RUN_ID" --arg sha256 "${PACKAGE_SHA256:-}" \
  --arg backup_run_id "${BACKUP_RUN_ID:-}" --argjson memory_paths "$MEMORY_PATHS" \
  '{mode:$mode,run_id:$run_id,sha256:$sha256,backup_run_id:$backup_run_id,memory_paths:$memory_paths}' > "$input/request.json"
cat > "$input/run.sh" <<'SH'
set -eu
folder="$1"
trap 'rm -rf -- "$folder"' EXIT
python3 -B "$folder/opencode-codespace-rollout.py" worker "$folder/request.json"
SH
tar -C "$input" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- '
  set -eu
  umask 077
  directory=$(mktemp -d)
  tar -xf - -C "$directory"
  setsid -f bash "$directory/run.sh" "$directory" </dev/null >/dev/null 2>&1
'

for _ in $(seq 1 72); do
  if result="$(timeout 20 gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - result "$GITHUB_RUN_ID" \
      < "$source_dir/opencode-codespace-rollout.py")"; then
    record="$(tail -n 1 <<< "$result")"
    status="$(jq -er .status <<< "$record" 2>/dev/null || true)"
    case "$status" in
      passed|rolled-back|blocked|recovery-needed)
        jq -r '"Maintenance run " + .status + ": " + .detail + (if .sha256 then " (" + .sha256 + ")" else "" end)' \
          <<< "$record" | tee -a "$GITHUB_STEP_SUMMARY"
        ports_private
        test "$status" = passed
        exit
        ;;
    esac
  fi
  sleep 5
done
echo "::error::The Codespace did not confirm the maintenance result. Check the durable rollout record before repeating."
exit 1
