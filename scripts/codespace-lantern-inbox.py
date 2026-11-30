#!/usr/bin/env python3
"""Create a private one-project inbox, returning only its public encryption key."""
import base64,os,subprocess
from pathlib import Path
root=Path('/workspaces/.arena-lantern-film')
if root.exists() or root.is_symlink():raise SystemExit('project_already_exists')
root.mkdir(mode=0o700)
private=root/'inbox-private.pem';public=root/'inbox-public.pem'
env={'PATH':'/usr/bin:/bin','HOME':str(root)}
subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',str(private)],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
os.chmod(private,0o600)
subprocess.run(['openssl','pkey','-in',str(private),'-pubout','-out',str(public)],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
print('inbox_public_key='+base64.b64encode(public.read_bytes()).decode())
