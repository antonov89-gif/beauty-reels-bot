'use strict';
// Browser + mobile gateway; no external dependencies.
// Fixes vs experimental browser-only version (e58f509):
//  - Basic Auth passthrough for OpenCode mobile app (valid Basic -> proxy, invalid -> 401 + WWW-Authenticate)
//  - SSE: per-connection timeouts disabled only for /event (normal requests keep timeouts)
//  - Per-IP rate limiting (5/min/IP + 30/min global) for BOTH form login and Basic Auth
//  - X-Forwarded-For trusted only from loopback (Codespaces tunnel); otherwise ignored
//  - Basic CSRF: browser POST with wrong Origin -> 403; mobile POST without Origin allowed
//  - Proxied responses get nosniff/referrer-policy/x-accel-buffering (were missing)
//  - GET /__oc_login with valid cookie redirects to / (UX)
//  - SSE keep-alive comment every 20s of silence (mobile app connection survives idle)
//  - /__oc_gateway_health reports pid/uptime (lets CI prove the process survived SSH)
const http = require('node:http');
const crypto = require('node:crypto');
const password = process.env.OPENCODE_SERVER_PASSWORD;
const username = process.env.OPENCODE_SERVER_USERNAME || 'opencode';
const origin = process.env.GATEWAY_ORIGIN;
const port = Number(process.env.GATEWAY_PORT || 4097);
const upstreamPort = Number(process.env.OPENCODE_PORT || 4096);
const upstreamHost = `127.0.0.1:${upstreamPort}`;
const upstreamOrigin = `http://${upstreamHost}`;
if (!password || !origin || new URL(origin).protocol !== 'https:') throw Error('Missing gateway configuration');
const basic = 'Basic ' + Buffer.from(username+':'+password).toString('base64');
const expectedCred = username+':'+password;
const key = crypto.randomBytes(32);
const hash = s => crypto.createHash('sha256').update(s).digest();
const equal = (a,b) => crypto.timingSafeEqual(hash(a),hash(b));
const sign = s => crypto.createHmac('sha256',key).update(s).digest('hex');
const cookie = '__Host-oc_browser';
const age = 8*3600;
const keepaliveMs = Number(process.env.GATEWAY_SSE_KEEPALIVE_MS || 20000);
const failedByIp = new Map();
let failedGlobal = [];
function isLoopback(addr) {
  return addr === '127.0.0.1' || addr === '::1' || addr === '::ffff:127.0.0.1';
}
function looksLikeIp(s) {
  // Loose IPv4/IPv6 check (no DNS names); prevents XFF injection.
  return /^[0-9a-fA-F:.]+$/.test(s) && s.length >= 3 && s.length <= 45;
}
function clientIp(req) {
  // X-Forwarded-For is trusted ONLY when the direct peer is loopback
  // (Codespaces tunnel). Direct (non-loopback) peers can spoof XFF,
  // so it is ignored there and remoteAddress is used instead.
  const remote = String(req.socket.remoteAddress || 'unknown');
  if (isLoopback(remote)) {
    const fwd = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim();
    if (fwd && looksLikeIp(fwd)) return fwd.slice(0, 64);
  }
  return remote.slice(0, 64);
}
function rateLimited(ip) {
  const now = Date.now();
  const arr = (failedByIp.get(ip) || []).filter(t => now - t < 60000);
  failedGlobal = failedGlobal.filter(t => now - t < 60000);
  if (arr.length >= 5 || failedGlobal.length >= 30) {
    failedByIp.set(ip, arr);
    return true;
  }
  return false;
}
function recordFailure(ip) {
  const now = Date.now();
  const arr = (failedByIp.get(ip) || []).filter(t => now - t < 60000);
  arr.push(now);
  failedByIp.set(ip, arr);
  failedGlobal.push(now);
  // Prevent unbounded Map growth: drop empty/old entries
  if (failedByIp.size > 1000) {
    for (const [k, v] of failedByIp) {
      const fresh = v.filter(t => now - t < 60000);
      if (fresh.length === 0) failedByIp.delete(k);
      else failedByIp.set(k, fresh);
    }
  }
}
function basicValid(req) {
  const auth = String(req.headers.authorization || '');
  if (!auth.startsWith('Basic ')) return false;
  try {
    const decoded = Buffer.from(auth.slice(6), 'base64').toString('utf8');
    // Reject malformed (no colon) without leaking details
    if (!decoded.includes(':')) return false;
    return equal(decoded, expectedCred);
  } catch { return false; }
}
function hasBasic(req) {
  return String(req.headers.authorization || '').startsWith('Basic ');
}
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
  headers.host=upstreamHost; headers.authorization=basic;
  if(headers.origin) headers.origin=upstreamOrigin;
  // SSE (/event) is long-lived: no upstream timeout. Normal requests: 30s.
  let isSSE = false;
  try { isSSE = new URL(req.url, origin).pathname === '/event' && req.method === 'GET'; } catch { isSSE = false; }
  const up=http.request({hostname:'127.0.0.1',port:upstreamPort,path:req.url,method:req.method,headers},r=>{
    const h={...r.headers};
    for(const k of ['connection','keep-alive','transfer-encoding','upgrade','set-cookie','www-authenticate','proxy-authenticate',...(h.connection||'').split(',').map(x=>x.trim().toLowerCase())]) delete h[k];
    h['cache-control']='no-store';
    h['x-content-type-options']='nosniff';
    h['referrer-policy']='no-referrer';
    h['x-accel-buffering']='no';
    if (r.statusCode===401) {r.resume();send(res,502,'OpenCode upstream authorization failed');return;}
    if(h.location && h.location.startsWith(upstreamOrigin+'/')) h.location=h.location.slice(upstreamOrigin.length);
    res.writeHead(r.statusCode,h);
    // Flush SSE headers immediately: an idle upstream must not delay the 200 to the client.
    if (isSSE && r.statusCode === 200 && typeof res.flushHeaders === 'function') { try { res.flushHeaders(); } catch { /* ignore */ } }
    r.pipe(res);
    // SSE keep-alive: OpenCode stays silent while idle; GitHub proxy and iOS drop
    // idle connections. Inject a spec-valid comment line after 20s of silence so the
    // mobile app keeps its event stream. Clients ignore ": ..." comments.
    if (isSSE && r.statusCode === 200) {
      let idle = Date.now();
      const beat = setInterval(() => {
        if (res.writableEnded || res.destroyed) { clearInterval(beat); return; }
        if (Date.now() - idle >= keepaliveMs) {
          try { res.write(': oc-keepalive\n\n'); idle = Date.now(); } catch { clearInterval(beat); }
        }
      }, Math.min(5000, keepaliveMs));
      if (beat.unref) beat.unref();
      r.on('data', () => { idle = Date.now(); });
      const stop = () => clearInterval(beat);
      r.on('end', stop); r.on('error', stop); res.on('close', stop);
    }
    r.on('error',()=>res.destroy());
  });
  if (!isSSE) up.setTimeout(30000, () => up.destroy(new Error('upstream timeout')));
  up.on('error',()=>{if(!res.headersSent)send(res,502,'OpenCode unavailable');else res.destroy();});
  req.on('aborted',()=>up.destroy());res.on('close',()=>up.destroy());req.pipe(up);
}
const server=http.createServer(async(req,res)=>{
  try {
    if(!req.url.startsWith('/')||req.url.startsWith('//')) return send(res,400,'Invalid path');
    const pathname=new URL(req.url,origin).pathname;
    // SSE: disable per-connection timeouts only for streaming (normal requests keep server timeouts).
    if (pathname === '/event' && req.method === 'GET') {
      try { req.socket.setTimeout(0); res.setTimeout(0); } catch { /* ignore */ }
    }
    if(pathname==='/__oc_gateway_health'&&req.method==='GET') return send(res,200,JSON.stringify({gateway:true,pid:process.pid,uptime:Math.floor(process.uptime())}),'application/json');
    if(pathname==='/__oc_login'&&req.method==='GET') {
      if (valid(req)) return send(res,303,'','text/plain',{'Location':'/'});
      return login(res);
    }
    if(pathname==='/__oc_login'&&req.method==='POST') {
      if(req.headers.origin!==origin||!String(req.headers['content-type']||'').startsWith('application/x-www-form-urlencoded')) return send(res,403,'Invalid login origin');
      const ip = clientIp(req);
      if(rateLimited(ip)) return send(res,429,'Too many attempts','text/plain; charset=utf-8',{'Retry-After':'60'});
      let data='';for await(const chunk of req){data+=chunk.toString();if(data.length>4096){req.destroy();return;}}
      const pw=new URLSearchParams(data).get('password')||'';
      if(!equal(pw,password)){recordFailure(ip);return login(res,403);}
      const exp=String(Math.floor(Date.now()/1000)+age);
      return send(res,303,'','text/plain',{'Location':'/','Set-Cookie':`${cookie}=${exp}.${sign(exp)}; Path=/; Max-Age=${age}; HttpOnly; Secure; SameSite=Strict`});
    }
    // Mobile app: Basic Auth passthrough (no cookie needed)
    if (hasBasic(req)) {
      const ip = clientIp(req);
      if(rateLimited(ip)) return send(res,429,'Too many attempts','text/plain; charset=utf-8',{'Retry-After':'60','WWW-Authenticate':'Basic realm="OpenCode"'});
      if (!basicValid(req)) {
        recordFailure(ip);
        return send(res,401,'Unauthorized','text/plain; charset=utf-8',{'WWW-Authenticate':'Basic realm="OpenCode"'});
      }
      if(req.headers['sec-fetch-site']==='cross-site') return send(res,403,'Cross-site request refused');
      // CSRF for Basic in browsers: browsers always send Origin on POST.
      // Mobile app sends no Origin -> allow. Wrong Origin -> block.
      if(!['GET','HEAD','OPTIONS'].includes(req.method)) {
        const o = req.headers.origin;
        if (o !== undefined && o !== origin) return send(res,403,'Invalid request origin');
      }
      return proxy(req,res);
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
// Normal requests keep timeouts (Slowloris protection). SSE disables per-connection above.
server.requestTimeout = 300000;
server.headersTimeout = 60000;
server.listen(port,'0.0.0.0');
