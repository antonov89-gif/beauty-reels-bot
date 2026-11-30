import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import scene_director,scene_draft,scene_fork
class DraftTests(unittest.TestCase):
 def fixture(self,root,odd=False):
  src=root/'full';src.mkdir();(src/'.lock').touch();(src/'assets').mkdir();asset=src/'assets/a.glb';asset.write_bytes(b'fixture');h=scene_fork.sha(asset)
  def scene(i,start,end):return {'id':i,'kind':'character','start_frame':start,'end_frame':end,'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/a.glb','sha256':h}],'characters':[{'action':'Walk'}],'environment':{'shot':'hook'}}
  boundary=91 if odd else 90
  spec={'schema':'v94-scenes/1','width':1080,'height':1920,'fps':30,'voice':{'stage':'voice'},'subtitles':{'stage':'subtitles'},'scenes':[scene('a',0,boundary),scene('b',boundary,990)]}
  p=src/'scene_plan.json';p.write_text(json.dumps(scene_director.compile_plan(spec)));stages={'scene_plan':{'artifact':p.name,'sha256':scene_fork.sha(p)}}
  for name in ('voice','subtitles'):
   a=src/(name+'.bin');a.write_bytes(name.encode());stages[name]={'artifact':a.name,'sha256':scene_fork.sha(a)}
  (src/'state.json').write_text(json.dumps({'schema':'v94-factory/1','stages':stages}));return src
 def test_exact_draft_copies_inputs_without_touching_source(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);src=self.fixture(root);before=scene_fork.sha(src/'state.json');dest=root/'draft';out=scene_draft.create(src,dest)
   self.assertEqual((out['draft_width'],out['draft_height'],out['draft_fps'],out['draft_frames']),(360,640,15,495));plan=json.loads((dest/'scene_plan.json').read_text())
   self.assertEqual((plan['scenes'][0]['end_frame'],plan['total_frames']),(45,495));self.assertEqual((dest/'subtitles.bin').read_bytes(),b'subtitles');self.assertEqual(scene_fork.sha(src/'state.json'),before)
 def test_odd_boundaries_refused_before_target_creation(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);src=self.fixture(root,True)
   with self.assertRaisesRegex(ValueError,'exactly'):scene_draft.create(src,root/'draft')
   self.assertFalse((root/'draft').exists())
 def test_source_revision_precondition_checked_inside_lock(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);src=self.fixture(root);plan=json.loads((src/'scene_plan.json').read_text());spec={'schema':'v94-scenes/1','width':1080,'height':1920,'fps':30,'voice':{'stage':'voice'},'subtitles':{'stage':'subtitles'},'scenes':[x['specification'] for x in plan['scenes']]};s=root/'spec.json';s.write_text(json.dumps(spec))
   with self.assertRaisesRegex(ValueError,'source plan changed'):scene_fork.fork(src,root/'draft',s,expected_source_plan='0'*64)
   self.assertFalse((root/'draft').exists())
if __name__=='__main__':unittest.main()
