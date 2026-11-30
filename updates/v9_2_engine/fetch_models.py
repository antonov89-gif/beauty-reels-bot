#!/usr/bin/env python3
"""Verify local model assets; optionally fetch hash-pinned mirrors without overwriting anything."""
import argparse, os, shutil, subprocess, tarfile, tempfile
from pathlib import Path
from audio import MODEL_SHA,VOICE_SHA,WHISPER,check
PACKAGES=['kokoro-q8-shards@1.0.0','kokoro-js@1.2.1']+[f'@skillninja/shortmovie-telop-model-p{i}@1.0.0' for i in range(4)]

def verify(root):
    check(root/'kokoro-q8.onnx',MODEL_SHA);check(root/'af_heart.bin',VOICE_SHA)
    for f,h in WHISPER.items():check(root/'whisper-small'/f,h)

def unpack_member(archive,name,dest,mode='xb'):
    with tarfile.open(archive,'r:gz') as tar:
        m=tar.getmember(name)
        if not m.isfile():raise ValueError('model package entry is not a regular file')
        with tar.extractfile(m) as src, dest.open(mode) as dst:shutil.copyfileobj(src,dst)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--target',required=True);p.add_argument('--allow-download',action='store_true');a=p.parse_args()
    target=Path(a.target).expanduser()
    if not target.is_absolute():p.error('target must be absolute')
    if target.is_symlink():p.error('target symlink refused')
    target=target.resolve();repo=Path(__file__).resolve().parents[2]
    if target==repo or repo in target.parents:p.error('model target must be outside repository')
    if target.exists():
        try:verify(target);print('NONE: pinned models already verify; not reinstalled');return 0
        except (OSError,ValueError) as e:print('BLOCKED: existing target differs; nothing overwritten:',e);return 2
    if not a.allow_download:print('BLOCKED: models missing; download not authorized');return 2
    if not target.parent.is_dir():p.error('target parent must exist')
    try:
        with tempfile.TemporaryDirectory(prefix='v92-model-stage-',dir=target.parent) as tmp:
            tmp=Path(tmp);archives=[]
            for pkg in PACKAGES:
                r=subprocess.run(['npm','pack','--ignore-scripts','--strict-ssl=true','--registry=https://registry.npmjs.org/','--silent','--pack-destination',str(tmp),pkg],capture_output=True,text=True,timeout=600,check=True)
                archives.append(tmp/r.stdout.strip().splitlines()[-1])
            stage=tmp/'stage';stage.mkdir();(stage/'whisper-small').mkdir()
            for i in range(6):unpack_member(archives[0],f'package/kokoro-q8.part{i}.bin',stage/'kokoro-q8.onnx','xb' if i==0 else 'ab')
            unpack_member(archives[1],'package/voices/af_heart.bin',stage/'af_heart.bin')
            for f in WHISPER:
                if f!='model.bin':unpack_member(archives[2],'package/'+f,stage/'whisper-small'/f)
            for i in range(4):unpack_member(archives[2+i],f'package/model.bin.part{i}',stage/'whisper-small/model.bin','xb' if i==0 else 'ab')
            verify(stage)
            target.mkdir()  # Exclusive claim; partial result is never overwritten automatically.
            (target/'whisper-small').mkdir()
            for src in stage.rglob('*'):
                if src.is_file():os.link(src,target/src.relative_to(stage))
        print('RESTORED: verified models in new external directory; existing tools untouched');return 0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError,tarfile.TarError) as e:
        print('BLOCKED:',type(e).__name__,'; inspect any partially created target before retrying');return 2
if __name__=='__main__':raise SystemExit(main())
