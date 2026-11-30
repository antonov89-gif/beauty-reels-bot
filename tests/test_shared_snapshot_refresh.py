import importlib.util,io,json,hashlib,tarfile,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('refresh',Path(__file__).resolve().parents[1]/'scripts/refresh-shared-snapshot.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def archive(rev,files):
 meta={'schema':'arena-reference-snapshot/v1','revision':rev,'files':{k:hashlib.sha256(v).hexdigest() for k,v in files.items()}}
 b=io.BytesIO()
 with tarfile.open(fileobj=b,mode='w:gz') as t:
  for name,data in [('SNAPSHOT.json',json.dumps(meta).encode())]+list(files.items()):
   info=tarfile.TarInfo(name);info.size=len(data);t.addfile(info,io.BytesIO(data))
 return b.getvalue(),meta
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);(self.root/'snapshots').mkdir();self.old='a'*40;self.new='b'*40
  raw,meta=archive(self.old,{'x/a':b'old'});rev,manifest,files=m.parse_archive(raw);p=self.root/'snapshots'/rev;(p/'x').mkdir(parents=True);(p/'x/a').write_bytes(files['x/a']);(p/'SNAPSHOT.json').write_bytes(manifest)
  self.pointer={'schema':'arena-reference-active/v1','revision':rev,'snapshot_manifest_sha256':m.digest(manifest)};(self.root/'ACTIVE.json').write_text(json.dumps(self.pointer))
  self.raw,_=archive(self.new,{'x/a':b'new'})
 def tearDown(self):self.tmp.cleanup()
 def test_refresh_and_idempotent(self):
  self.assertEqual(m.refresh(self.root,self.old,self.raw),(self.new,1));self.assertEqual((self.root/'snapshots'/self.old/'x/a').read_bytes(),b'old');self.assertEqual(m.refresh(self.root,self.new,self.raw),(self.new,1))
 def test_conflict_preserves_pointer(self):
  with self.assertRaisesRegex(RuntimeError,'conflict_active_revision'):m.refresh(self.root,'c'*40,self.raw)
  self.assertEqual(json.loads((self.root/'ACTIVE.json').read_text()),self.pointer)
 def test_modified_snapshot_refused(self):
  (self.root/'snapshots'/self.old/'x/a').write_bytes(b'changed')
  with self.assertRaisesRegex(RuntimeError,'snapshot_changed'):m.refresh(self.root,self.old,self.raw)
  self.assertFalse((self.root/'snapshots'/self.new).exists())
 def test_traversal_refused(self):
  raw,_=archive(self.new,{'../outside':b'bad'})
  with self.assertRaisesRegex(RuntimeError,'unsafe_archive'):m.refresh(self.root,self.old,raw)
 def test_existing_target_must_match(self):
  p=self.root/'snapshots'/self.new;p.mkdir();(p/'SNAPSHOT.json').write_bytes(b'bad')
  with self.assertRaisesRegex(RuntimeError,'manifest_changed'):m.refresh(self.root,self.old,self.raw)
 def test_symlink_refused(self):
  path=self.root/'snapshots'/self.old/'x/a';path.unlink();path.symlink_to('/etc/passwd')
  with self.assertRaisesRegex(RuntimeError,'snapshot_changed'):m.refresh(self.root,self.old,self.raw)
if __name__=='__main__':unittest.main()
