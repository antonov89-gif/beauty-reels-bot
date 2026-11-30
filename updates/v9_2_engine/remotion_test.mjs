// DISABLED: upstream renderer 4.0.331 adds --allow-running-insecure-content.
// Prior evaluation ran on local test assets only; do not run until security is reviewed.
throw new Error('BLOCKED: Remotion Chromium launch includes insecure-content flag');
// Small, local-only evaluation of the ORIGINAL Remotion on already-rendered Three.js frames.
import {createRequire} from 'node:module';
import path from 'node:path';
import fs from 'node:fs';
import os from 'node:os';
const [prefix,frames,out]=process.argv.slice(2);
if(!prefix||!frames||!out)throw Error('usage: node remotion_test.mjs prefix frames new-output.mp4');
if(fs.existsSync(out))throw Error('output exists');
const req=createRequire(path.resolve(prefix,'package.json'));
const chromium=req('@sparticuz/chromium'), {bundle}=req('@remotion/bundler'),{selectComposition,renderMedia}=req('@remotion/renderer');
const work=fs.mkdtempSync(path.join(os.tmpdir(),'remotion-evaluation-')),publicDir=path.join(work,'public');fs.mkdirSync(publicDir);
try {
 for(let i=0;i<12;i++){let name=`frame-${String(i).padStart(6,'0')}.png`;fs.copyFileSync(path.join(frames,name),path.join(publicDir,name),fs.constants.COPYFILE_EXCL);}
 const serveUrl=await bundle({entryPoint:new URL('remotion_entry.cjs',import.meta.url).pathname,publicDir,webpackOverride:c=>{c.resolve.modules=[path.resolve(prefix,'node_modules'),...(c.resolve.modules||[])];return c;},onProgress:()=>{}});
 const options={gl:'swiftshader',ignoreCertificateErrors:false,disableWebSecurity:false};
 const composition=await selectComposition({serveUrl,id:'ThreeOverlay',browserExecutable:await chromium.executablePath(),chromiumOptions:options,logLevel:'error'});
 await renderMedia({serveUrl,composition,codec:'h264',outputLocation:path.resolve(out),browserExecutable:await chromium.executablePath(),chromiumOptions:options,concurrency:1,logLevel:'error'});
 console.log(JSON.stringify({status:'PASS',frames:composition.durationInFrames,source:'original Remotion 4.0.331 overlaying original Three.js WebGL frames',security:'UNVERIFIED: upstream adds insecure-content flag',license:'Remotion evaluation; review eligibility before commercial use'}));
} finally {fs.rmSync(work,{recursive:true,force:true});}
