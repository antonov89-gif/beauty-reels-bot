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
 def test_restore_requires_explicit_download_and_route_has_no_provider(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d)/'job';cmd=[sys.executable,str(HERE/'factory.py')]
   subprocess.run(cmd+['init','--job',str(job),'--topic','plan a video'],capture_output=True,check=True)
   route=subprocess.run(cmd+['route','--job',str(job)],capture_output=True,text=True,check=True)
   self.assertEqual(json.loads(route.stdout)['model_route'],'CURRENT_AGENT_HANDOFF')
   target=Path(d)/'models';r=subprocess.run(cmd+['restore','--job',str(job),'--kind','models','--target',str(target)],capture_output=True,text=True)
   self.assertEqual(r.returncode,2);self.assertFalse(target.exists())
 def test_structured_routing_is_advisory_and_no_dispatch(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d)/'job';cmd=[sys.executable,str(HERE/'factory.py')]
   subprocess.run(cmd+['init','--job',str(job),'--topic','plan a video'],capture_output=True,check=True)
   p=Path(d)/'routing.json';p.write_text(json.dumps({'requirements':{'complexity':5,'output_tokens':8192,'capabilities':['tool_call']},'candidates':[{'id':'test-model','available':True,'quota':'available','billing':'verified_zero','capabilities':{'tool_call':True},'limits':{'context':32000,'output':8192},'quality':{'intelligence':.8,'coding':.8,'agent':.8,'reliability':.8},'evidence':'synthetic fixture'}]}))
   result=subprocess.run(cmd+['route','--job',str(job),'--plan-file',str(p)],capture_output=True,text=True,check=True)
   data=json.loads(result.stdout);self.assertEqual(data['model_route'],'CURRENT_AGENT_HANDOFF');self.assertEqual(data['advisory_plan']['candidates'][0]['id'],'test-model');self.assertFalse(data['advisory_plan']['automatic_fallback']);self.assertEqual(data['advisory_plan']['output_tokens'],8192)
 def test_additive_v87_patch_rejects_clobber_and_wrong_head(self):
  with tempfile.TemporaryDirectory() as d:
   repo=Path(d)/'repo';repo.mkdir();subprocess.run(['git','-C',str(repo),'init','-q'],check=True)
   subprocess.run(['git','-C',str(repo),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','--allow-empty','-qm','fixture'],check=True)
   head=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
   cmd=[sys.executable,str(HERE/'apply_v87.py'),'--repo',str(repo),'--expected-head']
   self.assertEqual(subprocess.run(cmd+['0'*40],capture_output=True).returncode,2)
   self.assertFalse((repo/'integrations').exists())
   self.assertEqual(subprocess.run(cmd+[head],capture_output=True).returncode,0)
   self.assertEqual(subprocess.run(cmd+[head],capture_output=True).returncode,2)
 def test_guard_refuses_execution_without_contract(self):
  r=subprocess.run([sys.executable,str(HERE/'chromium_guard.py')],capture_output=True,text=True,env={})
  self.assertNotEqual(r.returncode,0);self.assertIn('BLOCKED',r.stderr)
if __name__=='__main__':unittest.main()
