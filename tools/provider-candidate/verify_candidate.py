"""Verify downloaded candidate evidence after GitHub attestation verification."""
import hashlib,json,os,stat,subprocess,sys,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
folder=Path(sys.argv[1]);run,expected,commit=sys.argv[2:5]
assert run.isdigit() and len(expected)==64 and len(commit)==40
binary=folder/'opencode';info=binary.lstat()
assert stat.S_ISREG(info.st_mode) and not binary.is_symlink() and info.st_nlink==1
with binary.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
assert actual==expected
p=json.loads((folder/'provenance.json').read_text());m=json.loads((folder/'SOURCE_MANIFEST.json').read_text())
assert p['workflow_run']==run and p['review_commit']==commit and p['binary_sha256']==expected
assert p['candidate_only'] is True and p['installed'] is False and p['production_codespace_access'] is False and p['private_state_used'] is False
assert p['upstream_commit']=='f4e363c8295fa90a03dddc451882fffe8fbce357'
assert p['baseline_review_commit']=='d224247d3eb13ef52a10d114df48c66631fff440'
assert p['control_package_run']=='46990012307' and p['control_binary_sha256']=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
assert p['offline_catalog_sha256']=='5645afa335b00c0329a7779c71ca216ccb33c2af71d1c39f74740158ddd6aa08'
assert p['bun_version']=='1.4.4' and p['bun_lock_sha256']=='3dcba6333708d2829ac29e550aebf117ce90dbec187c63e55c2190330ea80487'
assert m['candidate_commit']==commit and m['binary_sha256']==expected
patches=folder/'patches'
for name,pin in (('opencode-v1.19.6-interrupted-instance-cache.patch','d8847fc21ec9f3d60b1619b3b26a19ae76229f86'),('opencode-v1.19.6-pty-lazy-list.patch','390d7defa493597d27083579afd3b6bb2077e4ce')):
 data=(patches/name).read_bytes();assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==pin
for name,digest in m['patches'].items():assert hashlib.sha256((patches/name).read_bytes()).hexdigest()==digest
assert p['alias_patch_sha256']=='86a21e8884e035d29f2eb92a1f0e838742d45f26f94e5c85e1f3fdabac51769b'
assert hashlib.sha256((folder/'source-applied.patch').read_bytes()).hexdigest()==p['source_diff_sha256']==m['source_applied_patch_sha256']
summary=folder/'regression-summary.json';assert hashlib.sha256(summary.read_bytes()).hexdigest()==p['regression_summary_sha256']
rows=json.loads(summary.read_text());assert len(rows)==7 and all(x['exit_code']==0 and x['status']=='passed' for x in rows)
results={}
for name in ('opencode-full','core-full'):
 tree=ET.parse(folder/'reports'/(name+'.xml'));cases=list(tree.iter('testcase'));assert cases
 results[name]={'testcases':len(cases),'failures':len(list(tree.iter('failure'))),'errors':len(list(tree.iter('error'))),'skipped':len(list(tree.iter('skipped')))}
 assert results[name]['failures']==results[name]['errors']==0
fixture=json.loads((folder/'reports/binary-regression.json').read_text());assert fixture['status']=='passed' and fixture['fixture_sessions']==135 and fixture['candidate_sha256']==expected and fixture['production_access'] is False
os.chmod(binary,0o700)
with tempfile.TemporaryDirectory(prefix='verified-candidate-version-') as tmp:
 env={'PATH':os.environ['PATH'],'OPENCODE_TEST_HOME':tmp,'OPENCODE_DISABLE_AUTOUPDATE':'1','OPENCODE_DISABLE_MODELS_FETCH':'1',**{'XDG_'+k+'_HOME':tmp+'/'+k.lower() for k in ('CONFIG','DATA','STATE','CACHE')}}
 result=subprocess.run([str(binary),'--version'],env=env,cwd=tmp,text=True,capture_output=True,timeout=20)
 assert result.returncode==0 and result.stdout.strip()=='1.19.6'
print(json.dumps({'status':'verified-downloaded-candidate','run':run,'binary_sha256':expected,'source_commit':commit,'source_suites':results,'synthetic_sessions_preserved':135,'installed':False}))
