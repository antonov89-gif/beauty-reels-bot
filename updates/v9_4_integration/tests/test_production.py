import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from production import compile_shots,apply_reference
class Storyboard(unittest.TestCase):
 def test_scaling_and_schema(self):
  p={'scenes':[{'start':0,'end':2,'title':'Wind','visual':{'kind':'sphere','color':'#123abc'}},{'start':2,'end':4,'description':'Water','visual':{'kind':'cube','color':'#123456'}}]}
  s=compile_shots(p,8);self.assertEqual((s[0]['end'],s[1]['start'],s[1]['end']),(4,4,8))
  p['scenes'][1]['start']=3
  with self.assertRaises(ValueError):compile_shots(p,8)
  p['scenes'][1]['start']=2;p['scenes'][1]['visual']['kind']='script'
  with self.assertRaises(ValueError):compile_shots(p,8)
 def test_visual_bounds_and_unsupported(self):
  scene={'start':0,'end':1,'description':'A','visual':{'kind':'cube','color':'#abcdef','particles':100,'metalness':.5}}
  self.assertEqual(compile_shots({'scenes':[scene]},1)[0]['visual']['particles'],100)
  for key,value in [('particles',301),('metalness',-1),('motion_blur',True),('particles',1.5)]:
   v=scene['visual'].copy();v[key]=value
   with self.assertRaises(ValueError):compile_shots({'scenes':[dict(scene,visual=v)]},1)
 def test_reference_is_explicit_bounded_mapping(self):
  p={'scenes':[{'start':0,'end':1,'title':'A','visual':{'kind':'cube','color':'#ffffff'}},{'start':1,'end':2,'title':'B','visual':{'kind':'sphere','color':'#ffffff'}}]}
  shots=compile_shots(p,8)
  ref={'schema':'v94-reference-montage/1','shots':[{'source_start':0,'source_end':1,'mean_rgb':[1,2,3],'camera_estimate':'static'},{'source_start':1,'source_end':4,'camera_estimate':'pan'}]}
  out=apply_reference(shots,ref);self.assertEqual(out[0]['end'],2);self.assertEqual(out[1]['end'],8);self.assertEqual(out[0]['visual']['color'],'#010203');self.assertEqual(out[0]['visual']['camera_speed'],0);self.assertEqual(out[1]['visual']['camera_speed'],.3)
  ref['shots'].pop()
  with self.assertRaises(ValueError):apply_reference(out,ref)
 def test_nonfinite(self):
  with self.assertRaises(ValueError):compile_shots({'scenes':[{'start':0,'end':float('nan'),'visual':{'kind':'cube','color':'#123456'}}]},1)
if __name__=='__main__':unittest.main()
