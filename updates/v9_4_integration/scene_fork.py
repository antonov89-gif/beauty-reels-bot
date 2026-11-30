"""Make a non-destructive V9.4 scene revision; source job is never modified.

Only identical scene definitions may reuse previously hash-checked videos. A
subsequent scene-run still verifies the renderer/tool fingerprint before reuse.
"""
import fcntl,json,os,shutil
from pathlib import Path
from scene_director import load
from sequence_assembly import inside,sha

def fork(source,target,spec,expected_source_plan=None):
 source=Path(source).absolute();target=Path(target).absolute()
 if source.is_symlink() or not source.is_dir() or target.exists() or target.is_symlink() or target.parent.is_symlink() or not target.parent.is_dir():raise ValueError('unsafe source or target')
 if source.resolve() in target.parent.resolve().parents or source.resolve()==target.parent.resolve():raise ValueError('target must be outside source')
 lock=source/'.lock';statefile=source/'state.json'
 if lock.is_symlink() or not lock.is_file() or statefile.is_symlink() or not statefile.is_file():raise ValueError('unsafe source state')
 newplan=load(spec)
 if any(s.get('blockers') or s.get('selected_engine')!='blender' or s.get('preset') not in ('trusted_glb','lantern_forest') for s in newplan['scenes']):raise ValueError('unsupported scene revision')
 with lock.open('r+') as f:
  fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  state=json.loads(statefile.read_text());stages=state.get('stages',{});prev=stages.get('scene_plan')
  if state.get('schema')!='v94-factory/1' or not isinstance(prev,dict):raise ValueError('source plan missing')
  if expected_source_plan is not None and prev.get('sha256')!=expected_source_plan:raise ValueError('source plan changed during revision')
  oldpath=inside(source,prev['artifact'])
  if sha(oldpath)!=prev['sha256']:raise ValueError('source plan changed')
  oldplan=json.loads(oldpath.read_text());oldscenes={x['id']:x for x in oldplan['scenes']}
  sameformat=all(oldplan.get(k)==newplan.get(k) for k in ('width','height','fps'))
  files={};reuse={}
  for scene in newplan['scenes']:
   for asset in scene['specification'].get('assets',[]):
    rel=asset['reference'];p=inside(source,rel)
    if sha(p)!=asset['sha256']:raise ValueError('source model changed')
    if rel in files and files[rel][1]!=asset['sha256']:raise ValueError('conflicting asset path')
    files[rel]=(p,asset['sha256'])
   key='director_scene_'+scene['id'];old=stages.get(key);previous=oldscenes.get(scene['id'])
   if sameformat and old and previous and previous.get('specification')==scene['specification']:
    if old.get('artifact')!=f"director_scenes/{scene['id']}/scene.mp4":raise ValueError('unexpected source scene path')
    p=inside(source,old['artifact'])
    if sha(p)!=old['sha256']:raise ValueError('reusable scene changed')
    files[old['artifact']]=(p,old['sha256']);reuse[key]=old
  for name in ('voice','whisper','subtitles','soundtrack','effects'):
   if name in stages:
    old=stages[name];p=inside(source,old['artifact'])
    if sha(p)!=old['sha256']:raise ValueError('source audio changed')
    files[old['artifact']]=(p,old['sha256']);reuse[name]=old
  target.mkdir(mode=0o700)
  for rel,(src,expected) in files.items():
   out=target/rel;out.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
   with out.open('xb') as dst,src.open('rb') as inp:shutil.copyfileobj(inp,dst)
   if sha(out)!=expected:raise ValueError('copied file differs')
  planpath=target/'scene_plan.json'
  with planpath.open('x',encoding='utf8') as out:json.dump(newplan,out,ensure_ascii=False,indent=2);out.write('\n')
  data={'schema':'v94-factory/1','topic':state.get('topic'),'reference':state.get('reference'),'stages':dict(reuse),'status':'PARTIAL','E2E_VERIFIED':False,'paid_calls':0}
  data['stages']['scene_plan']={'status':'PARTIAL','artifact':'scene_plan.json','sha256':sha(planpath),'scope':'derived plan; verified source preserved'}
  with (target/'state.json').open('x',encoding='utf8') as out:json.dump(data,out,ensure_ascii=False,indent=2);out.write('\n')
  return {'status':'PARTIAL','reusable_scenes':len([x for x in reuse if x.startswith('director_scene_')]),'new_or_changed_scenes':len(newplan['scenes'])-len([x for x in reuse if x.startswith('director_scene_')]),'source_modified':False,'note':'source retained; executable fingerprints rechecked when scene-run resumes'}
