#!/usr/bin/env python3
"""Attempt real, isolated offline Remotion rendering; never download a browser."""
import json,os,shutil,subprocess,tempfile
from pathlib import Path
F=Path('/home/codespace/youtube-factory')
def emit(k,v):print(k+'='+str(v),flush=True)
if not F.is_dir() or not shutil.which('node') or not shutil.which('ffprobe'):
 emit('dependencies_present',False);raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='arena-remotion-e2e-') as d:
 p=Path(d);env={'HOME':d,'PATH':os.environ.get('PATH',''),'LANG':'C.UTF-8','NODE_OPTIONS':'','HTTP_PROXY':'http://127.0.0.1:9','HTTPS_PROXY':'http://127.0.0.1:9','ALL_PROXY':'http://127.0.0.1:9','NO_PROXY':'127.0.0.1,localhost'}
 code="""for(const [n,p] of Object.entries({renderer:'@remotion/renderer',bundler:'@remotion/bundler',react:'react',remotion:'remotion'})){try{require.resolve(p);console.log(n+'=True')}catch{console.log(n+'=False')}}"""
 try:
  r=subprocess.run(['node','-e',code],cwd=F,env=env,capture_output=True,text=True,timeout=20)
  data={k:v=='True' for k,_,v in (line.partition('=') for line in r.stdout.splitlines())}
  for k in ('renderer','bundler','react','remotion'):emit(k+'_available',data.get(k,False))
  candidates=[shutil.which(x) for x in ('chromium','chromium-browser','google-chrome','google-chrome-stable')]
  candidates += [str(x) for base in (Path.home()/'.cache/ms-playwright',Path.home()/'.cache/puppeteer',F/'node_modules/.cache') if base.is_dir() for x in list(base.glob('**/chrome'))[:10] if x.is_file()]
  browser=next((x for x in candidates if x and os.path.isfile(x) and os.access(x,os.X_OK)),None);emit('existing_browser_available',bool(browser))
  if not browser or not all(data.get(k,False) for k in ('renderer','bundler','react','remotion')):
   emit('render_attempted',False);raise SystemExit(0)
  # Static synthetic React composition, never loads project data or remote resources.
  (p/'entry.js').write_text("""const React=require('react'); const {registerRoot,Composition,AbsoluteFill,useCurrentFrame}=require('remotion');
function Clip(){const f=useCurrentFrame();return React.createElement(AbsoluteFill,{style:{background:'#09243c',display:'flex',alignItems:'center',justifyContent:'center'}},React.createElement('div',{style:{width:80,height:80,background:'#4de8ff',transform:`rotate(${f*15}deg) translateX(${f*2}px)`}}));}
function Root(){return React.createElement(Composition,{id:'Synthetic',component:Clip,durationInFrames:12,fps:12,width:160,height:284});}registerRoot(Root);
""")
  js="""const {bundle}=require('@remotion/bundler');const {selectComposition,renderMedia}=require('@remotion/renderer');const path=require('path');
(async()=>{const serveUrl=await bundle({entryPoint:process.argv[1],webpackOverride:(c)=>{c.resolve=c.resolve||{};c.resolve.modules=[process.argv[4],...(c.resolve.modules||['node_modules'])];return c;}});console.log('BUNDLE_OK');const args={serveUrl,id:'Synthetic',browserExecutable:process.argv[3],chromiumOptions:{gl:'swiftshader'}};const composition=await selectComposition(args);console.log('SELECT_OK');await renderMedia({...args,composition,codec:'h264',outputLocation:process.argv[2],concurrency:1});console.log('RENDER_COMPLETE')})().catch(e=>{console.error(String(e));process.exit(1)});"""
  r=subprocess.run(['node','-e',js,str(p/'entry.js'),str(p/'render.mp4'),browser,str(F/'node_modules')],cwd=F,env=env,capture_output=True,text=True,timeout=150)
  emit('render_attempted',True);emit('render_exit',r.returncode);emit('bundle_succeeded','BUNDLE_OK' in r.stdout);emit('select_succeeded','SELECT_OK' in r.stdout)
  if r.returncode:
   err=(r.stderr+'\n'+r.stdout).lower()
   for marker in ('cannot find module','module not found','failed to launch','no usable sandbox','browser was not found','timed out','missing dependencies','permission denied','error while loading shared libraries','download','webpack','failed to compile','browser closed','enoent','typeerror','referenceerror','syntaxerror','is not a function','could not resolve','invalid','failed to bundle','failed to render','require is not defined','cannot find package','failed to load','not supported','econnrefused'):
    emit('error_'+marker.replace(' ','_'),marker in err)
  emit('render_completed','RENDER_COMPLETE' in r.stdout);emit('render_file_exists',(p/'render.mp4').is_file())
  if (p/'render.mp4').is_file():
   z=subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height,nb_frames','-of','json',str(p/'render.mp4')],capture_output=True,text=True,timeout=10,env=env)
   streams=json.loads(z.stdout).get('streams',[]);emit('portrait_12_frames_verified',any(x.get('codec_type')=='video' and x.get('width')==160 and x.get('height')==284 and x.get('nb_frames')=='12' for x in streams))
 except Exception as e:emit('remotion_test_error',type(e).__name__)
