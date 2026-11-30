// Small, local-only evaluation of the ORIGINAL Remotion on already-rendered Three.js frames.
import {createRequire} from 'node:module';
import path from 'node:path';
import fs from 'node:fs';
import os from 'node:os';
const [prefix,frames,out,guard]=process.argv.slice(2);
if(!prefix||!frames||!out||!guard)throw Error('usage: node remotion_probe.mjs prefix frames new-output.mp4 chromium_guard');
if(fs.existsSync(out))throw Error('output exists');
const req=createRequire(path.resolve(prefix,'package.json'));
const chromium=req('@sparticuz/chromium'), {bundle}=req('@remotion/bundler'),{selectComposition,renderMedia}=req('@remotion/renderer');
const work=fs.mkdtempSync(path.join(os.tmpdir(),'remotion-evaluation-')),publicDir=path.join(work,'public');fs.mkdirSync(publicDir);
try {
 for(let i=0;i<12;i++){let name=`frame-${String(i).padStart(6,'0')}.png`;fs.copyFileSync(path.join(frames,name),path.join(publicDir,name),fs.constants.COPYFILE_EXCL);}
 const serveUrl=await bundle({entryPoint:new URL('../v9_2_engine/remotion_entry.cjs',import.meta.url).pathname,publicDir,webpackOverride:c=>{c.resolve.modules=[path.resolve(prefix,'node_modules'),...(c.resolve.modules||[])];return c;},onProgress:()=>{}});
 const options={gl:'swiftshader',ignoreCertificateErrors:false,disableWebSecurity:false};
 const composition=await selectComposition({serveUrl,id:'ThreeOverlay',browserExecutable:path.resolve(guard),chromiumOptions:options,logLevel:'error'});
 await renderMedia({serveUrl,composition,codec:'h264',outputLocation:path.resolve(out),browserExecutable:path.resolve(guard),chromiumOptions:options,concurrency:1,logLevel:'error'});
 console.log(JSON.stringify({status:'PASS',frames:composition.durationInFrames,source:'original Remotion 4.0.331 overlaying original Three.js WebGL frames',security:'filtered browser flags, local network namespace only; OS browser sandbox unavailable',license:'Remotion evaluation; review eligibility before commercial use'}));
} finally {fs.rmSync(work,{recursive:true,force:true});}
