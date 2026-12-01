'use strict';
// Experimental browser-only gateway; no external dependencies.
const http = require('node:http');
const crypto = require('node:crypto');
const password = process.env.OPENCODE_SERVER_PASSWORD;
const username = process.env.OPENCODE_SERVER_USERNAME || 'opencode';
const origin = process.env.GATEWAY_ORIGIN;
const port = Number(process.env.GATEWAY_PORT || 4097);
if (!password || !origin || new URL(origin).protocol !== 'https:') throw Error('Missing gateway configuration');
const basic = 'Basic ' + Buffer.from(username+':'+password).toString('base64');
const key = crypto.randomBytes(32);
const hash = s => crypto.createHash('sha256').update(s).digest();
const equal = (a,b) => crypto.timingSafeEqual(hash(a),hash(b));
const sign = s => crypto.createHmac('sha256',key).update(s).digest('hex');
const cookie = '__Host-oc_browser';
const age = 8*3600;
let failed = [];
function valid(req) {
  const matches = (req.headers.cookie || '').split(';').map(s=>s.trim()).filter(s=>s.startsWith(cookie+'='));
  if (matches.length !== 1) return false;
  const parts = matches[0].slice(cookie.length+1).split('.');
  if (parts.length !== 2 || !/^\d{10}$/.test(parts[0])) return false;
  const now = Math.floor(Date.now()/1000), expires = Number(parts[0]);
  return expires>now && expires<=now+age && equal(parts[1],sign(parts[0]));
}
function send(res,status,body,type='text/plain; charset=utf-8',extra={}) {
  res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',...extra}); res.end(body);
}
function login(res,status=200) {
  send(res,status,'<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OpenCode</title><main style="max-width:360px;margin:12vh auto;padding:20px;font:18px system-ui"><h1>OpenCode</h1><p>Введите существующий пароль OpenCode.</p><form method="post" action="/__oc_login"><input name="password" type="password" autocomplete="current-password" required style="box-sizing:border-box;width:100%;padding:12px;font-size:18px"><button style="margin-top:12px;padding:12px;font-size:18px">Войти</button></form></main></html>','text/html; charset=utf-8',{'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"});
}
const hop = new Set(['connection','keep-alive','proxy-authenticate','proxy-authorization','te','trailer','transfer-encoding','upgrade','host','authorization','cookie','x-github-token','forwarded','referer']);
function proxy(req,res) {
  const headers={};
  const connectionTokens=(req.headers.connection||'').toLowerCase().split(',').map(s=>s.trim());
  for(const [k,v] of Object.entries(req.headers)) if(!hop.has(k)&&!connectionTokens.includes(k)&&!k.startsWith('x-forwarded-')&&!k.startsWith('x-github-')) headers[k]=v;
  headers.host='127.0.0.1:4096'; headers.authorization=basic;
  if(headers.origin) headers.origin='http://127.0.0.1:4096';
  const up=http.request({hostname:'127.0.0.1',port:4096,path:req.url,method:req.method,headers},r=>{
    const h={...r.headers};
    for(const k of ['connection','keep-alive','transfer-encoding','upgrade','set-cookie','www-authenticate','proxy-authenticate',...(h.connection||'').split(',').map(x=>x.trim().toLowerCase())]) delete h[k];
    h['cache-control']='no-store';
    if (r.statusCode===401) {r.resume();send(res,502,'OpenCode upstream authorization failed');return;}
    if(h.location && h.location.startsWith('http://127.0.0.1:4096/')) h.location=h.location.slice('http://127.0.0.1:4096'.length);
    res.writeHead(r.statusCode,h);r.pipe(res);r.on('error',()=>res.destroy());
  });
  up.on('error',()=>{if(!res.headersSent)send(res,502,'OpenCode unavailable');else res.destroy();});
  req.on('aborted',()=>up.destroy());res.on('close',()=>up.destroy());req.pipe(up);
}
const server=http.createServer(async(req,res)=>{
  try {
    if(!req.url.startsWith('/')||req.url.startsWith('//')) return send(res,400,'Invalid path');
    const pathname=new URL(req.url,origin).pathname;
    if(pathname==='/__oc_gateway_health'&&req.method==='GET') return send(res,200,'{"gateway":true}','application/json');
    if(pathname==='/__oc_login'&&req.method==='GET') return login(res);
    if(pathname==='/__oc_login'&&req.method==='POST') {
      if(req.headers.origin!==origin||!String(req.headers['content-type']||'').startsWith('application/x-www-form-urlencoded')) return send(res,403,'Invalid login origin');
      failed=failed.filter(t=>Date.now()-t<60000);if(failed.length>=8)return send(res,429,'Too many attempts');
      let data='';for await(const chunk of req){data+=chunk.toString();if(data.length>4096){req.destroy();return;}}
      const pw=new URLSearchParams(data).get('password')||'';
      if(!equal(pw,password)){failed.push(Date.now());return login(res,403);}
      const exp=String(Math.floor(Date.now()/1000)+age);
      return send(res,303,'','text/plain',{'Location':'/','Set-Cookie':`${cookie}=${exp}.${sign(exp)}; Path=/; Max-Age=${age}; HttpOnly; Secure; SameSite=Strict`});
    }
    if(!valid(req)) {
      if(req.method==='GET' && String(req.headers.accept||'').includes('text/html')) return login(res);
      return send(res,401,'Gateway login required');
    }
    if(!['GET','HEAD','OPTIONS'].includes(req.method)&&req.headers.origin!==origin) return send(res,403,'Invalid request origin');
    if(req.headers['sec-fetch-site']==='cross-site') return send(res,403,'Cross-site request refused');
    proxy(req,res);
  } catch {if(!res.headersSent)send(res,400,'Request failed');else res.destroy();}
});
server.on('upgrade',(req,socket)=>socket.end('HTTP/1.1 501 Not Implemented\r\nConnection: close\r\n\r\n'));
server.listen(port,'0.0.0.0');
