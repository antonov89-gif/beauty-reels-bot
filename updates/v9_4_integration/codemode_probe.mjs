// Offline smoke of the original @cloudflare/codemode browser executor.
// Run only with trusted pinned packages in an isolated user + network namespace.
import {createRequire} from 'node:module';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import {pathToFileURL} from 'node:url';
const [graphicsPrefix,codemodePrefix,chromium]=process.argv.slice(2);
if(!graphicsPrefix||!codemodePrefix||!chromium)throw Error('usage: node codemode_probe.mjs GRAPHICS_PREFIX CODEMODE_PREFIX CHROMIUM');
const req=createRequire(path.resolve(graphicsPrefix,'package.json')),puppeteer=req('puppeteer-core');
const browserModule=pathToFileURL(path.resolve(codemodePrefix,'node_modules/@cloudflare/codemode/dist/browser.js')).href;
const acorn=pathToFileURL(path.resolve(codemodePrefix,'node_modules/acorn/dist/acorn.mjs')).href;
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'codemode-probe-')),file=path.join(dir,'index.html');
const html=`<!doctype html><script type="importmap">${JSON.stringify({imports:{acorn}})}</script><script type="module">import {IframeSandboxExecutor} from ${JSON.stringify(browserModule)};window.ready=true;window.test=async()=>{let e=new IframeSandboxExecutor({timeout:5000});let good=await e.execute('async () => await factory.multiplyValue(21)',[{name:'factory',fns:{multiplyValue:async n=>n*2}}]);let blocked=await e.execute('async () => { try { await fetch("https://example.com/"); return "allowed" } catch(e) { return "blocked" } }',[]);return {good,blocked};};</script>`;
fs.writeFileSync(file,html,{flag:'wx'});
let browser;
try {
 browser=await puppeteer.launch({executablePath:path.resolve(chromium),args:['--no-sandbox','--disable-setuid-sandbox','--allow-file-access-from-files'],headless:true});
 const page=await browser.newPage();await page.goto(pathToFileURL(file).href);await page.waitForFunction(()=>window.ready===true,{timeout:5000});
 const result=await page.evaluate(()=>window.test());console.log(JSON.stringify(result));
 if(result.good.result!==42||result.blocked.result!=='blocked')throw Error('executor result mismatch');
} finally {if(browser)await browser.close();fs.rmSync(dir,{recursive:true,force:true});}
