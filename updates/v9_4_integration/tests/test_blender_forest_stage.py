import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import scene_director as d,blender_forest_stage as f
class ForestPlanTests(unittest.TestCase):
 def scene(self):return {'id':'meeting','kind':'character','start_frame':0,'end_frame':12,'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/fox.glb','sha256':'a'*64}],'characters':[{'action':'Walk'},{'action':'Survey'}],'environment':{'shot':'meeting'}}
 def plan(self,s):return d.compile_plan({'schema':'v94-scenes/1','fps':12,'width':160,'height':284,'scenes':[s]})['scenes'][0]
 def test_two_independent_actions_are_mapped(self):
  scene=self.plan(self.scene());self.assertEqual(scene['selected_engine'],'blender');self.assertEqual(scene['blockers'],[])
 def test_unsupported_fields_and_missing_actor_are_blocked(self):
  scene=self.scene();scene['characters'].pop();scene['camera']={'custom':'code'};result=self.plan(scene)
  self.assertIn('forest_shot_requires_two_characters',result['blockers']);self.assertIn('camera_not_mapped_to_renderer',result['blockers'])
  scene=self.scene();scene['characters'][0]['code']='not allowed';self.assertIn('characters_format_not_supported',self.plan(scene)['blockers'])
 def test_no_plan_refuses_before_creating_output(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)
   with self.assertRaises(ValueError):f.run(p,{'stages':{}},lambda:None,'meeting','/bin/true','/bin/true','/bin/true')
   self.assertFalse((p/'director_scenes').exists())
if __name__=='__main__':unittest.main()
