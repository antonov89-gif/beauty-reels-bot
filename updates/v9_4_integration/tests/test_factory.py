import json,subprocess,sys,tempfile,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from factory import as_plan

class Controller(unittest.TestCase):
 def test_reference_map_and_validation(self):
  data={'source':{'duration':3},'shots':[{'start':0,'end':1.2,'camera':{'label':'pan'},'colour_rgb':[10,20,30]},{'start':1.2,'end':3}]}
  p=as_plan(data,'hash');self.assertEqual(len(p['shots']),2);self.assertEqual(p['shots'][0]['camera_estimate'],'pan');self.assertEqual(p['shots'][1]['action'],'trim_reference')
  data['shots'][1]['start']=-1
  with self.assertRaises(ValueError):as_plan(data,'hash')
 def test_handoff_accept_and_integrity(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d)/'job';cmd=[sys.executable,str(HERE/'factory.py')]
   def run(*a):return subprocess.run(cmd+list(a),capture_output=True,text=True)
   self.assertEqual(run('init','--job',str(job),'--topic','Ocean currents').returncode,0)
   handoff=json.loads(run('handoff','--job',str(job)).stdout);self.assertEqual(handoff['topic'],'Ocean currents')
   p=Path(d)/'plan.json';p.write_text(json.dumps({'title':'Currents','script':'Water moves.','sources':['https://example.org'], 'scenes':[{'start':0,'end':3,'description':'A diagram.'}]}))
   self.assertEqual(run('accept','--job',str(job),'--plan',str(p)).returncode,0)
   self.assertNotEqual(run('accept','--job',str(job),'--plan',str(p)).returncode,0)
   (job/'agent_plan.json').write_text('{}')
   self.assertEqual(run('status','--job',str(job)).returncode,2)
 def test_missing_reference_and_no_overwrite(self):
  with tempfile.TemporaryDirectory() as d:
   cmd=[sys.executable,str(HERE/'factory.py'),'init','--job',str(Path(d)/'job'),'--reference',str(Path(d)/'no.mp4')]
   r=subprocess.run(cmd,capture_output=True);self.assertEqual(r.returncode,2);self.assertFalse((Path(d)/'job').exists())
 def test_guard_refuses_execution_without_contract(self):
  r=subprocess.run([sys.executable,str(HERE/'chromium_guard.py')],capture_output=True,text=True,env={})
  self.assertNotEqual(r.returncode,0);self.assertIn('BLOCKED',r.stderr)
if __name__=='__main__':unittest.main()
