#!/usr/bin/env bash
set -euo pipefail
umask 077
test "${APPROVAL:-}" = I-APPROVE-OPENCODE-MANAGED-TRANSITION-46990012307
[[ "$GITHUB_RUN_ID" =~ ^[0-9]{1,20}$ ]]
bash scripts/codespace-control.sh ensure-available
bash scripts/codespace-control.sh ssh-ready
ports="$(gh codespace ports -c "$CODESPACE_NAME" --json sourcePort,visibility)"
jq -e 'type=="array" and all(.[] | select(.sourcePort==4096 or .sourcePort==4097); .visibility=="private")' <<< "$ports" >/dev/null
folder="$RUNNER_TEMP/transition-input"
mkdir -p "$folder"
cp scripts/opencode-managed-transition.py scripts/opencode-bootstrap-maintenance.py "$folder/"
for name in opencode-bootstrap-maintenance opencode-admission-fence opencode-codespace-rollout opencode-binary-maintenance opencode-state-audit; do
  dest="$name.py"; [ "$name" != opencode-bootstrap-maintenance ] || dest=opencode-bootstrap-approved.py
  gh api "repos/$GITHUB_REPOSITORY/contents/scripts/$name.py?ref=5715903740a571f8b1fe2452b09d768cd6c5f378" --jq .content | base64 -d > "$folder/$dest"
done
cp scripts/opencode-admission-fence.py "$folder/"
jq -n --arg approval "$APPROVAL" --arg run_id "$GITHUB_RUN_ID" '{approval:$approval,run_id:$run_id}' > "$folder/request.json"
cat > "$folder/run.sh" <<'SH'
set -eu
exec python3 -B "$1/opencode-managed-transition.py" worker "$1/request.json"
SH
tar -C "$folder" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- \
 "set -eu; umask 077; root=\"\$HOME/.local/state/opencode-managed-inputs\"; mkdir -p \"\$root\"; test ! -L \"\$root\"; directory=\"\$root/$GITHUB_RUN_ID\"; mkdir -m 700 \"\$directory\"; tar -xf - -C \"\$directory\"; setsid -f bash \"\$directory/run.sh\" \"\$directory\" </dev/null >\"\$directory/worker.log\" 2>&1"
for _ in $(seq 1 90); do
 if result="$(timeout 20 gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - result "$GITHUB_RUN_ID" < "$folder/opencode-codespace-rollout.py")"; then
  record="$(tail -n1 <<< "$result")";status="$(jq -er .status <<< "$record" 2>/dev/null || true)"
  case "$status" in
   passed|rolled-back|blocked-or-rolled-back)
    echo "$record" | tee -a "$GITHUB_STEP_SUMMARY"
    test "$status" = passed;exit ;;
  esac
 fi
 sleep 5
done
echo '::error::Managed transition result not confirmed; inspect the durable journal before retrying.'
exit 1
