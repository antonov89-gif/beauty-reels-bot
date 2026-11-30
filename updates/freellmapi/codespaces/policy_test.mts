// Offline integration test with the original FreeLLMAPI source and a disposable DB.
import {randomBytes} from 'node:crypto';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import {readlinkSync} from 'node:fs';
import {provision,guardedApp,isAllowedBody} from './policy.mts';
async function main(){
 const root=process.env.FREEAPI_ROOT,parent=process.env.FREEAPI_PARENT_NETNS;
 if(!root||!parent||parent===readlinkSync('/proc/self/ns/net'))throw Error('isolated network required');
 process.env.ENCRYPTION_KEY=randomBytes(32).toString('hex');process.env.FREEAPI_ENV_PATH='/dev/null';console.log=()=>{};console.warn=()=>{};console.error=()=>{};
 const load=(s:string)=>import(pathToFileURL(resolve(root,s)).href);
 const {initDb,getDb,getUnifiedApiKey}=await load('server/src/db/index.ts');
 const {applyDeclarativeConfig}=await load('server/src/services/declarative-config.ts');
 const {createApp}=await load('server/src/app.ts');const express=createRequire(resolve(root,'server/package.json'))('express');
 initDb(':memory:');const db=getDb();
 provision(db,applyDeclarativeConfig,'disposable-offline-not-a-provider-key');
 // Restart provisioning must remain idempotent; the original secret is never sent upstream.
 provision(db,applyDeclarativeConfig,'disposable-offline-not-a-provider-key');
 let rejected=false;try{db.prepare("UPDATE models SET enabled=1 WHERE platform!='google'").run()}catch{rejected=true}if(!rejected)throw Error('non-Google model enabled');
 rejected=false;try{db.prepare("UPDATE models SET model_id='gemini-4-argon' WHERE platform='google' AND model_id='gemini-4-hydrogen'").run()}catch{rejected=true}if(!rejected)throw Error('paid model enabled');
 rejected=false;try{db.prepare("UPDATE api_keys SET label=NULL WHERE enabled=1").run()}catch{rejected=true}if(!rejected)throw Error('unscoped credential enabled');
 if(isAllowedBody({model:'auto',messages:[{role:'user',content:'x'}]})||isAllowedBody({model:'gemini-4-hydrogen',messages:[{}],tools:[{type:'google_search'}]}))throw Error('invalid body accepted');
 const server=guardedApp(express,createApp(),getUnifiedApiKey).listen(0,'127.0.0.1');await new Promise<void>(r=>server.once('listening',r));
 try{
  const a=server.address() as any;const url=`http://127.0.0.1:${a.port}`;const key=getUnifiedApiKey();
  async function call(path:string,body?:any,auth=true){const r=await fetch(url+path,{method:body?'POST':'GET',headers:{...(auth?{authorization:'Bearer '+key}:{}),...(body?{'content-type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});return r.status;}
  const statuses={unauthorized:await call('/v1/models',undefined,false),models:await call('/v1/models'),auto:await call('/v1/chat/completions',{model:'auto',messages:[{}]}),paid:await call('/v1/chat/completions',{model:'gemini-4-argon',messages:[{}]}),other_endpoint:await call('/v1/embeddings',{model:'gemini-4-hydrogen',input:'x'}),native_tool:await call('/v1/chat/completions',{model:'gemini-4-hydrogen',messages:[{}],tools:[{type:'google_search'}]})};
  if(JSON.stringify(statuses)!==JSON.stringify({unauthorized:401,models:200,auto:403,paid:403,other_endpoint:403,native_tool:403}))throw Error('guard status mismatch');
  const permitted=await call('/v1/chat/completions',{model:'gemini-4-hydrogen',messages:[{role:'user',content:'Say OK'}],max_tokens:8});
  const attempts=db.prepare('SELECT platform,model_id,status FROM requests').all();
  if(permitted!==502 || attempts.length!==1 || attempts[0].platform!=='google' || attempts[0].model_id!=='gemini-4-hydrogen' || attempts[0].status!=='error')throw Error('expected isolated upstream failure');
  process.stdout.write(JSON.stringify({status:'PASS',scope:'offline source integration, rejection and blocked upstream attempt; no inference',statuses,allowed_isolated_http:permitted,attempts,active_google_models:2,active_keys:1})+'\n');
 } finally {server.closeAllConnections();server.close();db.close();}
}
main().catch(()=>{process.stderr.write('BLOCKED offline policy test\n');process.exitCode=2;});
