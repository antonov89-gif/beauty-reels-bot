import importlib.util, os, shutil, subprocess, tempfile, unittest, sys
from pathlib import Path
from unittest.mock import patch
p=Path(__file__).resolve().parents[1]/'scripts/archive_diagnostics.py'
sys.path.insert(0,str(p.parent))
s=importlib.util.spec_from_file_location('archive_diagnostics',p); a=importlib.util.module_from_spec(s);s.loader.exec_module(a)
class ArchiveTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.source=self.root/'source';self.source.mkdir();self.out=self.root/'out';self.out.mkdir(mode=0o700)
  f=self.source/'file';f.write_bytes(b'preserve fixture');os.chmod(f,0o600);os.utime(f,ns=(1700000000000000000,1700000000000000000));os.link(f,self.source/'hardlink');(self.source/'external').symlink_to('/outside/not-read')
  try: os.setxattr(f,'user.test',b'fixture')
  except OSError: self.skipTest('fixture filesystem lacks xattrs')
 def tearDown(self):self.t.cleanup()
 def archive(self,check=lambda _:None):return a.archive_one(self.source,self.out,1,process_check=check)
 def test_copy_full_metadata_and_restore(self):
  before=a.manifest(self.source); out=self.archive();self.assertEqual(before,a.manifest(self.source));self.assertEqual(a.sha(out/'archive.tar.gz'),__import__('json').loads((out/'receipt.json').read_text())['archive_sha256'])
  r=self.root/'restored';r.mkdir();subprocess.run(['tar','--numeric-owner','--same-owner','--same-permissions','--acls','--xattrs','--xattrs-include=*','-xzf',str(out/'archive.tar.gz'),'-C',str(r)],check=True);self.assertEqual(before,a.manifest(r/'source'))
 def test_space_stop_preserves_source(self):
  with patch.object(a.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(100,99,1)):
   with self.assertRaises(a.Blocked):self.archive()
  self.assertTrue((self.source/'file').exists());self.assertEqual(list(self.out.iterdir()),[])
 def test_active_stop_preserves_source(self):
  def active(_): raise a.Blocked('active')
  with self.assertRaises(a.Blocked):self.archive(active)
  self.assertTrue(self.source.exists());self.assertFalse(any(x.name.startswith('.archive-stage-') for x in self.out.iterdir()))
 def test_corrupt_archive_fails_restore(self):
  out=self.archive();f=out/'archive.tar.gz';f.write_bytes(f.read_bytes()[:-9]);self.assertNotEqual(subprocess.run(['tar','-tzf',str(f)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode,0)
 def test_changed_source_is_rejected(self):
  orig=a.manifest;count=[0]
  def changing(p):
   count[0]+=1
   if count[0]==2:(self.source/'file').write_bytes(b'changed')
   return orig(p)
  with patch.object(a,'manifest',side_effect=changing):
   with self.assertRaises(a.Blocked):self.archive()
  self.assertTrue(self.source.exists());self.assertFalse(any(x.name.startswith('.archive-stage-') for x in self.out.iterdir()))
 def test_interrupted_archive_cleans_stage(self):
  with patch.object(a,'create_archive',side_effect=a.Blocked('SIGTERM')):
   with self.assertRaises(a.Blocked):self.archive()
  self.assertTrue(self.source.exists());self.assertFalse(any(x.name.startswith('.archive-stage-') for x in self.out.iterdir()))
 def test_proc_guard_detects_live_cwd_or_inaccessible_proc(self):
  proc=subprocess.Popen(['sleep','20'],cwd=self.source)
  try:
   with self.assertRaises(a.Blocked): a.check_processes(self.source)
  finally:
   proc.terminate();proc.wait()
 def test_stream_rejects_corrupt_and_changed_metadata(self):
  from stream_verify import verify, VerificationError
  before=a.manifest(self.source); out=self.archive(); archive=out/'archive.tar.gz'
  altered=dict(before[0]); altered['file']=dict(altered['file'],mode=0o777)
  with self.assertRaises(VerificationError): verify(archive,'source',(altered,before[1]))
  data=archive.read_bytes();archive.write_bytes(data[:-8])
  with self.assertRaises(VerificationError): verify(archive,'source',before)
 def test_stream_does_not_extract(self):
  with patch.object(a,'create_archive',wraps=a.create_archive) as creation, patch.object(a.shutil,'rmtree',wraps=a.shutil.rmtree):
   out=self.archive();self.assertTrue((out/'archive.tar.gz').exists());self.assertTrue(creation.called)
   self.assertFalse((out/'restore').exists())
 def test_space_during_write_preserves_source(self):
  original=a.shutil.disk_usage; count=[0]
  def space(p):
   count[0]+=1
   return original(p) if count[0]==1 else shutil._ntuple_diskusage(100,99,1)
  with patch.object(a.shutil,'disk_usage',side_effect=space):
   with self.assertRaises(a.Blocked): self.archive()
  self.assertTrue(self.source.exists());self.assertFalse(any(x.name.startswith('.archive-stage-') for x in self.out.iterdir()))
 def test_journal_persisted_when_interrupted_and_source_retained(self):
  import json
  with patch.object(a,'create_archive',side_effect=a.Blocked('interrupted')):
   with self.assertRaises(a.Blocked): self.archive()
  journal=json.loads((self.out/'source.journal.json').read_text())
  self.assertEqual(journal['state'],'staging');self.assertTrue(journal['source_retained'])
  self.assertTrue((self.source/'file').exists())
 def test_sigkill_leaves_journal_and_original(self):
  import json, multiprocessing, signal, time
  ctx=multiprocessing.get_context('fork'); ready=ctx.Event()
  def worker():
   def interrupted(source,archive,destination):
    archive.write_bytes(b'partial');ready.set();time.sleep(30)
   a.create_archive=interrupted
   a.archive_one(self.source,self.out,1,process_check=lambda _:None)
  p=ctx.Process(target=worker);p.start()
  try:
   self.assertTrue(ready.wait(5));os.kill(p.pid,signal.SIGKILL);p.join(5)
   self.assertEqual(p.exitcode,-signal.SIGKILL)
   self.assertEqual(json.loads((self.out/'source.journal.json').read_text())['state'],'staging')
   self.assertTrue((self.source/'file').exists())
   self.assertTrue(any(x.name.startswith('.archive-stage-') for x in self.out.iterdir()))
  finally:
   if p.is_alive(): p.kill();p.join()
 def test_real_concurrent_writer_detected(self):
  import multiprocessing
  ctx=multiprocessing.get_context('fork');start=ctx.Event();done=ctx.Event()
  def writer():
   start.wait(5);(self.source/'file').write_bytes(b'changed by other process');done.set()
  proc=ctx.Process(target=writer);proc.start();original=a.create_archive
  def archive_then_race(*args):
   original(*args);start.set()
   if not done.wait(5):raise RuntimeError('writer timed out')
  try:
   with patch.object(a,'create_archive',side_effect=archive_then_race):
    with self.assertRaises(a.Blocked):self.archive()
   self.assertTrue(self.source.exists())
  finally:
   proc.join(5)
   if proc.is_alive():proc.kill();proc.join()
 def test_external_hardlink_blocked(self):
  os.link(self.source/'file', self.root/'outside-link')
  with self.assertRaises(a.Blocked): self.archive()
  self.assertTrue((self.source/'file').exists());self.assertTrue((self.root/'outside-link').exists())
 def test_real_posix_acl_and_binary_xattr_roundtrip(self):
  import struct
  raw=struct.pack('<I',2)+b''.join(struct.pack('<HHI',tag,perm,q) for tag,perm,q in [(1,7,0xffffffff),(2,4,12345),(4,5,0xffffffff),(16,5,0xffffffff),(32,0,0xffffffff)])
  os.setxattr(self.source/'file','system.posix_acl_access',raw)
  os.setxattr(self.source,'system.posix_acl_default',raw)
  os.setxattr(self.source/'file','user.binary',b'\x00\xff\x80test')
  before=a.manifest(self.source);out=self.archive();r=self.root/'acl_restore';r.mkdir()
  subprocess.run(['tar','--numeric-owner','--same-owner','--same-permissions','--acls','--xattrs','--xattrs-include=*','-xzf',str(out/'archive.tar.gz'),'-C',str(r)],check=True)
  self.assertEqual(before,a.manifest(r/'source'))
 def test_acl_is_blocked_not_silently_lost(self):
  from stream_verify import verify, VerificationError
  before=a.manifest(self.source);out=self.archive(); records=dict(before[0]);records['file']=dict(records['file']);records['file']['xattrs']={'system.posix_acl_access':'00'}
  with self.assertRaises(VerificationError):verify(out/'archive.tar.gz','source',(records,before[1]))
 def test_second_archive_cannot_overwrite(self):
  self.archive()
  with self.assertRaises(a.Blocked):self.archive()
  self.assertTrue(self.source.exists())
if __name__=='__main__':unittest.main()
