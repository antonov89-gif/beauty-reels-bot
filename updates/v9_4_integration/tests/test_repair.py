import hashlib,json,sqlite3,sys,tempfile,types,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from repair import safe_artifact,repair
class RepairSafety(unittest.TestCase):
 def test_artifact_hash_and_traversal(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d);(job/'x').write_text('ok');h=hashlib.sha256(b'ok').hexdigest()
   self.assertEqual(str(safe_artifact(job,{'artifact':'x','sha256':h})),'x')
   with self.assertRaises(ValueError):safe_artifact(job,{'artifact':'../x','sha256':h})
   (job/'link').symlink_to(job/'x')
   with self.assertRaises(ValueError):safe_artifact(job,{'artifact':'link','sha256':h})
   with self.assertRaises(ValueError):safe_artifact(job,{'artifact':'x','sha256':'0'*64})
 def test_existing_target_and_symlink_source_refused(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);src=root/'job';src.mkdir();(src/'.lock').touch();dst=root/'existing';dst.mkdir();args=types.SimpleNamespace()
   with self.assertRaisesRegex(ValueError,'target must not exist'):repair(src,dst,args)
   link=root/'link';link.symlink_to(src)
   with self.assertRaisesRegex(ValueError,'unsafe source'):repair(link,root/'new',args)
   self.assertFalse((root/'new').exists())
if __name__=='__main__':unittest.main()
