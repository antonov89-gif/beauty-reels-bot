import importlib.util,os,pathlib,subprocess,sys,tempfile,unittest
from unittest import mock
P=pathlib.Path
# The pinned private implementation remains outside the public test source.
sys.path.insert(0,sys.argv.pop(1))
spec=importlib.util.spec_from_file_location('deploy',P(__file__).with_name('factory-toolbox-integrate.py'));d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)
class Safety(unittest.TestCase):
 def test_existing_file_not_overwritten(self):
  with tempfile.TemporaryDirectory() as t:
   p=P(t)/'old';p.write_bytes(b'preserve')
   with self.assertRaises(FileExistsError):d.private_new(p,b'new')
   self.assertEqual(p.read_bytes(),b'preserve')
 def test_destination_symlink_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   p=P(t)/'link';p.symlink_to(P(t)/'not-created')
   with self.assertRaises(FileExistsError):d.private_new(p,b'new')
   self.assertFalse((P(t)/'not-created').exists())
 def test_parent_symlink_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   (P(t)/'real').mkdir();(P(t)/'link').symlink_to(P(t)/'real')
   with self.assertRaises(ValueError):d.private_new(P(t)/'link/a',b'new')
 def test_source_regular_exact_bytes(self):
  with tempfile.TemporaryDirectory() as t:
   p=P(t)/'memory.md';p.write_bytes(b'original memory\n');self.assertEqual(d.source_bytes(p),p.read_bytes())
 def test_source_symlink_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   p=P(t)/'memory.md';p.write_bytes(b'original');q=P(t)/'link';q.symlink_to(p)
   with self.assertRaises(OSError):d.source_bytes(q)
 def test_source_fifo_rejected_without_block(self):
  with tempfile.TemporaryDirectory() as t:
   p=P(t)/'fifo';os.mkfifo(p)
   with self.assertRaises(ValueError):d.source_bytes(p)
 def test_original_secret_gate_preserved(self):
  self.assertTrue(d.scan_text('password='+('q'*32)))
  self.assertFalse(d.scan_text('Approved budget is zero.'))
 def test_native_mcp_uses_clean_environment(self):
  for config in d.definitions().values():
   self.assertEqual(config['command'][:2],['/usr/bin/env','-i'])
   self.assertNotIn('OPENAI_API_KEY',' '.join(config['command']))
   self.assertIn('HEADROOM_OFFLINE=1',config['command'])
  self.assertIn('--read-only',d.definitions()['factory-memory']['command'])
 def test_absolute_tar_backup_comparison(self):
  with tempfile.TemporaryDirectory() as t:
   p=P(t)/'original';p.mkdir();(p/'memory').write_bytes(b'original');os.link(p/'memory',p/'hardlink');(p/'symlink').symlink_to('memory')
   archive=P(t)/'backup.tar'
   subprocess.run(['tar','--acls','--xattrs','--numeric-owner','-cpf',str(archive),str(p)],check=True,capture_output=True)
   cp=subprocess.run(['tar','-C','/','--acls','--xattrs','--compare','-f',str(archive)],capture_output=True);self.assertEqual(cp.returncode,0)
   (p/'memory').write_bytes(b'changed')
   cp=subprocess.run(['tar','-C','/','--compare','-f',str(archive)],capture_output=True);self.assertNotEqual(cp.returncode,0)
if __name__=='__main__':unittest.main()
