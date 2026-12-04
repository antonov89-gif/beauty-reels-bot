#!/usr/bin/env python3
"""Encrypt an existing private diagnostic report for its requesting operator."""
import base64, hashlib, json, os, re, stat, subprocess, sys, tempfile
from pathlib import Path
run, encoded = sys.argv[1:3]
if not re.fullmatch(r"[0-9]{1,20}", run):
    raise SystemExit("Invalid report ID")
p = Path.home()/".local/state/opencode-archive-diagnostics"/run/"report.json"
for node in (p.parent.parent, p.parent, p):
    info=node.lstat()
    if stat.S_ISLNK(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise SystemExit("Unsafe private report")
data=p.read_bytes()
if len(data)>1048576:
    raise SystemExit("Report too large")
json.loads(data)
with tempfile.TemporaryDirectory() as folder:
    key=Path(folder)/"public.pem"
    key.write_bytes(base64.b64decode(encoded,validate=True))
    for offset in range(0,len(data),150):
        r=subprocess.run(["openssl","pkeyutl","-encrypt","-pubin","-inkey",str(key),
            "-pkeyopt","rsa_padding_mode:oaep","-pkeyopt","rsa_oaep_md:sha256"],
            input=data[offset:offset+150],capture_output=True,check=True)
        print("Encrypted archive report="+base64.b64encode(r.stdout).decode())
print("Private report SHA-256="+hashlib.sha256(data).hexdigest())
