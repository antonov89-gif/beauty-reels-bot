"""Linux-only real isolated tmpfs ENOSPC and mount-namespace test."""
import os, pathlib, shutil, subprocess, tempfile, unittest

SCRIPTS=pathlib.Path(__file__).resolve().parents[1]/'scripts'
class NamespaceEvidence(unittest.TestCase):
 def test_real_enospc_and_nested_mount(self):
  if not shutil.which('unshare') or not shutil.which('mount'): self.skipTest('namespace tools unavailable')
  with tempfile.TemporaryDirectory(prefix='archive-ns-') as root:
   os.mkdir(root+'/mount');os.mkdir(root+'/source')
   script='''set -eu
mount -t tmpfs -o size=1048576 tmpfs "$1/mount"
mkdir "$1/source/nested"
mount -t tmpfs -o size=1048576 tmpfs "$1/source/nested"
PYTHONPATH="$2" python3 -B - "$1" <<'PY'
import errno,os,sys
from pathlib import Path
import archive_diagnostics as a
root=Path(sys.argv[1]);seen=False
try:a.check_mounts(root/'source')
except a.Blocked:seen=True
assert seen, 'nested mount not blocked'
try:
 with open(root/'mount'/'fill','wb',buffering=0) as f:
  while True:f.write(b'x'*65536)
except OSError as e:
 assert e.errno==errno.ENOSPC,e
else:raise AssertionError('real ENOSPC not produced')
assert (root/'source').is_dir()
print('real ENOSPC and nested mount blocked')
PY
umount "$1/source/nested"
umount "$1/mount"
'''
   p=subprocess.run(['unshare','-Urnm','sh','-c',script,'sh',root,str(SCRIPTS)],capture_output=True,text=True,timeout=20)
   if p.returncode and ('Operation not permitted' in p.stderr or 'unshare failed' in p.stderr):self.skipTest('unprivileged namespaces unavailable')
   self.assertEqual(p.returncode,0,p.stderr);self.assertIn('real ENOSPC',p.stdout)
 def test_foreign_mount_namespace_not_visible_to_parent_guard(self):
  if not shutil.which('unshare'): self.skipTest('unshare unavailable')
  import sys
  sys.path.insert(0,str(SCRIPTS));import archive_diagnostics as a
  with tempfile.TemporaryDirectory(prefix='archive-otherns-') as root:
   nested=pathlib.Path(root)/'nested';nested.mkdir()
   p=subprocess.Popen(['unshare','-Urnm','sh','-c','mount -t tmpfs -o size=1M tmpfs "$1"; echo READY; sleep 15','sh',str(nested)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   try:
    line=p.stdout.readline().strip()
    if line!='READY':
     err=p.stderr.read()
     if 'Operation not permitted' in err or 'unshare failed' in err:self.skipTest('unprivileged namespaces unavailable')
     self.fail('child mount namespace failed')
    # This demonstrates a limitation, not a successful safety barrier.
    a.check_mounts(pathlib.Path(root))
   finally:
    p.terminate();p.wait(timeout=5);p.stdout.close();p.stderr.close()
if __name__=='__main__':unittest.main()
