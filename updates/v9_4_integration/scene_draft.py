"""Derive a private 360x640/15fps draft from a verified 1080x1920/30fps job.

No rendering is performed. Audio and unchanged source files are copied by the
existing non-destructive scene fork; frame times must convert exactly.
"""
import json,os,tempfile
from pathlib import Path
from sequence_assembly import inside,sha
from scene_fork import fork

def create(source,target):
 source=Path(source).absolute();target=Path(target).absolute()
 if source.is_symlink() or not source.is_dir() or target.exists() or target.is_symlink() or target.parent.is_symlink() or not target.parent.is_dir():raise ValueError('invalid source or target')
 if source.resolve() in target.parent.resolve().parents or source.resolve()==target.parent.resolve():raise ValueError('target must be outside source')
 statepath=source/'state.json'
 if statepath.is_symlink() or not statepath.is_file():raise ValueError('source state unavailable')
 state=json.loads(statepath.read_text());record=state.get('stages',{}).get('scene_plan')
 if not isinstance(record,dict):raise ValueError('source scene plan missing')
 planpath=inside(source,record['artifact'])
 if sha(planpath)!=record.get('sha256'):raise ValueError('source plan changed')
 plan=json.loads(planpath.read_text())
 if (plan.get('width'),plan.get('height'),plan.get('fps'))!=(1080,1920,30) or plan.get('total_frames',0)%2:raise ValueError('source is not exact 30fps portrait')
 scenes=[]
 for item in plan.get('scenes',[]):
  original=item['specification'];start=original['start_frame'];end=original['end_frame']
  if type(start) is not int or type(end) is not int or start%2 or end%2:raise ValueError('scene boundaries cannot convert exactly')
  scenes.append({**original,'start_frame':start//2,'end_frame':end//2})
 spec={'schema':'v94-scenes/1','fps':15,'width':360,'height':640,'scenes':scenes,**plan.get('audio_requirements',{})}
 # New temporary input is private and is removed after the existing fork reads it.
 fd,name=tempfile.mkstemp(prefix='.scene-draft-',suffix='.json',dir=target.parent)
 try:
  with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(spec,f,ensure_ascii=False,allow_nan=False)
  result=fork(source,target,name,expected_source_plan=record['sha256'])
 finally:os.unlink(name)
 derived=json.loads((target/'scene_plan.json').read_text())
 if derived['total_frames']*2!=plan['total_frames']:raise ValueError('draft duration mismatch')
 return {**result,'draft_width':360,'draft_height':640,'draft_fps':15,'draft_frames':derived['total_frames'],'scope':'scene plan and verified inputs only; no rendering'}
