#!/usr/bin/env python3
"""Run existing OpenCode against anonymous free Kilo in a disposable isolated HOME."""
import json, os, pathlib, shutil, signal, subprocess, tempfile
MODEL='nvidia/nemotron-3.5-super-vl:free'; PROVIDER='kilo-anon-nvidia'
def emit(k,v):print(k+'='+str(v),flush=True)
def main():
    binary=shutil.which('opencode') or str(pathlib.Path.home()/'.opencode/bin/opencode')
    if not os.path.isfile(binary):emit('binary_found',False);return
    emit('binary_found',True)
    with tempfile.TemporaryDirectory(prefix='oc-free-test-',dir='/tmp') as tmp:
        root=pathlib.Path(tmp); fixture=root/'fixture.txt';fixture.write_text('MAGIC_FREE_TOOL_8742\n')
        config={'autoupdate':False,'share':'disabled','enabled_providers':[PROVIDER],
          'provider':{PROVIDER:{'npm':'@ai-sdk/openai-compatible','name':'Anonymous free NVIDIA',
             'options':{'baseURL':'https://ai-gateway.kilo.ai/api/v1'},
             'models':{MODEL:{'name':'Nemotron 3.5 Super VL free','tool_call':True,'limit':{'context':131072,'output':4096}}}}},
          'permission':{'*':'deny','read':{'*':'deny','fixture.txt':'allow',str(fixture).lstrip('/'):'allow',str(fixture):'allow'},'external_directory':'deny'}}
        env={'HOME':tmp,'PATH':os.path.dirname(binary)+':/usr/local/bin:/usr/bin:/bin',
             'LANG':'C.UTF-8','TERM':'dumb','XDG_CONFIG_HOME':tmp+'/.config','XDG_DATA_HOME':tmp+'/.local/share',
             'XDG_CACHE_HOME':tmp+'/.cache','OPENCODE_CONFIG_CONTENT':json.dumps(config),
             'OPENCODE_DISABLE_AUTOUPDATE':'true','OPENCODE_DISABLE_LSP_DOWNLOAD':'true'}
        def run(prompt,tag):
            try:
                proc=subprocess.Popen([binary,'run','--format','json','-m',PROVIDER+'/'+MODEL,prompt],cwd=tmp,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
                try:out,err=proc.communicate(timeout=180)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGTERM);proc.communicate(timeout=5);emit(tag+'_timeout',True);return False,[]
                emit(tag+'_exit_code',proc.returncode)
                events=[]
                for line in out.decode('utf8','replace').splitlines():
                    try:
                        x=json.loads(line)
                        if isinstance(x,dict):events.append(x)
                    except ValueError:pass
                emit(tag+'_json_events',len(events))
                texts=[e.get('part',{}).get('text','') for e in events if e.get('type')=='text' and isinstance(e.get('part'),dict)]
                emit(tag+'_text_nonempty',any(isinstance(t,str) and bool(t.strip()) for t in texts))
                errors=[e for e in events if e.get('type')=='error']; emit(tag+'_error_events',len(errors))
                allerr=(err+out).decode('utf8','replace').lower()
                for marker in ('modelnotfounderror','provideriniterror','authenticationerror','unauthorized','cannot find module','network','429','404','invalid config'):
                    if marker in allerr:emit(tag+'_error_'+marker.replace(' ','_'),True)
                return proc.returncode==0 and bool(texts) and not errors,events
            except Exception as e:emit(tag+'_exception',type(e).__name__);return False,[]
        ok,_=run('Reply with the single word READY. Do not use any tools.','text')
        if not ok:emit('tool_test_skipped',True);return
        ok,events=run('Use the read tool to read fixture.txt and then report its exact contents. Do not use any other tools.','tool')
        for typ in ('tool_use','tool','step_start','step_finish','text','error'):
            emit('tool_event_'+typ+'_count',sum(1 for e in events if e.get('type')==typ))
        parts=[e.get('part',{}) for e in events if e.get('type')=='tool_use' and isinstance(e.get('part'),dict)]
        for toolname in ('read','bash','glob','grep'):
            emit('tool_requested_'+toolname,sum(1 for p in parts if p.get('tool')==toolname))
        emit('tool_read_state_completed',sum(1 for p in parts if p.get('tool')=='read' and p.get('state',{}).get('status')=='completed'))
        emit('tool_read_state_error',sum(1 for p in parts if p.get('tool')=='read' and p.get('state',{}).get('status')=='error'))
        emit('tool_permission_error',any('permission' in str(p.get('state',{}).get('error','')).lower() for p in parts))
        emit('tool_external_directory_error',any('external_directory' in str(p.get('state',{}).get('error','')).lower() for p in parts))
        executed=any(p.get('tool')=='read' and p.get('state',{}).get('status')=='completed' and 'MAGIC_FREE_TOOL_8742' in str(p.get('state',{}).get('output','')) for p in parts)
        answer=any('MAGIC_FREE_TOOL_8742' in str(e.get('part',{}).get('text','')) for e in events if e.get('type')=='text' and isinstance(e.get('part'),dict))
        emit('tool_read_completed',executed);emit('tool_answer_contains_fixture',answer)
if __name__=='__main__':
    try:main()
    except Exception as e:emit('probe_exception',type(e).__name__)
