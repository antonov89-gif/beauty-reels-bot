#!/usr/bin/env python3
"""Install a hash-pinned additive controller overlay into a verified V8.7 checkout."""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MANIFEST=Path(__file__).with_name('v87_patch_manifest.json')

def apply(repo,expected):
    repo=Path(repo).resolve(strict=True)
    if repo==ROOT:raise ValueError('target is the source repository')
    def git(*a):return subprocess.run(['git','-C',str(repo),*a],capture_output=True,text=True,check=True).stdout.strip()
    if Path(git('rev-parse','--show-toplevel')).resolve()!=repo:raise ValueError('target must be repository root')
    if len(expected)!=40 or any(c not in '0123456789abcdef' for c in expected):raise ValueError('expected HEAD must be a full lowercase SHA')
    if git('rev-parse','HEAD')!=expected:raise ValueError('target HEAD differs; no changes made')
    manifest=json.loads(MANIFEST.read_text());payload={}
    for rel,sha in manifest['files'].items():
        p=Path(rel)
        if p.is_absolute() or '..' in p.parts:raise ValueError('unsafe manifest path')
        source=ROOT/p
        if source.is_symlink() or not source.is_file():raise ValueError('missing patch input')
        data=source.read_bytes()
        if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('patch hash mismatch: '+rel)
        payload[p]=data
    parent=repo/'integrations'
    if parent.is_symlink() or (parent.exists() and not parent.is_dir()):raise ValueError('unsafe integrations directory')
    dest=parent/'arena-v95'
    if dest.exists() or dest.is_symlink():raise ValueError('destination exists; no overwrite')
    parent.mkdir(exist_ok=True);dest.mkdir()
    for rel,data in payload.items():
        out=dest/rel;out.parent.mkdir(parents=True,exist_ok=True)
        with out.open('xb') as f:f.write(data)
    return {'status':'PARTIAL','target_head':expected,'namespace':'integrations/arena-v95','files':len(payload),'note':'add-only overlay; V8.7 compatibility and activation NOT VERIFIED; no dependency or auth changes'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',required=True);p.add_argument('--expected-head',required=True);a=p.parse_args()
    try:print(json.dumps(apply(a.repo,a.expected_head)));return 0
    except (OSError,ValueError,subprocess.SubprocessError,KeyError) as e:print(json.dumps({'status':'BLOCKED','reason':str(e)[:200]}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
