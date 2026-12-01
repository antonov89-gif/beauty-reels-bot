#!/usr/bin/env python3
"""Verify and stage a pinned private source ZIP in a new private directory. Never execute its code."""
import argparse
import io
import os
import shutil
import tempfile
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

MANIFEST = 'PRIVATE_TRANSFER_MANIFEST.json'
MAX_ENTRY = 4_000_000
MAX_TOTAL = 8_000_000


def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def clean_path(name):
    if not isinstance(name,str) or '\\' in name or ':' in name or any(ord(c)<32 for c in name):
        raise ValueError('unsafe filename')
    p=PurePosixPath(name)
    if not p.parts or p.is_absolute() or '..' in p.parts or p.as_posix()!=name:
        raise ValueError('unsafe filename')
    return p


def unique_pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError('duplicate JSON key')
        d[k]=v
    return d


def verify(path, *, manifest_blob, source, count):
    with zipfile.ZipFile(path) as z:
        members=z.infolist()
        if len(members)>3000 or sum(i.file_size for i in members)>MAX_TOTAL:
            raise ValueError('archive exceeds limits')
        files={}; roots=set(); seen=set()
        for i in members:
            p=clean_path(i.filename[:-1] if i.is_dir() else i.filename)
            if p in seen: raise ValueError('duplicate ZIP path')
            seen.add(p); roots.add(p.parts[0])
            kind=stat.S_IFMT(i.external_attr>>16)
            if kind not in (0,stat.S_IFREG,stat.S_IFDIR) or (i.is_dir() and kind==stat.S_IFREG) or (not i.is_dir() and kind==stat.S_IFDIR):
                raise ValueError('non-regular ZIP entry')
            if i.is_dir(): continue
            if len(p.parts)<2 or i.file_size>MAX_ENTRY or i.flag_bits&1:
                raise ValueError('invalid ZIP entry')
            rel=PurePosixPath(*p.parts[1:]).as_posix()
            files[rel]=i
        if len(roots)!=1 or MANIFEST not in files: raise ValueError('invalid archive root or absent manifest')
        raw=z.read(files[MANIFEST])
        if blob(raw)!=manifest_blob: raise ValueError('manifest blob mismatch')
        m=json.loads(raw,object_pairs_hook=unique_pairs)
        rows=m['files']
        if m['schema']!=1 or m['source_commit']!=source or m['file_count']!=count or len(rows)!=count:
            raise ValueError('unexpected manifest identity')
        expected={}
        for row in rows:
            rel=clean_path(row['path']).as_posix()
            if rel in expected or rel==MANIFEST or row['mode'] not in ('100644','100755') or type(row['bytes']) is not int or not 0<=row['bytes']<=MAX_ENTRY or not re.fullmatch('[0-9a-f]{40}',row['git_blob']):
                raise ValueError('invalid manifest entry')
            expected[rel]=row
        if set(files)!=set(expected)|{MANIFEST}: raise ValueError('missing or extra files')
        for rel,row in expected.items():
            if files[rel].file_size!=row['bytes'] or blob(z.read(files[rel]))!=row['git_blob']:
                raise ValueError('file content mismatch: '+rel)
        return {'status':'ARCHIVE_CONTENT_MATCH','source_commit':source,'verified_files':count,'manifest_verified':True,'extract_performed':False,'execution_authorized':False,'runtime_verified':False}



def stage(archive, *, manifest_blob, source, count, parent=None):
    # Use the same bounded immutable byte snapshot for verification and staging.
    with Path(archive).open('rb') as f:
        data=f.read(MAX_TOTAL+1)
    if len(data)>MAX_TOTAL:
        raise ValueError('compressed archive exceeds limit')
    result=verify(io.BytesIO(data),manifest_blob=manifest_blob,source=source,count=count)
    root=Path(tempfile.mkdtemp(prefix='master-factory-review-',dir=parent or '/tmp'))
    try:
        os.chmod(root,0o700)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members={PurePosixPath(*clean_path(i.filename).parts[1:]).as_posix():i for i in z.infolist() if not i.is_dir()}
            raw_manifest=z.read(members[MANIFEST])
            manifest=json.loads(raw_manifest,object_pairs_hook=unique_pairs)
            expected={r['path']:r['git_blob'] for r in manifest['files']}
            expected[MANIFEST]=manifest_blob
            for rel,expected_blob in sorted(expected.items()):
                payload=z.read(members[rel])
                if blob(payload)!=expected_blob:
                    raise ValueError('verified bytes changed')
                dest=root.joinpath(*clean_path(rel).parts)
                dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
                # Only a newly created private directory is used. Refuse existing files.
                with os.fdopen(os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:
                    f.write(payload)
                if blob(dest.read_bytes())!=expected_blob:
                    raise ValueError('staged file verification failed')
        actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
        if actual!=set(expected):
            raise ValueError('unexpected staged files')
    except BaseException:
        shutil.rmtree(root)
        raise
    return {**result,'status':'STAGED_FOR_REVIEW','review_directory':str(root),
            'archive_sha256':hashlib.sha256(data).hexdigest(),
            'staged_files_including_manifest':len(expected),'extract_performed':True,
            'execution_authorized':False,'runtime_verified':False,
            'note':'No code executed. Staged files are non-executable. Review dependencies before any test run.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('--manifest-blob',required=True)
    p.add_argument('--source',required=True)
    p.add_argument('--count',type=int,required=True)
    p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args()
    try:
        if not re.fullmatch('[0-9a-f]{40}',a.manifest_blob) or not re.fullmatch('[0-9a-f]{40}',a.source) or not 1<=a.count<=2000:
            raise ValueError('invalid pin')
        if not a.parent.is_dir() or a.parent.is_symlink() or a.parent.stat().st_uid != os.getuid() or stat.S_IMODE(a.parent.stat().st_mode) != 0o700:
            raise ValueError('private parent required')
        print(json.dumps(stage(a.archive,manifest_blob=a.manifest_blob,source=a.source,count=a.count,parent=a.parent),indent=2)); return 0
    except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile,RuntimeError,NotImplementedError):
        print('{"status":"BLOCKED","execution_authorized":false}'); return 2


if __name__=='__main__': raise SystemExit(main())
