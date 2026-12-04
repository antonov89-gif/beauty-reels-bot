"""Prove the source-only UI failure against both source variants; no assertions changed."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
source,extra,reports=map(Path,sys.argv[1:4]);package=source/'packages/opencode'
provider=package/'src/provider/provider.ts';before=provider.read_bytes()
guard=b'      if (Object.hasOwn(provider.models, id)) continue\n'
assert before.count(guard)==1
original=subprocess.check_output(['git','show','HEAD:packages/opencode/src/provider/provider.ts'],cwd=source)
assert before.replace(guard,b'')==original,'Unexpected provider source baseline'
preload=extra/'tools/provider-candidate/ui_assets_preload.ts'
rows=[]
try:
    for variant,data in [('accepted-two-fixes',original),('alias-candidate',before)]:
        provider.write_bytes(data)
        for real_ui in (False,True):
            command=['bun','test','--timeout','30000','--only-failures']
            if real_ui:command+=['--preload',str(preload)]
            command+=['--test-name-pattern','default in-process handler does not emit Effect HTTP response logs','test/server/httpapi-listen.test.ts']
            result=subprocess.run(command,cwd=package,capture_output=True,text=True,timeout=90)
            log=result.stdout+result.stderr
            name=variant+('-real-ui' if real_ui else '-no-generated-ui')
            (reports/(name+'.log')).write_text(log)
            if real_ui:assert result.returncode==0 and re.search(r'\b1 pass\b',log),name
            else:assert result.returncode==1 and 'Received: 500' in log and re.search(r'\b1 fail\b',log),name
            rows.append({'variant':variant,'real_built_ui':real_ui,'exit_code':result.returncode,
                         'expected_http_status':200 if real_ui else 500,'source_sha256':hashlib.sha256(data).hexdigest()})
finally:
    provider.write_bytes(before)
    assert provider.read_bytes()==before
assets=source/'packages/app/dist'
manifest={str(p.relative_to(assets)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(assets.rglob('*')) if p.is_file() and not p.name.endswith('.map')}
assert 'index.html' in manifest
(reports/'ui-source-diagnostic.json').write_text(json.dumps({'checks':rows,'source_restored':True,
    'real_ui_assets':manifest,'assets_manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),
    'explanation':'Without generated embedded UI module the unchanged /status UI fallback requires external app.opencode.ai; real built assets serve HTTP 200 offline in both variants.'},indent=2))
print('PASS source UI diagnostic: both versions 500 without generated assets, both 200 with actual built UI; exact candidate source restored')
