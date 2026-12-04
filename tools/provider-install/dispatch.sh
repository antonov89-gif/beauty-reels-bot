#!/usr/bin/env bash
# Narrow transport adapter to the existing reviewed transaction. Never resumes a host.
set -euo pipefail
umask 077
[[ "${GITHUB_RUN_ID:?}" =~ ^[0-9]{1,20}$ ]]
[[ "${CODESPACE_NAME:?}" = special-halibut-777qqxv64w662xqgv ]]
test "${APPROVAL:-}" = I-APPROVE-OPENCODE-PROVIDER-47318627591
source_dir="$(cd "$(dirname "$0")" && pwd)"
test -d "${STAGED_DIR:?}"
test -f "${CANDIDATE_DIR:?}/opencode"
printf '%s  %s\n' f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf "$CANDIDATE_DIR/opencode" | sha256sum -c -
record="$(gh api "/user/codespaces/$CODESPACE_NAME")"
test "$(jq -r .billable_owner.login <<< "$record")" = antonov89-gif
test "$(jq -r .state <<< "$record")" = Available
# No ensure-available/start/stop/restart or change to spending limits.
bash scripts/codespace-control.sh ssh-ready
gh codespace ports -c "$CODESPACE_NAME" --json sourcePort,visibility |
  jq -e 'all(.[]|select(.sourcePort==4096 or .sourcePort==4097 or .sourcePort==3001 or .sourcePort==20128);.visibility=="private")' >/dev/null
# Small sources and all recovery evidence persist on disk across SSH/Actions exit.
input="$(mktemp -d)"
trap 'rm -rf -- "$input"' EXIT
cp "$STAGED_DIR/"*.py "$input/"
cp "$source_dir/ram_input.py" "$input/"
cp "$CANDIDATE_DIR/"{provenance.json,SOURCE_MANIFEST.json,regression-summary.json,attestation.sigstore.json} "$input/"
# Refuse replay before transferring even the new temporary input ELF.
tar -C "$input" -cf - . | gh codespace ssh -c "$CODESPACE_NAME" -- \
  "set -eu; umask 077; root=\"\$HOME/.local/state/opencode-provider-inputs\"; python3 -c 'import os,sys,stat,pathlib; p=pathlib.Path(sys.argv[1]); p.mkdir(mode=0o700,exist_ok=True); s=p.lstat(); assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode & 0o077 and not p.is_symlink()' \"\$root\"; directory=\"\$root/$GITHUB_RUN_ID\"; mkdir -m 700 \"\$directory\"; tar -xf - -C \"\$directory\"; python3 -B \"\$directory/opencode-bootstrap-maintenance.py\" check >\"\$directory/check.log\" 2>&1; sudo -n python3 -B \"\$directory/ram_input.py\" prepare $GITHUB_RUN_ID >\"\$directory/ram.json\""
# Only the already-attested public ELF is transferred to a bounded RAM mount.
tar -C "$CANDIDATE_DIR" -cf - opencode | gh codespace ssh -c "$CODESPACE_NAME" -- \
  "set -eu; umask 077; path=/var/tmp/opencode-provider-input-$GITHUB_RUN_ID; test -d \"\$path\"; test ! -L \"\$path\"; test ! -e \"\$path/opencode\"; tar --no-same-owner --no-same-permissions -xf - -C \"\$path\"; chmod 700 \"\$path/opencode\"; directory=\"\$HOME/.local/state/opencode-provider-inputs/$GITHUB_RUN_ID\"; python3 -B \"\$directory/ram_input.py\" verify $GITHUB_RUN_ID \"\$directory/ram.json\""
# One accepted request, one durable detached worker. Never replay on lost SSH response.
gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - "$GITHUB_RUN_ID" <<'PY'
import json,os,subprocess,sys
from pathlib import Path
os.umask(0o077);run=sys.argv[1];assert run.isascii() and run.isdigit()
root=Path.home()/'.local/state/opencode-provider-inputs'/run
ram=Path('/var/tmp')/('opencode-provider-input-'+run)
with (ram/'request.json').open('x') as f:
 json.dump({'operation':'apply','approval':'I-APPROVE-OPENCODE-PROVIDER-47318627591','run_id':run},f);f.flush();os.fsync(f.fileno())
with (root/'worker.log').open('xb') as log:
 process=subprocess.Popen([sys.executable,'-B',str(root/'opencode-bootstrap-maintenance.py'),'worker',str(ram/'request.json')],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
 (root/'worker-pid.json').write_text(json.dumps({'pid':process.pid,'proc_start':Path('/proc/'+str(process.pid)+'/stat').read_text().rsplit(')',1)[1].split()[19]}))
print('One durable worker dispatched; on transport failure inspect journal and receipt, never redispatch')
PY
# Bounded observation of the existing transaction, not a daemon/host keepalive.
for _ in $(seq 1 90); do
  if result="$(timeout 20 gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - result "$GITHUB_RUN_ID" < "$STAGED_DIR/opencode-codespace-rollout.py")"; then
    record="$(tail -n 1 <<< "$result")"
    status="$(jq -er .status <<< "$record" 2>/dev/null || true)"
    case "$status" in
      passed|rolled-back|blocked-or-rolled-back)
        # Only the reviewed r.Gate error classes can reach this small public record.
        printf '%s\n' "$record" >> "$GITHUB_STEP_SUMMARY"
        test "$status" = passed
        # Retain RAM input on an unknown/incomplete result; never force-unmount.
        # Normal unmount is safe only after the durable worker has exited.
        gh codespace ssh -c "$CODESPACE_NAME" -- python3 -B - "$GITHUB_RUN_ID" <<'PY'
import json,os,subprocess,sys,time
from pathlib import Path
run=sys.argv[1];root=Path.home()/'.local/state/opencode-provider-inputs'/run;w=json.loads((root/'worker-pid.json').read_text())
for _ in range(30):
 try:live=Path('/proc')/str(w['pid'])/'stat';same=live.read_text().rsplit(')',1)[1].split()[19]==w['proc_start']
 except FileNotFoundError:same=False
 if not same:break
 time.sleep(.2)
else:raise RuntimeError('Worker still alive; input retained')
transaction=Path.home()/'.local/state/opencode-rollout'/run
assert json.loads((transaction/'journal.json').read_text())['committed'] is True
assert json.loads((transaction/'result.json').read_text())['status']=='passed'
ram=Path('/var/tmp')/('opencode-provider-input-'+run)
subprocess.run(['sudo','-n','umount',str(ram)],check=True)
subprocess.run(['sudo','-n','rmdir',str(ram)],check=True)
print('Temporary bounded ELF staging released; persistent sources and backups retained')
PY
        # Native tools only; one retained diagnostic session, no model generation.
        gh codespace ssh -c "$CODESPACE_NAME" -- \
          "set -eu; umask 077; directory=\"\$HOME/.local/state/opencode-provider-inputs/$GITHUB_RUN_ID\"; python3 -B \"\$directory/e2e_provider.py\" ${GITHUB_RUN_ID}9 $GITHUB_RUN_ID >\"\$directory/native-e2e.log\" 2>&1"
        gh codespace ssh -c "$CODESPACE_NAME" -- \
          "set -eu; umask 077; directory=\"\$HOME/.local/state/opencode-provider-inputs/$GITHUB_RUN_ID\"; python3 -B \"\$directory/postflight.py\" ${GITHUB_RUN_ID}8 $GITHUB_RUN_ID >\"\$directory/postflight.log\" 2>&1"
        exit ;;
    esac
  fi
  sleep 5
done
echo '::error::No final controller result; inspect the durable private journal. No second worker dispatched.'
exit 1
