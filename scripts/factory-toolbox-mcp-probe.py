#!/usr/bin/env python3
"""Real original MCP clients; stdout contains metrics, never memory contents."""
import asyncio, hashlib, json, os, pathlib, sys
ROOT=pathlib.Path('/workspaces/.factory-toolbox-arena-source-30c5f606')
sys.path.insert(0,str(ROOT))
from toolbox import paths
from toolbox.adapters.common import base_env
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

async def call(command,args,tool,arguments,required):
 p=StdioServerParameters(command=command,args=args,env=base_env())
 async with stdio_client(p) as (read,write):
  async with ClientSession(read,write,read_timeout_seconds=120) as c:
   await c.initialize();names={t.name for t in (await c.list_tools()).tools}
   assert required<=names
   if tool=='palace_query':assert names=={'palace_query'},'read-only MCP exposes writes'
   r=await c.call_tool(tool,arguments);assert not r.is_error
   return json.loads(r.content[0].text)

async def main():
 text='\n'.join(f'INFO render frame={i} status=ok latency={i%11}ms' for i in range(400))+'\nFATAL toolbox verification marker retained\n'
 out={}
 mode=sys.argv[1] if len(sys.argv)>1 else 'all'
 if mode in ('all','compress'):
  r=await call(str(paths.VENV/'bin/headroom'),['mcp','serve','--transport','stdio'],'headroom_compress',{'content':text},{'headroom_compress','headroom_retrieve','headroom_stats'})
  assert 'FATAL toolbox verification marker retained' in r['compressed'] and r['tokens_saved']>0
  out['headroom']={k:r.get(k) for k in ['tokens_saved','compression_ratio','original_tokens','compressed_tokens']}
  # Use the original guarded factory facade for persistent original storage.
  # Its private offload directory is shared across independent client processes.
  r=await call(str(paths.VENV/'bin/python'),[str(ROOT/'toolbox/mcp/stdio.py')],'factory_compress',{'text':text},{'factory_compress','factory_read_result'})
  assert r.get('pass') and r.get('pointer') and r['tokens_saved']>0
  receipt={'pointer':r['pointer'],'sha256':hashlib.sha256(text.encode()).hexdigest(),'length':len(text),'prefix':text[:100]}
  p=paths.HOME/'verification-pointer.private.json'
  p.write_text(json.dumps(receipt));p.chmod(0o600)
  out['offload']={'stored':True,'pointer':r['pointer'],'original_sha256':receipt['sha256'],'tokens_saved':r['tokens_saved']}
 if mode in ('all','recall'):
  receipt=json.loads((paths.HOME/'verification-pointer.private.json').read_text())
  r=await call(str(paths.VENV/'bin/python'),[str(ROOT/'toolbox/mcp/stdio.py')],'factory_read_result',{'id':receipt['pointer'],'length':100},{'factory_read_result'})
  assert r.get('pass') and r['content']==receipt['prefix']
  out['cross_process_original_readback']=True
  names=[]
  for _ in range(2):
   r=await call(str(paths.VENV/'bin/mempalace-light-mcp'),['--palace',str(paths.PALACE),'--backend','sqlite_exact','--read-only'],'palace_query',{'target':'search','query':'OpenCode shared memory source_of_truth','wing':'factory_shared','limit':3},{'palace_query'})
   hits=r.get('results',[]);assert hits,'no shared-memory search hits'
   names.append({str(x.get('drawer_id') or x.get('id') or x.get('source_file')) for x in hits})
  assert names[0]==names[1]
  out['mempalace']={'read_only':True,'shared_hits':len(hits),'independent_clients_equal':True}
 print(json.dumps(out,sort_keys=True))

if __name__=='__main__':asyncio.run(main())
