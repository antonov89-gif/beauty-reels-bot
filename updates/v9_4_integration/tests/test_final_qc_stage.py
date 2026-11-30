import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import final_qc_stage as q
class FinalQCTests(unittest.TestCase):
 def test_fail_is_recorded_reused_and_changed_video_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   job=Path(td);video=job/'scene_final.mp4';video.write_bytes(b'fixture');state={'stages':{'scene_final':{'artifact':video.name,'sha256':q.sha(video)}}};saved=[]
   def fake(cmd,**kwargs):
    out=Path(cmd[-1]);out.mkdir();(out/'report.json').write_text(json.dumps({'source_sha256':q.sha(video),'technical_status':'FAIL','editorial_status':'NOT_REVIEWED','contact_sheet':None}))
    class Result:returncode=2
    return Result()
   with patch.object(q.subprocess,'run',side_effect=fake) as call:
    r=q.run(job,state,lambda:saved.append(True),'/bin/true','/bin/true');self.assertEqual(r['technical_status'],'FAIL');self.assertEqual(r['final_qc'],'CREATED');self.assertEqual(len(saved),1)
    self.assertEqual(q.run(job,state,lambda:None,'/bin/true','/bin/true')['final_qc'],'REUSED');self.assertEqual(call.call_count,1)
    video.write_bytes(b'changed')
    with self.assertRaises(ValueError):q.run(job,state,lambda:None,'/bin/true','/bin/true')
 def test_missing_final_refused_without_output(self):
  with tempfile.TemporaryDirectory() as td:
   job=Path(td)
   with self.assertRaises(ValueError):q.run(job,{'stages':{}},lambda:None,'/bin/true','/bin/true')
   self.assertFalse((job/'final_qc').exists())
if __name__=='__main__':unittest.main()
