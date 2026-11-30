// Isolated, in-memory diagnostic of the original FreeLLMAPI; no simulated inference.
import {randomBytes} from 'node:crypto';
import {readlinkSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

async function main() {
 const root=process.env.FREEAPI_ROOT;
 const parent=process.env.FREEAPI_PARENT_NETNS;
 if(!root || !parent || parent===readlinkSync('/proc/self/ns/net')) throw Error('original checkout and separate network namespace required');
 // Test credentials exist only in memory and are never printed.
 process.env.ENCRYPTION_KEY=randomBytes(32).toString('hex');
 process.env.FREEAPI_ENV_PATH='/dev/null';
 console.log=()=>{};console.warn=()=>{};console.error=()=>{};
 const load=(p:string)=>import(pathToFileURL(resolve(root,p)).href);
 const {createApp}=await load('server/src/app.ts');
 const {initDb,getDb}=await load('server/src/db/index.ts');
 initDb(':memory:');const db=getDb();const server=createApp().listen(0,'127.0.0.1');
 try {
  await new Promise<void>(r=>server.once('listening',r));const a=server.address() as {port:number};const base=`http://127.0.0.1:${a.port}`;
  async function request(path:string,method='GET',body?:object,token?:string){
   const response=await fetch(base+path,{method,headers:{...(body?{'content-type':'application/json'}:{}),...(token?{authorization:`Bearer ${token}`}:{})},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(20000)});
   return {status:response.status,body:await response.json() as any};
  }
  const setup=await request('/api/auth/setup','POST',{email:'local-diagnostic@example.invalid',password:randomBytes(24).toString('hex')});
  if(setup.status!==201||typeof setup.body.token!=='string')throw Error('local dashboard setup failed');
  const admin=setup.body.token;const unified=await request('/api/settings/api-key','GET',undefined,admin);
  if(unified.status!==200||typeof unified.body.apiKey!=='string')throw Error('local unified key unavailable');
  const key=unified.body.apiKey;const catalog=await request('/v1/models','GET',undefined,key);
  const before=await request('/v1/chat/completions','POST',{model:'auto',messages:[{role:'user',content:'Reply with OK.'}],max_tokens:8},key);
  const enable=await request('/api/keys','POST',{platform:'kilo'},admin);
  // Original router caches usable-key counts for five seconds after the first request.
  const immediate=await request('/v1/chat/completions','POST',{model:'poolside/laguna-m.1:free',messages:[{role:'user',content:'Reply with OK.'}],max_tokens:8},key);
  await new Promise(resolve=>setTimeout(resolve,5500));
  const after=await request('/v1/chat/completions','POST',{model:'poolside/laguna-m.1:free',messages:[{role:'user',content:'Reply with OK.'}],max_tokens:8},key);
  const attempts=db.prepare('SELECT platform, model_id, status, error FROM requests').all() as any[];
  const anonymous=db.prepare("SELECT platform,model_id,enabled,supports_tools,paid_input_per_m,paid_output_per_m FROM models WHERE platform IN ('kilo','ovh','aihorde') ORDER BY platform,model_id").all();
  const result={schema:'freeapi-isolated-diagnostic/1',setup_http:setup.status,models_http:catalog.status,models_count:Array.isArray(catalog.body.data)?catalog.body.data.length:null,no_key_chat_http:before.status,no_key_error_code:before.body?.error?.code,anonymous_enable_http:enable.status,immediate_chat_http:immediate.status,after_cache_expiry_http:after.status,after_cache_expiry_error_code:after.body?.error?.code,attempts:attempts.map(x=>({platform:x.platform,model:x.model_id,status:x.status,error:x.error})),seeded_anonymous_routes:anonymous,scope:'isolated in-memory local router test; no provider response or working inference'};
  process.stdout.write(JSON.stringify(result,null,2)+'\n');
 } finally {server.closeAllConnections();server.close();db.close();}
}
main().catch(()=>{process.stderr.write('BLOCKED: isolated diagnostic failed; no credentials printed\n');process.exitCode=2;});
