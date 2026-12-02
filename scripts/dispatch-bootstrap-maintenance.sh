#!/usr/bin/env bash
set -euo pipefail
umask 077
case "${OPERATION:?}" in
  apply) test "${APPROVAL:-}" = I-APPROVE-OPENCODE-BOOTSTRAP-46990012307 ;;
  rollback) test "${APPROVAL:-}" = I-APPROVE-OPENCODE-BOOTSTRAP-ROLLBACK
    [[ "${BACKUP_RUN_ID:-}" =~ ^[0-9]{1,20}$ ]] ;;
  *) exit 2 ;;
esac
[[ "$GITHUB_RUN_ID" =~ ^[0-9]{1,20}$ ]]
source_dir="$(cd "$(dirname "$0")" && pwd)"
# Starting this existing Codespace is permitted only after the explicit installation approval above.
bash "$source_dir/codespace-control.sh" ensure-available
bash "$source_dir/codespace-control.sh" ssh-ready
ports="$(gh codespace ports -c "$CODESPACE_NAME" --json sourcePort,visibility)"
jq -e 'type=="array" and all(.[] | select(.sourcePort==4096 or .sourcePort==4097); .visibility=="private")' <<< "$ports" >/dev/null
input="$(mktemp -d)"
trap 'rm -rf -- "$input"' EXIT
cp "$source_dir"/{opencode-bootstrap-maintenance,opencode-admission-fence,opencode-codespace-rollout,opencode-binary-maintenance,opencode-state-audit}.py "$input/"
if [ "$OPERATION" = apply ]; then
  cp "$RUNNER_TEMP/opencode-selected-package/opencode" "$input/opencode"
  echo "938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478  $input/opencode" | sha256sum --check
fi
jq -n --arg operation "$OPERATION" --arg approval "$APPROVAL" --arg run_id "$GITHUB_RUN_ID" \
  --arg backup_run_id "${BACKUP_RUN_ID:-}" '{operation:$operation,approval:$approval,run_id:$run_id,backup_run_id:$backup_run_id}' > "$input/request.json"
cat > "$input/run.sh" <<'SH'
set -eu
exec python3 -B "$1/opencode-bootstrap-maintenance.py" worker "$1/request.json"
SH
# Keep controller source and journal after SSH/Actions exit, including keeper recovery.
tar -C "$input" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- \
  "set -eu; umask 077; root=\"\$HOME/.local/state/opencode-bootstrap-inputs\"; python3 -c 'import os,sys,stat,pathlib; p=pathlib.Path(sys.argv[1]); p.mkdir(mode=0o700,exist_ok=True); s=p.lstat(); assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode & 0o077 and not p.is_symlink()' \"\$root\"; directory=\"\$root/$GITHUB_RUN_ID\"; mkdir -m 700 \"\$directory\"; tar -xf - -C \"\$directory\"; setsid -f bash \"\$directory/run.sh\" \"\$directory\" </dev/null >\"\$directory/worker.log\" 2>&1"
for _ in $(seq 1 90); do
  if result="$(timeout 20 gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - result "$GITHUB_RUN_ID" < "$source_dir/opencode-codespace-rollout.py")"; then
    record="$(tail -n 1 <<< "$result")"
    status="$(jq -er .status <<< "$record" 2>/dev/null || true)"
    case "$status" in
      passed|rolled-back|blocked-or-rolled-back)
        echo "$record" | tee -a "$GITHUB_STEP_SUMMARY"
        test "$status" = passed
        exit ;;
    esac
  fi
  sleep 5
done
echo "::error::No final controller result. Inspect the durable journal before retrying; no second installation dispatched."
exit 1
