import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from production import compile_shots
class Storyboard(unittest.TestCase):
 def test_scaling_and_schema(self):
  p={'scenes':[{'start':0,'end':2,'title':'Wind','visual':{'kind':'sphere','color':'#123abc'}},{'start':2,'end':4,'description':'Water','visual':{'kind':'cube','color':'#123456'}}]}
  s=compile_shots(p,8);self.assertEqual((s[0]['end'],s[1]['start'],s[1]['end']),(4,4,8))
  p['scenes'][1]['start']=3
  with self.assertRaises(ValueError):compile_shots(p,8)
  p['scenes'][1]['start']=2;p['scenes'][1]['visual']['kind']='script'
  with self.assertRaises(ValueError):compile_shots(p,8)
 def test_nonfinite(self):
  with self.assertRaises(ValueError):compile_shots({'scenes':[{'start':0,'end':float('nan'),'visual':{'kind':'cube','color':'#123456'}}]},1)
if __name__=='__main__':unittest.main()
