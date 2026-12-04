import gzip,hashlib,importlib.util,json,os,sqlite3,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('storage',ROOT/'storage.py');s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
def save(path,value):
 path=Path(path);path.write_text(json.dumps(value));path.chmod(0o600)
class Storage(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.root.chmod(0o700)
 def tearDown(self):self.tmp.cleanup()
 def test_full_catalog_and_price_roundtrip(self):
  value={'provider':[{'models':{'fast':{'cost':{'input':0.125,'output':7,'cache':{'read':0,'write':2}},'unknown':[None,True,False,10**19,'Unicode: память']}}}]*3,'missing':None}
  before=json.loads(json.dumps(value));p=self.root/'state-diff.json';m=s.packed(p,value,save)
  self.assertEqual(s.read(p),before);self.assertEqual(value,before);self.assertFalse(m['fields_omitted']);self.assertFalse(p.exists())
  self.assertEqual((self.root/'state-diff.json.gz').stat().st_mode&0o777,0o600)
 def test_price_difference_remains_visible(self):
  a=self.root/'before.json';b=self.root/'after.json';s.packed(a,{'price':1},save);s.packed(b,{'price':2},save)
  self.assertNotEqual(s.read(a),s.read(b))
 def test_existing_evidence_never_overwritten(self):
  p=self.root/'state-diff.json';s.packed(p,{'first':1},save);before=(self.root/'state-diff.json.gz').read_bytes()
  with self.assertRaises(ValueError):s.packed(p,{'second':2},save)
  self.assertEqual((self.root/'state-diff.json.gz').read_bytes(),before)
 def test_output_symlink_refused(self):
  target=self.root/'target';target.write_text('preserved');(self.root/'x.json.gz').symlink_to(target)
  with self.assertRaises(ValueError):s.packed(self.root/'x.json',{},save)
  self.assertEqual(target.read_text(),'preserved')
 def test_directory_permissions_refused(self):
  self.root.chmod(0o755)
  with self.assertRaises(ValueError):s.packed(self.root/'x.json',{},save)
 def test_corruption_detected(self):
  p=self.root/'x.json';s.packed(p,{'data':'retained'},save);(self.root/'x.json.gz').write_bytes(b'corrupt')
  with self.assertRaises(ValueError):s.read(p)
 def test_invalid_numeric_metadata_rejected(self):
  with self.assertRaises(ValueError):s.packed(self.root/'x.json',{'price':float('nan')},save)
  self.assertFalse((self.root/'x.json.gz').exists());self.assertEqual(list(self.root.glob('*.tmp')),[])
 def test_fresh_seed_shares_backup_not_live_database(self):
  import shutil
  live=self.root/'live.db'
  with sqlite3.connect(live) as db:db.execute('create table session(id text)');db.execute("insert into session values ('preserved')")
  def snapshot(source,backup):
   if backup is not None:shutil.copyfile(source,backup)
   with sqlite3.connect(source) as db:return db.execute('select * from session order by id').fetchall()
  d=SimpleNamespace(private_save=save);a=SimpleNamespace(database_snapshot=snapshot);folder=self.root/'.local/state/opencode-rollout/1234';folder.mkdir(mode=0o700,parents=True)
  s.activate(d,a,folder,live)
  seed=Path(tempfile.mkdtemp(prefix='catalog-preflight-',dir='/var/tmp')) if os.access('/var/tmp',os.W_OK) else None
  if seed is None:self.skipTest('Writable /var/tmp required for the actual seed boundary')
  try:
   seed.chmod(0o700);save(seed/'input.json',{'server':{'env':{'HOME':str(self.root)}}})
   expected=a.database_snapshot(live,seed/'seed.db');fresh=folder/'opencode.db'
   self.assertNotEqual(live.stat().st_ino,fresh.stat().st_ino);self.assertFalse((seed/'seed.db').exists());self.assertEqual(fresh.stat().st_nlink,1)
   self.assertEqual(s.seed_path(seed),fresh)
   self.assertEqual(a.database_snapshot(live,fresh),expected)
   before=hashlib.sha256(fresh.read_bytes()).hexdigest()
   with sqlite3.connect(live) as db:db.execute("insert into session values ('later')")
   with self.assertRaises(ValueError):a.database_snapshot(live,fresh)
   self.assertEqual(hashlib.sha256(fresh.read_bytes()).hexdigest(),before)
  finally:shutil.rmtree(seed)
 def test_second_controlled_attempt_refused(self):
  import sys
  sys.path.insert(0,str(ROOT));import extension
  folder=self.root/'tx';folder.mkdir(mode=0o700)
  (self.root/'.local/state').mkdir(mode=0o700,parents=True)
  m=SimpleNamespace(r=SimpleNamespace(Gate=ValueError),b=SimpleNamespace(sync_dir=lambda p:None),save=save)
  journal={'server':{'env':{'HOME':str(self.root)}}}
  extension.consume_attempt(m,folder,journal);receipt=Path(journal['attempt_receipt']);before=receipt.read_bytes()
  with self.assertRaises(FileExistsError):extension.consume_attempt(m,folder,journal)
  self.assertEqual(receipt.read_bytes(),before)
if __name__=='__main__':unittest.main()
