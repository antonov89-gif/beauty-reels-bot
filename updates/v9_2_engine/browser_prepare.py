#!/usr/bin/env python3
"""Extract only needed libraries from an already-installed @sparticuz/chromium package."""
import argparse, io, os, subprocess, tarfile
from pathlib import Path

def prepare(prefix, destination):
    archive=Path(prefix)/'node_modules/@sparticuz/chromium/bin/al2023.tar.br'
    if not archive.is_file(): raise ValueError('installed Chromium AL2023 library archive missing')
    dest=Path(destination).resolve(); dest.mkdir(parents=True,exist_ok=True)
    # Decompression uses Node's standard library. No network, no TLS changes.
    js="process.stdout.write(require('zlib').brotliDecompressSync(require('fs').readFileSync(process.argv[1])))"
    raw=subprocess.run(['node','-e',js,str(archive)],check=True,capture_output=True,timeout=30).stdout
    allowed={'lib/libnspr4.so','lib/libnss3.so','lib/libnssutil3.so','lib/libplc4.so','lib/libplds4.so','lib/libfreebl3.so','lib/libfreeblpriv3.so','lib/libsoftokn3.so','lib/libfreebl3.chk','lib/libfreeblpriv3.chk','lib/libsoftokn3.chk','lib/libexpat.so.1'}
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for member in tar.getmembers():
            if member.name not in allowed or not member.isfile(): raise ValueError('unexpected archive entry')
            data=tar.extractfile(member).read(); target=dest/Path(member.name).name
            if target.is_symlink(): raise ValueError('refusing symlink')
            if target.exists():
                if target.read_bytes()!=data: raise ValueError('library conflict')
            else:
                with target.open('xb') as f: f.write(data)
    return str(dest)

def main():
    p=argparse.ArgumentParser();p.add_argument('--prefix',required=True);p.add_argument('--destination',required=True);a=p.parse_args(); print(prepare(a.prefix,a.destination))
if __name__=='__main__': main()
