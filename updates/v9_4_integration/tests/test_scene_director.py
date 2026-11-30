import json,subprocess,sys,tempfile,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
import scene_director as d
def scene(i,kind,start,end,**extra):return {'id':i,'kind':kind,'start_frame':start,'end_frame':end,**extra}
def spec(*scenes):return {'schema':'v94-scenes/1','fps':30,'width':1080,'height':1920,'scenes':list(scenes)}
class DirectorTests(unittest.TestCase):
 def test_selection_and_explicit_blockers(self):
  p=d.compile_plan(spec(scene('a','character',0,90,preset='stylized_character'),scene('b','motion_graphics',90,150,text=[{'value':'hello'}])))
  self.assertEqual(p['scenes'][0]['selected_engine'],'blender');self.assertEqual(p['scenes'][0]['status'],'ADAPTER_AVAILABLE')
  self.assertEqual(p['scenes'][1]['selected_engine'],'hyperframes');self.assertEqual(p['scenes'][1]['status'],'BLOCKED');self.assertEqual(p['assembly'],'EXTERNAL_CLIPS_ONLY');self.assertEqual(p['scenes'][1]['specification']['text'][0]['value'],'hello')
 def test_rich_scene_does_not_claim_unsupported_import(self):
  s=scene('a','character',0,30,preset='stylized_character',assets=[{'format':'glb','sha256':'a'*64,'reference':'private-asset'}],animation=[{'rig':'walk'}],camera={'move':'dolly'},lighting=[{'type':'area'}])
  x=d.compile_plan(spec(s))['scenes'][0];self.assertIn('asset_import_not_implemented',x['blockers']);self.assertIn('animation_not_mapped_to_renderer',x['blockers'])
 def test_frame_validation(self):
  for scenes in [(scene('a','character',1,3),),(scene('a','character',0,3),scene('a','typography',3,4)),(scene('a','character',0,3),scene('b','typography',4,5))]:
   with self.assertRaises(ValueError):d.compile_plan(spec(*scenes))
 def test_other_engines_and_audio_not_claimed(self):
  p=d.compile_plan(dict(spec(scene('a','programmatic_3d',0,30,preset='v92_primitive'),scene('b','typography',30,60)),voice={'ref':'narration'},subtitles={'ref':'captions'}))
  self.assertEqual([x['selected_engine'] for x in p['scenes']],['threejs','remotion']);self.assertIn('voice_unsupported',p['audio_blockers']);self.assertIn('subtitles_unsupported',p['audio_blockers']);self.assertTrue(all(x['status']=='BLOCKED' for x in p['scenes']))
 def test_unsupported_transition_cannot_be_silently_cut(self):
  import sequence_assembly as a
  with tempfile.TemporaryDirectory() as td:
   job=Path(td);p=job/'scene_plan.json'
   plan=d.compile_plan(spec(scene('a','character',0,10,transition={'type':'crossfade'}),scene('b','typography',10,20)))
   p.write_text(json.dumps(plan));state={'stages':{'scene_plan':{'sha256':a.sha(p)}}}
   manifest=job/'clips.json';manifest.write_text(json.dumps({'clips':[{},{}]}))
   with self.assertRaisesRegex(ValueError,'only cut transitions'):a.run(job,state,lambda:None,manifest,'/tmp','/bin/true','/bin/true')
   self.assertFalse((job/'scene_sequence.mp4').exists())
 def test_scene_run_blocks_unsupported_before_render(self):
  with tempfile.TemporaryDirectory() as td:
   job=Path(td)/'job';file=Path(td)/'spec.json';cmd=[sys.executable,str(root/'factory.py')]
   subprocess.run(cmd+['init','--job',str(job),'--topic','fixture'],check=True,capture_output=True)
   file.write_text(json.dumps(spec(scene('a','character',0,12,preset='stylized_character'),scene('b','motion_graphics',12,24))))
   subprocess.run(cmd+['scene-director','--job',str(job),'--spec',str(file)],check=True,capture_output=True)
   r=subprocess.run(cmd+['scene-run','--job',str(job),'--blender','/bin/true','--ffmpeg','/bin/true','--ffprobe','/bin/true','--openmontage','/tmp'],capture_output=True,text=True)
   self.assertEqual(r.returncode,2);self.assertFalse((job/'director_scenes').exists())
 def test_unconnected_engines_are_rejected_before_any_render(self):
  cases=[('programmatic_3d',{'preset':'v92_primitive'}),('motion_graphics',{}),('typography',{})]
  for kind,extra in cases:
   with self.subTest(kind=kind),tempfile.TemporaryDirectory() as td:
    job=Path(td)/'job';file=Path(td)/'spec.json';cmd=[sys.executable,str(root/'factory.py')]
    subprocess.run(cmd+['init','--job',str(job),'--topic','fixture'],check=True,capture_output=True)
    file.write_text(json.dumps(spec(scene('a',kind,0,12,**extra),scene('b','character',12,24,preset='trusted_glb',assets=[{'format':'glb','sha256':'a'*64,'reference':'assets/model.glb'}]))))
    subprocess.run(cmd+['scene-director','--job',str(job),'--spec',str(file)],check=True,capture_output=True)
    r=subprocess.run(cmd+['scene-run','--job',str(job),'--blender','/bin/true','--ffmpeg','/bin/true','--ffprobe','/bin/true','--openmontage','/tmp'],capture_output=True,text=True)
    self.assertEqual(r.returncode,2);self.assertFalse((job/'director_scenes').exists());self.assertFalse((job/'scene_sequence.mp4').exists())
 def test_actual_controller_checkpoint_and_conflict(self):
  with tempfile.TemporaryDirectory() as td:
   job=Path(td)/'job';file=Path(td)/'spec.json';cmd=[sys.executable,str(root/'factory.py')]
   subprocess.run(cmd+['init','--job',str(job),'--topic','synthetic'],check=True,capture_output=True)
   file.write_text(json.dumps(spec(scene('a','character',0,30,preset='stylized_character'))))
   def run():return subprocess.run(cmd+['scene-director','--job',str(job),'--spec',str(file)],capture_output=True,text=True)
   self.assertEqual(json.loads(run().stdout)['scene_plan'],'CREATED');self.assertEqual(json.loads(run().stdout)['scene_plan'],'REUSED')
   file.write_text(json.dumps(spec(scene('b','character',0,30,preset='stylized_character'))));self.assertEqual(run().returncode,2)
if __name__=='__main__':unittest.main()
