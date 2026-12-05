#!/usr/bin/env python3
"""Narrow private-source handoff; no access token leaves the authorized client.

The recipient key never leaves the existing Codespace. Only public key and
counters are logged. Source bytes and download capabilities remain private.
"""
import base64, fcntl, gzip, hashlib, io, json, os, pathlib, shutil, stat
import subprocess, sys, tarfile, tempfile, urllib.parse, urllib.request

COMMIT = '30c5f606aeeb8146bdefe80f5387f80ee8adf78e'
STATE = pathlib.Path.home()/'.local/state/factory-toolbox-transfer-30c5f606'
SOURCE = pathlib.Path('/workspaces/.factory-toolbox-arena-source-30c5f606')
LIMIT = 20*1024*1024

def command(args, data=None):
    return subprocess.run(args, input=data, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=True, timeout=60).stdout

def secure_dir(p):
    if p.is_symlink(): raise ValueError('symlink state')
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    s=p.stat()
    if s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700:
        raise ValueError('unsafe directory')

def store(name, data):
    p=STATE/name
    fd=os.open(p, os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())

def prepare():
    key=STATE/'recipient.pem'
    if key.is_symlink(): raise ValueError('symlink recipient key')
    if not key.exists():
        command(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:3072','-out',str(key)])
        key.chmod(0o600)
    s=key.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o600 or s.st_nlink!=1:
        raise ValueError('unsafe key')
    pub=command(['openssl','pkey','-in',str(key),'-pubout'])
    print('RECIPIENT_PUBLIC_KEY_B64='+base64.b64encode(pub).decode())
    roots=[]
    for p in [pathlib.Path.home()/'youtube-factory',pathlib.Path('/workspaces/youtube-content-factory'),pathlib.Path('/workspaces/youtube-factory'),pathlib.Path('/workspaces/beauty-reels-bot')]:
        if p.is_dir():
            row={'path':str(p),'memory_engine':(p/'scripts/memory_engine.py').is_file(),
                 'toolbox':(p/'toolbox').exists(),'memory':(p/'memory').is_dir(),
                 'agents':(p/'AGENTS.md').is_file()}
            roots.append(row)
    print('PREPARE_SUMMARY='+json.dumps({'free_mib':shutil.disk_usage('/workspaces').free//1048576,
        'source_exists':SOURCE.exists(),'runtime_exists':pathlib.Path('/workspaces/.factory-toolbox').exists(),
        'roots':roots},sort_keys=True))

def validate_url(url):
    p=urllib.parse.urlsplit(url)
    if (p.scheme!='https' or p.hostname!='codeload.github.com' or p.port not in (None,443)
            or p.username or p.password or p.fragment
            or p.path!=f'/antonov89-gif/youtube-content-factory/legacy.tar.gz/{COMMIT}'):
        raise ValueError('unexpected source endpoint')

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('unexpected redirect')

def verified_files(archive, expected):
    files={};seen=set();total=0;root=None
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as tf:
        for m in tf:
            p=pathlib.PurePosixPath(m.name)
            if not p.parts or p.is_absolute() or '..' in p.parts or not (m.isdir() or m.isfile()):
                raise ValueError('unsafe archive member')
            if root is None:root=p.parts[0]
            if root!=p.parts[0]:raise ValueError('multiple roots')
            rel='/'.join(p.parts[1:])
            if rel in seen:raise ValueError('duplicate member')
            seen.add(rel)
            if len(seen)>2000:raise ValueError('too many files')
            if m.isfile():
                total+=m.size
                if total>LIMIT:raise ValueError('source too large')
                data=tf.extractfile(m).read()
                digest=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
                mode='100755' if m.mode&0o111 else '100644'
                if expected.get(rel)!={'sha':digest,'mode':mode}:raise ValueError('source integrity mismatch')
                files[rel]=(data,0o700 if mode=='100755' else 0o600)
    if set(files)!=set(expected):raise ValueError('missing source files')
    return files

def receive():
    encoded=sys.stdin.buffer.read(65537)
    if len(encoded)>65536:raise ValueError('payload too large')
    cipher=base64.b64decode(encoded,validate=True)
    if len(cipher)%384 or not cipher:raise ValueError('invalid envelope')
    plain=b''.join(command(['openssl','pkeyutl','-decrypt','-inkey',str(STATE/'recipient.pem'),
        '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256'],cipher[i:i+384])
        for i in range(0,len(cipher),384))
    if len(plain)>65536:raise ValueError('envelope too large')
    with gzip.GzipFile(fileobj=io.BytesIO(plain)) as f:raw=f.read(65537)
    if len(raw)>65536:raise ValueError('manifest too large')
    payload=json.loads(raw)
    if payload['commit']!=COMMIT:raise ValueError('commit mismatch')
    validate_url(payload['url'])
    expected=payload['files']
    manifest=hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if SOURCE.exists() or SOURCE.is_symlink():raise ValueError('destination exists; never overwrite')
    if shutil.disk_usage('/workspaces').free<2500*1048576:raise ValueError('disk reserve')
    opener=urllib.request.build_opener(NoRedirect)
    with opener.open(payload['url'],timeout=120) as response:
        archive=response.read(LIMIT+1)
    if len(archive)>LIMIT:raise ValueError('archive too large')
    files=verified_files(archive,expected)
    stage=pathlib.Path(tempfile.mkdtemp(prefix='.factory-toolbox-source-',dir='/workspaces'))
    # Never remove or overwrite an unknown destination. Incomplete staging is
    # retained on any exception for inspection, not recursively cleaned.
    for rel,(data,mode) in files.items():
        p=stage/rel;p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,mode)
        with os.fdopen(fd,'wb') as f:f.write(data)
    receipt={'commit':COMMIT,'manifest_sha256':manifest,'files':len(files),
        'archive_sha256':hashlib.sha256(archive).hexdigest(),'source':str(SOURCE)}
    store('source-receipt.json',json.dumps(receipt,sort_keys=True).encode())
    # Atomic install under the transfer lock. Destination cannot be raced by
    # another invocation of this handoff.
    import ctypes, errno
    libc=ctypes.CDLL(None,use_errno=True)
    rename=getattr(libc,'renameat2',None)
    if rename is None:raise ValueError('atomic no-replace rename unavailable')
    if rename(-100,os.fsencode(stage),-100,os.fsencode(SOURCE),1):
        raise OSError(ctypes.get_errno(),'no-replace source publication failed')
    print('PINNED_SOURCE_RECEIVED='+json.dumps(receipt,sort_keys=True))

def main():
    os.umask(0o077)
    if os.getuid()==0 or pathlib.Path.home()!=pathlib.Path('/home/codespace'):
        raise ValueError('wrong recipient')
    secure_dir(STATE)
    fd=os.open(STATE/'transfer.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'r+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        {'prepare':prepare,'receive':receive}[sys.argv[1]]()

if __name__=='__main__':
    try:main()
    except Exception as e:
        # URLs, auth headers, decrypted payloads and upstream error messages
        # must never be copied into public Actions logs.
        print('TRANSFER_BLOCKED:'+type(e).__name__,file=sys.stderr);sys.exit(1)
