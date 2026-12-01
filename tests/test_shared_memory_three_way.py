import importlib.util,json,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('threeway',Path(__file__).resolve().parents[1]/'scripts/shared-memory-three-way.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Tests(unittest.TestCase):
 def test_nonoverlap(self):
  v,c=m.merge({'a':1,'b':2},{'a':3,'b':2},{'a':1,'b':4});self.assertEqual(v,{'a':3,'b':4});self.assertEqual(c,[])
 def test_nested_deletion_and_unchanged(self):
  v,c=m.merge({'x':{'a':1,'b':2}},{'x':{'b':2}},{'x':{'a':1,'b':3}});self.assertEqual(v,{'x':{'b':3}});self.assertEqual(c,[])
 def test_conflict_and_arrays_atomic(self):
  _,c=m.merge({'a':[1]},{'a':[1,2]},{'a':[1,3]});self.assertEqual(c,[('a',)])
 def test_same_change_not_conflict(self):
  v,c=m.merge({'x':1},{'x':2},{'x':2});self.assertEqual(v,{'x':2});self.assertEqual(c,[])
 def test_conflict_writes_nothing(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d); paths=[]
   for name,val in [('base',{'x':1}),('left',{'x':2}),('right',{'x':3})]:
    f=p/name;f.write_text(json.dumps(val));paths.append(str(f))
   out=p/'out';self.assertEqual(m.main(paths+[str(out)]),2);self.assertFalse(out.exists())
 def test_output_does_not_overwrite(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);f=p/'x';f.write_text('{}')
   with self.assertRaisesRegex(ValueError,'unsafe_output'):m.main([str(f),str(f),str(f),str(f)])
if __name__=='__main__':unittest.main()
