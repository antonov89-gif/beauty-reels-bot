// Execute the exact upstream branch after Node's built-in TypeScript stripping.
// No SDK installation, model call or tool execution is involved.
import fs from 'node:fs';
import crypto from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
const source=fs.readFileSync(process.argv[2],'utf8');
const sha=crypto.createHash('sha256').update(source).digest('hex');
if(sha!=='b85e4314c68ae466113672e50f20fba622d07bace85e639818f21ed52ee1d166')throw Error('Upstream source differs');
const js=stripTypeScriptTypes(source,{mode:'strip'});
const start=js.indexOf('if (part.state.status === "error") {');
const end=js.indexOf('// Handle pending/running tool calls',start);
if(start<0||end<0)throw Error('Exact upstream branch not found');
const project=new Function('part','assistantMessage','differentModel','providerMeta',js.slice(start,end)+'\nreturn assistantMessage.parts;');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const run=parts=>parts.map(part=>{
 const out=project(part,{parts:[]},true,()=>undefined);
 if(out.length!==1)throw Error('Unexpected projection count');
 return {state:out[0].state,error_matches:out[0].errorText===part.state.error};
});
const old=run(input.schema1),next=run(input.schema2);
process.stdout.write(JSON.stringify({upstream_sha256:sha,old_success_count:old.filter(x=>x.state==='output-available').length,
 new_success_count:next.filter(x=>x.state==='output-available').length,new_states:next.map(x=>x.state),all_errors_match:next.every(x=>x.error_matches)}));
