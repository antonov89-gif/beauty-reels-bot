#!/usr/bin/env python3
"""Private, non-destructive three-way JSON merge proposal; never writes inputs or Git.

Dictionaries merge recursively, other values (including arrays) are atomic. A
conflict produces no output file. This is not an automated sync or privacy gate.
"""
import json,math,os,sys,tempfile
from pathlib import Path
MISSING=object()
def eq(a,b):
 if a is MISSING or b is MISSING:return a is b
 if type(a) is not type(b):return False
 if isinstance(a,dict):return a.keys()==b.keys() and all(eq(a[k],b[k]) for k in a)
 if isinstance(a,list):return len(a)==len(b) and all(eq(x,y) for x,y in zip(a,b))
 return a==b

def unique_pairs(pairs):
 out={}
 for k,v in pairs:
  if k in out:raise ValueError('duplicate_json_key')
  out[k]=v
 return out

def finite_float(value):
 n=float(value)
 if not math.isfinite(n):raise ValueError('nonfinite_json_number')
 return n

def reject_constant(value):raise ValueError('nonfinite_json_number')
def merge(base,left,right,path=()):
 if eq(left,right):return left,[]
 if eq(left,base):return right,[]
 if eq(right,base):return left,[]
 if isinstance(base,dict) and isinstance(left,dict) and isinstance(right,dict):
  out={};conflicts=[]
  for k in sorted(set(base)|set(left)|set(right)):
   value,sub=merge(base.get(k,MISSING),left.get(k,MISSING),right.get(k,MISSING),path+(k,))
   conflicts.extend(sub)
   if value is not MISSING:out[k]=value
  return out,conflicts
 return MISSING,[path]
def read(path):
 if path.is_symlink() or not path.is_file() or path.stat().st_size>10000000:raise ValueError('unsafe_input')
 val=json.loads(path.read_bytes(),object_pairs_hook=unique_pairs,parse_float=finite_float,parse_constant=reject_constant)
 if not isinstance(val,dict):raise ValueError('expected_object')
 return val
def main(args):
 if len(args)!=4:raise ValueError('expected_four_paths')
 base,left,right,out=map(Path,args)
 if out.exists() or out.is_symlink() or out.parent.is_symlink() or not out.parent.is_dir():raise ValueError('unsafe_output')
 merged,conflicts=merge(read(base),read(left),read(right))
 print('conflict_count='+str(len(conflicts)))
 if conflicts:return 2
 fd,tmp=tempfile.mkstemp(prefix='.merge-proposal-',dir=out.parent)
 try:
  with os.fdopen(fd,'w') as f:json.dump(merged,f,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
  # Hard link is an atomic no-overwrite publication within the same directory.
  os.link(tmp,out,follow_symlinks=False);os.unlink(tmp)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
 print('proposal_created=True');return 0
if __name__=='__main__':
 try:sys.exit(main(sys.argv[1:]))
 except Exception as e:
  allowed={'unsafe_input','expected_object','expected_four_paths','unsafe_output','duplicate_json_key','nonfinite_json_number'}
  print('merge_error='+str(e) if str(e) in allowed else 'merge_error=other');sys.exit(1)
