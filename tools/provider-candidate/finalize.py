import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
output,baseline,extra=map(Path,sys.argv[1:4])
def sha(path):
    with path.open('rb') as handle:return hashlib.file_digest(handle,'sha256').hexdigest()
provenance=json.loads((output/'provenance.json').read_text())
assert provenance['review_commit']==os.environ['GITHUB_SHA']
assert provenance['upstream_commit']=='f4e363c8295fa90a03dddc451882fffe8fbce357'
assert provenance['offline_catalog_sha256']=='5645afa335b00c0329a7779c71ca216ccb33c2af71d1c39f74740158ddd6aa08'
assert sha(output/'opencode')==provenance['binary_sha256']
rows=json.loads((output/'reports/regression-summary.json').read_text());assert len(rows)==7 and all(x['exit_code']==0 for x in rows)
patches=output/'patches';patches.mkdir()
for name in ('opencode-v1.19.6-interrupted-instance-cache.patch','opencode-v1.19.6-pty-lazy-list.patch'):
    shutil.copyfile(baseline/'patches'/name,patches/name)
name='opencode-1.19.6-explicit-model-alias-collision.patch';shutil.copyfile(extra/'patches'/name,patches/name)
shutil.copyfile(output/'reports/regression-summary.json',output/'regression-summary.json')
provenance.update(candidate_only=True,installed=False,baseline_review_commit='d224247d3eb13ef52a10d114df48c66631fff440',
    control_package_run='46990012307',control_binary_sha256='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478',
    alias_patch_sha256=sha(patches/name),source_diff_sha256=sha(output/'source-applied.patch'),
    regression_summary_sha256=sha(output/'regression-summary.json'),network_isolation='new loopback-only namespace; no provider credentials',
    test_ripgrep_version='15.1.0',test_ripgrep_archive_sha256='1c9297be4a084eea7ecaedf93eb03d058d6faae29bbc57ecdaf5063921491599',
    private_state_used=False,production_codespace_access=False)
(output/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
manifest={'schema':1,'candidate_commit':os.environ['GITHUB_SHA'],'baseline_review_commit':provenance['baseline_review_commit'],
    'patches':{p.name:sha(p) for p in patches.iterdir()},'files':{str(p.relative_to(extra)):sha(p) for p in (extra/'tools/provider-candidate').iterdir() if p.is_file()},
    'binary_sha256':sha(output/'opencode'),'source_applied_patch_sha256':sha(output/'source-applied.patch')}
(output/'SOURCE_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
