"""Derive a separate recipe from the immutable accepted package recipe.
No changes to the original checkout, installed package or Codespace.
"""
import hashlib,json,os,sys
from pathlib import Path
baseline,review,destination=map(Path,sys.argv[1:4])
manifest=json.loads((review/'tools/provider-candidate/baseline-files.json').read_text())
assert manifest['commit']=='d224247d3eb13ef52a10d114df48c66631fff440'
for row in manifest['files']:
    data=(baseline/row['path']).read_bytes()
    assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==row['git_blob_sha'],row['path']
patch=review/'patches/opencode-1.19.6-explicit-model-alias-collision.patch'
assert hashlib.sha256(patch.read_bytes()).hexdigest()=='86a21e8884e035d29f2eb92a1f0e838742d45f26f94e5c85e1f3fdabac51769b'
text=(baseline/'scripts/package-opencode.sh').read_text()
def replace(before,after):
    global text
    assert text.count(before)==1,'Pinned recipe anchor differs: '+before[:80]
    text=text.replace(before,after)
replace('review="$(cd "$(dirname "$0")/.." && pwd)"','review="${OPENCODE_BASELINE_REVIEW:?}"\nextra="${OPENCODE_CANDIDATE_REVIEW:?}"\noffline="$extra/tools/provider-candidate/offline.py"')
replace('git apply "$pty_patch"\nbun install --frozen-lockfile', '''git apply "$pty_patch"
alias_patch="$extra/patches/opencode-1.19.6-explicit-model-alias-collision.patch"
git apply --check "$alias_patch"
git apply "$alias_patch"
git diff --check
mkdir -p "$output/reports"
git diff --binary > "$output/source-applied.patch"
cp "$extra/tools/provider-candidate/provider-alias-collision.test.ts" packages/opencode/test/provider/provider-alias-collision.test.ts
bun install --frozen-lockfile
verify "$lock_sha" bun.lock''')
replace('python3 -m unittest discover -s "$review/tests" -p \'opencode_*.py\' -v', 'python3 "$offline" python3 -m unittest discover -s "$review/tests" -p \'opencode_*.py\' -v 2>&1 | tee "$output/reports/previous-python-regressions.log"')
replace('node packages/opencode/.opencode-interrupt-repro.mjs','python3 "$offline" node packages/opencode/.opencode-interrupt-repro.mjs 2>&1 | tee "$output/reports/interrupted-cache.log"')
replace('python3 "$review/tests/opencode_pty_lazy_list.py" "$candidate"','python3 "$offline" python3 "$review/tests/opencode_pty_lazy_list.py" "$candidate" 2>&1 | tee "$output/reports/pty-lazy-list.log"')
replace('python3 "$review/tests/opencode_real_shell_stability.py" "$work/opencode" --candidate "$candidate" --http-only','python3 "$offline" python3 "$review/tests/opencode_real_shell_stability.py" "$work/opencode" --candidate "$candidate" --http-only 2>&1 | tee "$output/reports/previous-real-shell.log"')
before='''(
  cd packages/opencode
  OPENCODE_DISABLE_AUTOUPDATE=1 OPENCODE_DISABLE_MODELS_FETCH=1 OPENCODE_DISABLE_DEFAULT_PLUGINS=1 \\
    bun test --timeout 20000 test/effect/instance-state.test.ts test/server/httpapi-authorization.test.ts \\
    test/server/httpapi-instance-route-auth.test.ts test/server/httpapi-event.test.ts \\
    test/server/httpapi-session.test.ts test/server/httpapi-promptasync-context.test.ts test/server/httpapi-mcp.test.ts
)'''
replace(before,'''bash "$extra/tools/provider-candidate/regression.sh" "$PWD" "$candidate" "$OPENCODE_CONTROL_BINARY" "$output/reports" "$review" "$extra"''')
replace('--arg review "$(git -C "$review" rev-parse HEAD)"','--arg review "$GITHUB_SHA"')
replace('cat SHA256SUMS','python3 "$extra/tools/provider-candidate/finalize.py" "$output" "$review" "$extra"\ncat SHA256SUMS')
destination.write_text(text);destination.chmod(0o700)
print(json.dumps({'status':'staged-immutable-base-plus-alias','baseline':manifest['commit'],'recipe_sha256':hashlib.sha256(text.encode()).hexdigest(),'base_files_verified':len(manifest['files'])}))
