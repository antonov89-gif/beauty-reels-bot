import os,sys,tempfile,subprocess,json,unittest,signal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent));import file_pack as p
class Tests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.src=self.root/'source';self.src.mkdir();self.file=self.src/'artifact';self.file.write_bytes(b'fixture-only'*1000);self.file.chmod(0o600);self.original=p.record(self.file)
 def tearDown(self):self.temp.cleanup()
 def test_roundtrip(self):
  d=p.pack(self.file,self.root/'archive');self.assertFalse(self.file.exists());self.assertEqual(d['state'],'archived');out=self.root/'restored';out.mkdir();subprocess.run(['tar','-xzf',str(self.root/'archive/archive.tar.gz'),'-C',str(out)],check=True);self.assertEqual(p.record(out/'artifact'),self.original)
 def test_open_writer_blocks(self):
  with self.file.open('r+b') as writer:
   with self.assertRaises(OSError):p.pack(self.file,self.root/'archive')
  self.assertEqual(p.record(self.file),self.original)
 def test_foreign_mapping_blocks(self):
  code='import mmap,sys;f=open(sys.argv[1],"r+b");m=mmap.mmap(f.fileno(),0);f.close();print("READY",flush=True);sys.stdin.read()'
  proc=subprocess.Popen([sys.executable,'-c',code,str(self.file)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
  try:
   self.assertEqual(proc.stdout.readline().strip(),'READY')
   with self.assertRaises(OSError):p.pack(self.file,self.root/'archive')
  finally:proc.communicate(input='')
  self.assertEqual(p.record(self.file),self.original)
 def test_crash_recovery(self):
  for phase in ('prepared','fenced','verified','unlinked'):
   source=self.root/phase;source.mkdir();f=source/'artifact';f.write_bytes(b'crash fixture'*3000);before=p.record(f);archive=self.root/(phase+'-archive')
   code='import sys,os,signal;sys.path.insert(0,sys.argv[1]);import file_pack as p;p.pack(sys.argv[2],sys.argv[3],lambda phase:os.kill(os.getpid(),signal.SIGKILL) if phase==sys.argv[4] else None)'
   proc=subprocess.run([sys.executable,'-c',code,str(Path(p.__file__).parent),str(f),str(archive),phase]);self.assertEqual(proc.returncode,-signal.SIGKILL)
   p.recover(archive/'journal.json')
   if phase=='unlinked':p.verify(archive/'archive.tar.gz','artifact',({'':before},[]))
   else:self.assertEqual(p.record(f),before)
if __name__=='__main__':unittest.main()
