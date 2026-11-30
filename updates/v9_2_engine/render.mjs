// Local-only frame renderer. Chromium runs without its OS sandbox in this environment;
// only this trusted scene and local dependencies are loaded; network is denied.
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {pathToFileURL, fileURLToPath} from 'node:url';
import path from 'node:path';
import fs from 'node:fs';
const [prefix,job,configPath]=process.argv.slice(2);
if(!prefix||!job||!configPath) throw Error('usage: node render.mjs <npm-prefix> <job-dir> <config.json>');
const cfg=JSON.parse(fs.readFileSync(configPath,'utf8'));
for(const k of ['width','height','fps','start','end']) if(!Number.isInteger(cfg[k])) throw Error(`invalid ${k}`);
if(cfg.width<16||cfg.height<16||cfg.width>1920||cfg.height>1920||cfg.width%2||cfg.height%2||cfg.fps<1||cfg.fps>60||cfg.start<0||cfg.end<=cfg.start||cfg.end>cfg.fps*1800) throw Error('invalid dimensions or range (maximum 30 min)');
const req=createRequire(path.resolve(prefix,'package.json')), chromium=req('@sparticuz/chromium'), puppeteer=req('puppeteer-core');
const base=path.resolve(prefix,'node_modules/three'); const source=fileURLToPath(new URL('scene.mjs',import.meta.url));
const digest=x=>createHash('sha256').update(x).digest('hex');
const hdr=cfg.hdr?path.resolve(cfg.hdr):null;
const renderConfig={width:cfg.width,height:cfg.height,fps:cfg.fps,hdr:hdr?pathToFileURL(hdr).href:null,captions:cfg.captions||[],shots:cfg.shots||null};
if(hdr && fs.statSync(hdr).size>8*1024*1024) throw Error('HDR file too large for offline renderer');
const pageConfig={...renderConfig,hdr:hdr?'data:application/octet-stream;base64,'+fs.readFileSync(hdr).toString('base64'):null};
const dependencyFingerprint=['three','@sparticuz/chromium','puppeteer-core'].map(n=>digest(fs.readFileSync(path.join(prefix,'node_modules',n,'package.json')))).join('');
const fingerprint=digest(JSON.stringify(renderConfig)+digest(fs.readFileSync(source))+digest(fs.readFileSync(fileURLToPath(import.meta.url)))+dependencyFingerprint+process.version+(hdr?digest(fs.readFileSync(hdr)):''));
fs.mkdirSync(job,{recursive:true});
if(fs.lstatSync(job).isSymbolicLink()) throw Error('job directory must not be symlink');
const dbpath=path.join(job,'frames.sqlite'); if(fs.existsSync(dbpath)&&fs.lstatSync(dbpath).isSymbolicLink()) throw Error('state database is symlink');
const db=new DatabaseSync(dbpath); db.exec('CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL); CREATE TABLE IF NOT EXISTS frames (n INTEGER PRIMARY KEY, sha256 TEXT NOT NULL);');
const saved=db.prepare('SELECT v FROM meta WHERE k=?').get('fingerprint');
if(saved&&saved.v!==fingerprint) throw Error('project configuration changed; use a new job, no frames overwritten');
if(!saved) {db.prepare('INSERT INTO meta(k,v) VALUES (?,?)').run('fingerprint',fingerprint); db.prepare('INSERT INTO meta(k,v) VALUES (?,?)').run('config',JSON.stringify(renderConfig));}
const html=path.join(job,'scene.html');
const map={imports:{three:pathToFileURL(path.join(base,'build/three.module.js')).href,'three/addons/':pathToFileURL(path.join(base,'examples/jsm/')).href}};
const htmlBody=`<!doctype html><html><head><script type="importmap">${JSON.stringify(map)}</script></head><body><script>window.RENDER_CONFIG=JSON.parse(atob('${Buffer.from(JSON.stringify(pageConfig)).toString('base64')}'));</script><script type="module" src="${pathToFileURL(source).href}"></script></body></html>`;
if(fs.existsSync(html)){if(fs.lstatSync(html).isSymbolicLink()||fs.readFileSync(html,'utf8')!==htmlBody) throw Error('scene html conflict');} else fs.writeFileSync(html,htmlBody,{flag:'wx'});
const prohibited=new Set(['--allow-running-insecure-content','--disable-web-security','--disable-site-isolation-trials']);
const args=[...chromium.args.filter(x=>!prohibited.has(x)),'--allow-file-access-from-files'];
const browser=await puppeteer.launch({executablePath:await chromium.executablePath(),args,headless:true});
try {
 const page=await browser.newPage(); await page.setViewport({width:cfg.width,height:cfg.height,deviceScaleFactor:1});
 await page.setRequestInterception(true); page.on('request',r=>{const u=r.url(); if(u.startsWith('file:')||u==='about:blank'||u.startsWith('data:')) r.continue(); else r.abort();});
 let error=''; page.on('pageerror',e=>{error=String(e)});
 await page.goto(pathToFileURL(html).href,{waitUntil:'load'});
 await page.waitForFunction(()=>window.RENDER_READY===true,{timeout:30000}).catch(()=>{throw Error('scene initialization failed: '+error)});
 const info=await page.evaluate(()=>{const gl=document.querySelector('canvas').getContext('webgl2'); const d=gl?.getExtension('WEBGL_debug_renderer_info'); return {webgl2:!!gl,renderer:d?gl.getParameter(d.UNMASKED_RENDERER_WEBGL):'unknown'};});
 if(!info.webgl2) throw Error('WebGL2 unavailable');
 let written=0,reused=0;
 for(let i=cfg.start;i<cfg.end;i++) {
   const name=`frame-${String(i).padStart(6,'0')}.png`, file=path.join(job,name), row=db.prepare('SELECT sha256 FROM frames WHERE n=?').get(i);
   if(fs.existsSync(file)||fs.existsSync(file+'.tmp')){
     if(fs.existsSync(file)&&fs.lstatSync(file).isSymbolicLink()) throw Error('refusing symlink frame');
     if(!cfg.repair && row&&fs.existsSync(file)&&digest(fs.readFileSync(file))===row.sha256){reused++;continue;}
     if(!cfg.repair) throw Error(`frame ${i} exists but is not verified; use targeted repair`);
   }
   await page.evaluate(n=>window.renderFrame(n),i);
   const png=Buffer.from(await page.screenshot({type:'png'}));
   if(png.length<100||png.readUInt32BE(16)!==cfg.width||png.readUInt32BE(20)!==cfg.height) throw Error('frame integrity/dimensions failed');
   const tmp=file+`.tmp-${process.pid}`; fs.writeFileSync(tmp,png,{flag:'wx'});
   if(!cfg.repair&&fs.existsSync(file)){fs.unlinkSync(tmp);throw Error('frame appeared concurrently');}
   fs.renameSync(tmp,file); db.prepare('INSERT OR REPLACE INTO frames(n,sha256) VALUES (?,?)').run(i,digest(png)); written++;
 }
 console.log(JSON.stringify({status:'PASS',renderer:info.renderer,webgl2:info.webgl2,frames_written:written,frames_reused:reused,start:cfg.start,end:cfg.end,fingerprint,real_frame_animation:true,hdr:hdr?'provided HDR file':'procedural environment; external HDRI not tested'}));
} finally {await browser.close(); db.close();}
