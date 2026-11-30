// Restricted local FreeLLMAPI bootstrap component. NOT a production security boundary.
import {timingSafeEqual} from 'node:crypto';
export const MODELS=['gemini-4-hydrogen','gemini-3.8-flash'] as const;
const fields=new Set(['model','messages','stream','tools','tool_choice','temperature','max_tokens','max_completion_tokens','response_format','top_p','stop','stream_options','seed']);
export function isAllowedBody(body:any):boolean {
 if(!body || typeof body!=='object' || Array.isArray(body) || Object.keys(body).some(k=>!fields.has(k)) || !MODELS.includes(body.model))return false;
 if(!Array.isArray(body.messages)||!body.messages.length)return false;
 if(body.tools!==undefined && (!Array.isArray(body.tools)||body.tools.some((t:any)=>!t||t.type!=='function'||!t.function)))return false;
 return true;
}
export function provision(db:any,apply:(x:any)=>any,key:string):void {
 if(!key || key.length>8192)throw Error('missing Google credential');
 apply({keys:[{platform:'google',key,label:'codespaces-gemini',enabled:true}],models:MODELS.map(modelId=>({platform:'google',modelId,enabled:true,supportsTools:true,rpmLimit:5,rpdLimit:20,tpmLimit:250000,fallbackEnabled:true}))});
 db.transaction(()=>{
  db.prepare("UPDATE api_keys SET enabled=0 WHERE COALESCE(platform,'')!='google' OR COALESCE(label,'')!='codespaces-gemini' OR base_url IS NOT NULL").run();
  db.prepare("UPDATE models SET enabled=0 WHERE NOT (platform='google' AND model_id IN (?,?))").run(...MODELS);
  db.prepare("UPDATE fallback_config SET enabled=0 WHERE model_db_id NOT IN (SELECT id FROM models WHERE enabled=1 AND platform='google' AND model_id IN (?,?))").run(...MODELS);
  db.prepare("UPDATE profile_models SET enabled=0 WHERE model_db_id NOT IN (SELECT id FROM models WHERE enabled=1 AND platform='google' AND model_id IN (?,?))").run(...MODELS);
  db.exec(`CREATE TRIGGER IF NOT EXISTS freepolicy_models_insert BEFORE INSERT ON models WHEN NEW.enabled=1 AND NOT (NEW.platform='google' AND NEW.model_id IN ('gemini-4-hydrogen','gemini-3.8-flash')) BEGIN SELECT RAISE(ABORT,'free policy blocks model'); END;
   CREATE TRIGGER IF NOT EXISTS freepolicy_models_update BEFORE UPDATE ON models WHEN NEW.enabled=1 AND NOT (NEW.platform='google' AND NEW.model_id IN ('gemini-4-hydrogen','gemini-3.8-flash')) BEGIN SELECT RAISE(ABORT,'free policy blocks model'); END;
   CREATE TRIGGER IF NOT EXISTS freepolicy_keys_insert BEFORE INSERT ON api_keys WHEN NEW.enabled=1 AND NOT (COALESCE(NEW.platform,'')='google' AND COALESCE(NEW.label,'')='codespaces-gemini' AND NEW.base_url IS NULL) BEGIN SELECT RAISE(ABORT,'free policy blocks key'); END;
   CREATE TRIGGER IF NOT EXISTS freepolicy_keys_update BEFORE UPDATE ON api_keys WHEN NEW.enabled=1 AND NOT (COALESCE(NEW.platform,'')='google' AND COALESCE(NEW.label,'')='codespaces-gemini' AND NEW.base_url IS NULL) BEGIN SELECT RAISE(ABORT,'free policy blocks key'); END;`);
 })();
 const active=db.prepare('SELECT platform,model_id FROM models WHERE enabled=1 ORDER BY model_id').all();
 if(active.length!==2 || active.some((m:any)=>m.platform!=='google'||!MODELS.includes(m.model_id)))throw Error('active model policy mismatch');
 const keys=db.prepare('SELECT platform,label FROM api_keys WHERE enabled=1').all();
 if(keys.length!==1||keys[0].platform!=='google'||keys[0].label!=='codespaces-gemini')throw Error('active credential policy mismatch');
}
function same(a:string,b:string):boolean {const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);}
export function guardedApp(express:any,inner:any,getUnifiedApiKey:()=>string) {
 const outer=express();outer.disable('x-powered-by');outer.use(express.json({limit:'1mb'}));
 outer.use((req:any,res:any,next:any)=>{
  const auth=req.get('authorization')||'';const expected=getUnifiedApiKey();
  if(!auth.startsWith('Bearer ')||!same(auth.slice(7),expected))return res.status(401).json({error:{message:'Unauthorized'}});
  if(req.method==='GET'&&req.path==='/v1/models'&&!req.url.includes('?'))return res.json({object:'list',data:MODELS.map(id=>({id,object:'model',owned_by:'google'}))});
  if(req.method!=='POST'||req.path!=='/v1/chat/completions'||req.url.includes('?')||!isAllowedBody(req.body))return res.status(403).json({error:{message:'Blocked by free model policy'}});
  return next();
 });outer.use(inner);return outer;
}
