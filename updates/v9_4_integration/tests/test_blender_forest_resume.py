import json,struct,sys,tempfile,unittest,zlib
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blender_forest_resume as r,frame_checkpoint as cp,scene_director as d

def glb():
 x=json.dumps({'asset':{'version':'2.0'},'buffers':[]}).encode();x+=b' '*((-len(x))%4)
 return struct.pack('<4sIIII',b'glTF',2,20+len(x),len(x),0x4e4f534a)+x
def png(w,h):
 def ch(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b)&0xffffffff)
 return b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+ch(b'IDAT',zlib.compress((b'\0'+b'\x20\x30\x40'*w)*h))+ch(b'IEND',b'')
class ResumableForestTests(unittest.TestCase):
 def test_two_batches_finish_and_reuse(self):
  with tempfile.TemporaryDirectory() as td:
   job=Path(td);(job/'assets').mkdir();asset=job/'assets/a.glb';asset.write_bytes(glb())
   spec={'schema':'v94-scenes/1','width':160,'height':284,'fps':12,'scenes':[{'id':'a','kind':'character','start_frame':0,'end_frame':4,'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/a.glb','sha256':r.sha(asset)}],'characters':[{'action':'Walk'}],'environment':{'shot':'hook'}}]}
   plan=job/'scene_plan.json';plan.write_text(json.dumps(d.compile_plan(spec)));state={'stages':{'scene_plan':{'sha256':r.sha(plan)}}};saves=[];calls=[]
   def fake(cmd,**kwargs):
    calls.append(cmd)
    class Result:
     returncode=0;stdout=b'{}';stderr=b''
    z=Result()
    if '--python' in cmd:
     args=cmd[cmd.index('--')+1:];out=Path(args[0]);count=int(args[7]);start=int(args[9]);end=int(args[10]);identity=args[11]
     (out/'import_report.json').write_text(json.dumps({'characters':1,'armatures':1,'actions':['Walk'],'pose_changed':[True]}))
     contract=cp.initialize(out/'frames',identity,160,284,count)
     for n in range(start,end+1):
      temp=out/'frames'/('pending_'+format(n,'032x')+'.png');temp.write_bytes(png(160,284));cp.register(out/'frames',n,contract,temp)
    elif '-count_frames' in cmd:z.stdout=json.dumps({'streams':[{'width':160,'height':284,'nb_read_frames':'4','avg_frame_rate':'12/1'}]}).encode()
    elif '-frames:v' in cmd:Path(cmd[-1]).write_bytes(b'encoded fixture')
    return z
   with patch.object(r.subprocess,'run',side_effect=fake):
    args=(job,state,lambda:saves.append(True),'a','/bin/true','/bin/true','/bin/true')
    first=r.run(*args,engine='cycles',max_frames=2);self.assertEqual((first['scene'],first['frames_completed']),('IN_PROGRESS',2))
    second=r.run(*args,engine='cycles',max_frames=2);self.assertEqual((second['scene'],second['frames_completed']),('CREATED',4));self.assertEqual(len(saves),1)
    self.assertEqual(r.run(*args,engine='cycles',max_frames=2)['scene'],'REUSED')
    with self.assertRaises(ValueError):r.run(*args,engine='eevee',max_frames=2)
   self.assertEqual(sum('--python' in x for x in calls),2)
 def test_corrupt_completed_frame_blocks_resume(self):
  with tempfile.TemporaryDirectory() as td:
   job=Path(td);(job/'assets').mkdir();asset=job/'assets/a.glb';asset.write_bytes(glb())
   spec={'schema':'v94-scenes/1','width':160,'height':284,'fps':12,'scenes':[{'id':'a','kind':'character','start_frame':0,'end_frame':4,'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/a.glb','sha256':r.sha(asset)}],'characters':[{'action':'Walk'}],'environment':{'shot':'hook'}}]};p=job/'scene_plan.json';p.write_text(json.dumps(d.compile_plan(spec)));state={'stages':{'scene_plan':{'sha256':r.sha(p)}}}
   def fake(cmd,**kwargs):
    args=cmd[cmd.index('--')+1:];out=Path(args[0]);contract=cp.initialize(out/'frames',args[11],160,284,4);temp=out/'frames'/('pending_'+'1'*32+'.png');temp.write_bytes(png(160,284));cp.register(out/'frames',1,contract,temp)
    class Result:returncode=0
    return Result()
   with patch.object(r.subprocess,'run',side_effect=fake) as process:
    args=(job,state,lambda:None,'a','/bin/true','/bin/true','/bin/true');r.run(*args,max_frames=1)
    (job/'director_scenes/a/frames/frame_0001.png').write_bytes(b'tampered')
    with self.assertRaises(ValueError):r.run(*args,max_frames=1)
    self.assertEqual(process.call_count,1)
if __name__=='__main__':unittest.main()
