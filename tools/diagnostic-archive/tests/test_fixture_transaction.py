import importlib.util, json, multiprocessing, os, pathlib, signal, struct, sys, tempfile, time, unittest
P=pathlib.Path(__file__).resolve().parents[1];sys.path[:0]=[str(P/'scripts'),str(P/'tests')]
import archive_diagnostics as a, fixture_transaction as tx

class FixtureTransaction(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix='fixture-transaction-',dir='/tmp');self.root=pathlib.Path(self.tmp.name)
  (self.root/'ONLY_SYNTHETIC_FIXTURE').touch();(self.root/'private').mkdir(mode=0o700);(self.root/'source').mkdir()
  f=self.root/'source'/'file';f.write_bytes(b'synthetic-only');os.setxattr(f,'user.test',b'\x00\xff');os.link(f,self.root/'source'/'hardlink');(self.root/'source'/'link').symlink_to('file')
  acl=struct.pack('<I',2)+b''.join(struct.pack('<HHI',tag,perm,q) for tag,perm,q in [(1,7,0xffffffff),(2,4,12345),(4,5,0xffffffff),(16,5,0xffffffff),(32,0,0xffffffff)])
  os.setxattr(f,'system.posix_acl_access',acl);os.setxattr(self.root/'source','system.posix_acl_default',acl)
 def tearDown(self):self.tmp.cleanup()
 def test_full_fixture_transaction_and_restore(self):
  snap=a.manifest(self.root/'source');tx.run(self.root);self.assertFalse((self.root/'source').exists());self.assertEqual(json.loads((self.root/'transaction.json').read_text())['state'],'archived')
  tx.restore(self.root,snap);self.assertEqual(a.manifest(self.root/'source'),snap)
 def test_sigkill_each_durable_stage_and_restore(self):
  for stage in ('verified','quarantined','deleting','archived'):
   with self.subTest(stage=stage):
    if stage!='verified':
     # Separate new fixture per stage; never reuse a prior transaction.
     self.tearDown();self.setUp()
    snap=a.manifest(self.root/'source');ctx=multiprocessing.get_context('fork');ready=ctx.Event()
    def hook(state):
     if state==stage: ready.set();time.sleep(30)
    p=ctx.Process(target=tx.run,args=(self.root,hook));p.start()
    try:
     self.assertTrue(ready.wait(5));os.kill(p.pid,signal.SIGKILL);p.join(5);self.assertEqual(p.exitcode,-signal.SIGKILL)
     tx.restore(self.root,snap);self.assertEqual(a.manifest(self.root/'source'),snap)
    finally:
     if p.is_alive():p.kill();p.join()
 def test_crash_between_rename_and_journal_or_during_delete(self):
  for scenario in ('after_rename','partial_delete'):
   with self.subTest(scenario=scenario):
    if scenario=='partial_delete': self.tearDown();self.setUp()
    snap=a.manifest(self.root/'source');ctx=multiprocessing.get_context('fork');ready=ctx.Event()
    def worker():
     if scenario=='after_rename':
      old=tx.save
      def crash_before_save(root,data):
       if data['state']=='quarantined':ready.set();time.sleep(30)
       return old(root,data)
      tx.save=crash_before_save
     else:
      old=tx.shutil.rmtree
      def partial(path,*args,**kw):
       if pathlib.Path(path).name=='source.fixture-tomb':
        os.unlink(pathlib.Path(path)/'file');ready.set();time.sleep(30)
       return old(path,*args,**kw)
      tx.shutil.rmtree=partial
     tx.run(self.root)
    p=ctx.Process(target=worker);p.start()
    try:
     self.assertTrue(ready.wait(5));os.kill(p.pid,signal.SIGKILL);p.join(5)
     tx.restore(self.root,snap);self.assertEqual(a.manifest(self.root/'source'),snap)
    finally:
     if p.is_alive():p.kill();p.join()
 def test_tampered_archive_never_restores(self):
  snap=a.manifest(self.root/'source');tx.run(self.root);f=self.root/'private/source/archive.tar.gz';f.write_bytes(f.read_bytes()[:-8])
  with self.assertRaises(tx.FixtureError):tx.restore(self.root,snap)
  self.assertFalse((self.root/'source').exists())
if __name__=='__main__':unittest.main()
