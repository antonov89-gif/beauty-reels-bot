#!/usr/bin/env python3
"""Explicit anonymous free-only NVIDIA test; no credentials, redirects, fallback or retry."""
import ast, decimal, json, re, urllib.error, urllib.request
BASE='https://ai-gateway.kilo.ai/api/v1'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):return None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def emit(k,v):print(k+'='+str(v),flush=True)
def request(path,payload=None):
    data=None if payload is None else json.dumps(payload).encode()
    req=urllib.request.Request(BASE+path,data=data,headers={'Content-Type':'application/json'} if data else {},method='POST' if data else 'GET')
    with opener.open(req,timeout=50) as res:
        if res.status != 200:raise RuntimeError('http_status')
        raw=res.read(8000001)
        if len(raw)>8000000:raise RuntimeError('oversize')
        return json.loads(raw)
def main():
    catalog=request('/models'); entries=catalog.get('data',[]); candidates=[]
    for m in entries:
        mid=m.get('id','');pricing=m.get('pricing')
        if not isinstance(mid,str) or not re.fullmatch(r'nvidia/nemotron-3[a-z0-9._-]*:free',mid):continue
        if not isinstance(pricing,dict) or not {'prompt','completion'}.issubset(pricing):continue
        try:
            if not all(decimal.Decimal(str(v))==0 for v in pricing.values()):continue
        except (decimal.InvalidOperation,ValueError,TypeError):continue
        params=m.get('supported_parameters') or []
        candidates.append((mid,'tools' in params))
    emit('catalog_free_nvidia_candidates',len(candidates))
    if not candidates:emit('test_blocked','no_verified_explicit_model');return
    for mid,supports in sorted(candidates):emit('candidate',mid);emit('candidate_declares_tools',supports)
    candidates.sort(key=lambda x: (not x[1], 'super' not in x[0], 'ultra' not in x[0], x[0]))
    model=candidates[0][0];emit('model',model)
    def chat(messages,**kw):
        return request('/chat/completions',dict(model=model,messages=messages,max_tokens=120,temperature=0,stream=False,**kw))
    def message(res):
        choices=res.get('choices');return choices[0].get('message',{}) if isinstance(choices,list) and choices else {}
    r=chat([{'role':'user','content':'Reply with the single word READY.'}]); m=message(r)
    emit('real_text_reply_nonempty',bool(m.get('content')))
    r=chat([{'role':'user','content':'Write only Python code for def add(a, b) returning a + b.'}]); m=message(r); code=m.get('content') or ''
    code=re.sub(r'^```(?:python)?\s*|\s*```$','',code.strip())
    try:
        tree=ast.parse(code); good=any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name=='add' for n in tree.body)
    except SyntaxError:good=False
    emit('real_code_parses_with_add_function',good)
    if good:
        good=any(isinstance(n,ast.Return) and isinstance(n.value,ast.BinOp) and isinstance(n.value.op,ast.Add) and isinstance(n.value.left,ast.Name) and n.value.left.id=='a' and isinstance(n.value.right,ast.Name) and n.value.right.id=='b' for n in ast.walk(tree))
    emit('real_code_returns_a_plus_b',good)
    tool={'type':'function','function':{'name':'add_numbers','description':'Add two small integers','parameters':{'type':'object','properties':{'a':{'type':'integer'},'b':{'type':'integer'}},'required':['a','b'],'additionalProperties':False}}}
    messages=[{'role':'user','content':'Call add_numbers with a=2 and b=3, then report the result.'}]
    r=chat(messages,tools=[tool],tool_choice={'type':'function','function':{'name':'add_numbers'}});m=message(r)
    calls=m.get('tool_calls') or []; emit('tool_call_count',len(calls));ok=False
    if len(calls)==1 and calls[0].get('function',{}).get('name')=='add_numbers':
        try: ok=json.loads(calls[0]['function']['arguments'])=={'a':2,'b':3}
        except (ValueError,KeyError,TypeError):pass
    emit('real_tool_call_correct_arguments',ok)
    if ok and isinstance(calls[0].get('id'),str):
        messages.extend([m,{'role':'tool','tool_call_id':calls[0]['id'],'content':'5'}])
        r=chat(messages); emit('real_tool_roundtrip_reply_nonempty',bool(message(r).get('content')))
if __name__=='__main__':
    try:main()
    except urllib.error.HTTPError as e:emit('request_http_status',e.code)
    except Exception as e:emit('request_error',type(e).__name__)
