import hashlib,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import scene_director,scene_fork
class SceneForkTests(unittest.TestCase):
 def test_copy_only_unchanged_scene_and_preserve_source(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);src=root/'source';src.mkdir();(src/'.lock').touch();(src/'assets').mkdir();asset=src/'assets/model.glb';asset.write_bytes(b'test-asset');h=hashlib.sha256(asset.read_bytes()).hexdigest()
   def s(i,start,action):return {'id':i,'kind':'character','start_frame':start,'end_frame':start+12,'preset':'trusted_glb','assets':[{'format':'glb','reference':'assets/model.glb','sha256':h}],'animation':[{'action':action}]}
   spec={'schema':'v94-scenes/1','fps':12,'width':160,'height':284,'scenes':[s('a',0,'Walk'),s('b',12,'Run')]};plan=scene_director.compile_plan(spec);pp=src/'scene_plan.json';pp.write_text(json.dumps(plan));stages={'scene_plan':{'artifact':pp.name,'sha256':scene_fork.sha(pp)}}
   for name in ('a','b'):
    clip=src/'director_scenes'/name/'scene.mp4';clip.parent.mkdir(parents=True);clip.write_bytes(name.encode());stages['director_scene_'+name]={'artifact':clip.relative_to(src).as_posix(),'sha256':scene_fork.sha(clip),'fingerprint':'fixture'}
   state=src/'state.json';state.write_text(json.dumps({'schema':'v94-factory/1','topic':'fixture','stages':stages}));before=scene_fork.sha(state)
   spec['scenes'][1]['animation'][0]['action']='Survey';new=root/'new.json';new.write_text(json.dumps(spec));result=scene_fork.fork(src,root/'derived',new)
   self.assertEqual((result['reusable_scenes'],result['new_or_changed_scenes']),(1,1));self.assertEqual(before,scene_fork.sha(state));self.assertTrue((root/'derived/director_scenes/a/scene.mp4').is_file());self.assertFalse((root/'derived/director_scenes/b').exists())
   with self.assertRaises(ValueError):scene_fork.fork(src,root/'derived',new)
 def test_forest_revision_preserves_explicit_timed_subtitles(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);src=root/'source';src.mkdir();(src/'.lock').touch();(src/'assets').mkdir();asset=src/'assets/model.glb';asset.write_bytes(b'trusted-fixture');h=scene_fork.sha(asset)
   def scene(name,start,action):return {'id':name,'kind':'character','start_frame':start,'end_frame':start+12,'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/model.glb','sha256':h}],'characters':[{'action':'Walk'},{'action':action}],'environment':{'shot':'meeting'}}
   spec={'schema':'v94-scenes/1','fps':12,'width':160,'height':284,'voice':{'stage':'voice'},'subtitles':{'stage':'subtitles'},'scenes':[scene('a',0,'Run'),scene('b',12,'Run')]}
   oldplan=scene_director.compile_plan(spec);pp=src/'scene_plan.json';pp.write_text(json.dumps(oldplan));stages={'scene_plan':{'artifact':pp.name,'sha256':scene_fork.sha(pp)}}
   for name in ('a','b'):
    clip=src/'director_scenes'/name/'scene.mp4';clip.parent.mkdir(parents=True);clip.write_bytes(name.encode());stages['director_scene_'+name]={'artifact':clip.relative_to(src).as_posix(),'sha256':scene_fork.sha(clip),'fingerprint':'fixture'}
   for name,file in (('voice','voice.wav'),('subtitles','subtitles.srt')):
    p=src/file;p.write_bytes(name.encode());stages[name]={'artifact':file,'sha256':scene_fork.sha(p)}
   state=src/'state.json';state.write_text(json.dumps({'schema':'v94-factory/1','stages':stages}));before=scene_fork.sha(state)
   spec['scenes'][1]['characters'][1]['action']='Walk';new=root/'revision.json';new.write_text(json.dumps(spec));dest=root/'revision';result=scene_fork.fork(src,dest,new)
   self.assertEqual((result['reusable_scenes'],result['new_or_changed_scenes']),(1,1));self.assertEqual(scene_fork.sha(state),before)
   self.assertEqual((dest/'subtitles.srt').read_bytes(),b'subtitles');self.assertEqual((dest/'voice.wav').read_bytes(),b'voice');self.assertFalse((dest/'director_scenes/b').exists())
 def test_missing_source_refused_without_target(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);src=root/'source';src.mkdir();(src/'.lock').touch();(src/'state.json').write_text('{}');spec=root/'spec.json';spec.write_text('{}')
   with self.assertRaises(ValueError):scene_fork.fork(src,root/'derived',spec)
   self.assertFalse((root/'derived').exists())
if __name__=='__main__':unittest.main()
