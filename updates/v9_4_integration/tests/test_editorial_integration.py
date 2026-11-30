import json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class EditorialIntegrationTests(unittest.TestCase):
 def test_controller_checks_but_does_not_render_or_create_plan(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);job=root/'job';cmd=[sys.executable,str(ROOT/'factory.py')]
   subprocess.run(cmd+['init','--job',str(job),'--topic','fixture'],check=True,capture_output=True)
   beat={'id':'first','start_frame':0,'end_frame':90,'purpose':'hook','visual':'A forest','camera':'Push in','audio':'Wind','narration':'A fox found a light.','claim_ids':[]}
   end={'id':'last','start_frame':90,'end_frame':180,'purpose':'payoff','visual':'Lantern shines','camera':'Pull back','audio':'Chime','narration':'They walked home.','claim_ids':[]}
   path=root/'draft.json';path.write_text(json.dumps({'schema':'factory-editorial/1','language':'en-US','mode':'fiction','fps':30,'total_frames':180,'beats':[beat,end]}))
   def run():return subprocess.run(cmd+['editorial-check','--job',str(job),'--plan',str(path)],capture_output=True,text=True)
   r=run();self.assertEqual(r.returncode,0);self.assertEqual(json.loads(r.stdout)['status'],'STRUCTURAL_PASS');self.assertFalse((job/'scene_plan.json').exists())
   end['start_frame']=91;path.write_text(json.dumps({'schema':'factory-editorial/1','language':'en-US','mode':'fiction','fps':30,'total_frames':180,'beats':[beat,end]}))
   self.assertEqual(run().returncode,2);self.assertFalse((job/'scene_plan.json').exists())
if __name__=='__main__':unittest.main()
