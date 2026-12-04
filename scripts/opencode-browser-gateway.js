'use strict';
// OpenCode browser/mobile gateway (no external dependencies).
//
// Security model for a possibly PUBLIC edge (Codespaces port 4097):
//  - Front door: GATEWAY_PASSWORD (>=24 chars, must differ from OPENCODE_SERVER_PASSWORD).
//    Phones never hold the OpenCode password; the gateway injects it upstream only.
//  - Hard public window: the gateway itself refuses every request once the deadline in
//    GATEWAY_EXPIRY_FILE (or GATEWAY_PUBLIC_UNTIL) has passed. This does not depend on
//    GitHub Actions, the watchdog, or any network API.
//  - Brute force: failed attempts only, per client key and globally; a correct credential
//    is never limited (the owner's phone can never lock itself out). All counters are
//    bounded in memory (max keys, max samples per key, capped global ring buffer).
//  - FAIL CLOSED: a request that came through the tunnel (non-loopback peer, or a peer
//    that presents forwarding headers) is refused with 503 when the approval marker is
//    missing, corrupt or expired. A local request from this machine (loopback peer with
//    no forwarding headers) keeps working so start/verify/watchdog can run in private mode.
//  - X-Forwarded-For is NOT trusted by default (GATEWAY_TRUST_XFF=1 opts in). Even then it
//    must come from a loopback peer and be a syntactically valid IP. The mere *presence*
//    of forwarding headers only classifies a request as coming from the tunnel.
//  - Existing connections are terminated when the window closes: SSE streams and proxied
//    requests are tracked and destroyed at the deadline (never left open past it).
//  - SSE: flush headers, bound upstream silence, and send keep-alive comments only
//    between events. Reconnection is a fresh GET, independent of prompt submission.
//  - /__oc_gateway_health: pid/uptime only to loopback peers; everyone else sees flags.
const http = require('node:http');
const crypto = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const password = process.env.OPENCODE_SERVER_PASSWORD;
const frontPassword = process.env.GATEWAY_PASSWORD;
const username = process.env.OPENCODE_SERVER_USERNAME || 'opencode';
const origin = process.env.GATEWAY_ORIGIN;
const port = Number(process.env.GATEWAY_PORT || 4097);
const bindHost = process.env.GATEWAY_BIND || '0.0.0.0';
const upstreamPort = Number(process.env.OPENCODE_PORT || 4096);
const upstreamHost = `127.0.0.1:${upstreamPort}`;
const upstreamOrigin = `http://${upstreamHost}`;
const keepaliveMs = Number(process.env.GATEWAY_SSE_KEEPALIVE_MS || 20000);
const sseTimeoutMs = Number(process.env.GATEWAY_SSE_TIMEOUT_MS || 90000);
const expiryFile = process.env.GATEWAY_EXPIRY_FILE
  || path.join(os.homedir(), '.config', 'opencode-browser-gateway', 'public_until');
// Deadline is always read from the owner's on-disk marker.
const trustXff = process.env.GATEWAY_TRUST_XFF === '1';   // opt-in, never default

if (!password || !origin || new URL(origin).protocol !== 'https:') throw Error('Missing gateway configuration');
if (!frontPassword) throw Error('Separate gateway password required');
if (!Number.isSafeInteger(keepaliveMs) || !Number.isSafeInteger(sseTimeoutMs)
    || keepaliveMs < 20 || sseTimeoutMs <= keepaliveMs || sseTimeoutMs > 300000)
  throw Error('Invalid SSE timeouts');
if (process.env.GATEWAY_PASSWORD) {
  if (String(process.env.GATEWAY_PASSWORD).length < 24) throw Error('GATEWAY_PASSWORD too short (min 24 chars)');
  if (process.env.GATEWAY_PASSWORD === password) throw Error('GATEWAY_PASSWORD must differ from OPENCODE_SERVER_PASSWORD');
}

const basic = 'Basic ' + Buffer.from(username + ':' + password).toString('base64');
const expectedCred = username + ':' + frontPassword;
const key = crypto.randomBytes(32);
const hash = s => crypto.createHash('sha256').update(s).digest();
const equal = (a, b) => crypto.timingSafeEqual(hash(a), hash(b));
const sign = s => crypto.createHmac('sha256', key).update(s).digest('hex');
const cookie = '__Host-oc_browser';
const age = 8 * 3600;

// ---------------------------------------------------------------- public window
// 0 means "no usable approval marker": the file is absent, unreadable or corrupt.
// Such a state is NOT an open window - for anything that arrives from outside the
// machine it is closed (fail-closed).
let expiryCache = { at: 0, value: 0 };
function publicDeadline() {
  const now = Date.now();
  if (now - expiryCache.at < 2000) return expiryCache.value;
  let value = 0;
  try {
    const m = String(fs.readFileSync(expiryFile, 'utf8')).match(/^EXPIRY=([0-9]{10})\n?$/);
    if (m) {
      const candidate = Number(m[1]);
      // A sane deadline is a real epoch in seconds; anything else is corruption.
      if (Number.isFinite(candidate) && candidate > 1600000000 && candidate <= Math.floor(now / 1000) + 86400) value = candidate;
    }
  } catch { value = 0; }
  expiryCache = { at: now, value };
  return value;
}
function isExpired() {
  const deadline = publicDeadline();
  return deadline > 0 && Math.floor(Date.now() / 1000) >= deadline;
}
// window: 'active' | 'expired' | 'absent' (absent == missing/corrupt marker)
function windowState() {
  const deadline = publicDeadline();
  if (deadline <= 0) return 'absent';
  return Math.floor(Date.now() / 1000) >= deadline ? 'expired' : 'active';
}
function forwardingHeaders(req) {
  return Boolean(
    req.headers['x-forwarded-for'] || req.headers['x-forwarded-host'] ||
    req.headers['x-forwarded-proto'] || req.headers['x-real-ip'] ||
    req.headers['forwarded'] || req.headers['x-github-token'] || req.headers['x-github-request-id']);
}
// A request is "from outside" when it does not come from this machine, or when it came
// through the Codespaces tunnel (which always adds forwarding headers from loopback).
function isPublicRequest(req) {
  const peer = String(req.socket.remoteAddress || '');
  if (!isLoopback(peer)) return true;
  return forwardingHeaders(req);
}

// ---------------------------------------------------------------- limits
// Bounded on purpose: an attacker must not be able to grow memory without limit.
const MINUTE = 60000, HOUR = 3600000;
const FAIL_PER_MIN = 5, FAIL_PER_HOUR = 10, BLOCK_MS = 15 * 60000;
const GLOBAL_FAIL_PER_MIN = 60;
const MAX_KEYS = 1024, MAX_SAMPLES = 64, MAX_GLOBAL_SAMPLES = GLOBAL_FAIL_PER_MIN * 3;
const failures = new Map();   // key -> { hops: number[], until: number }
let globalHops = [];          // capped ring of recent failures (all keys)

function isLoopback(addr) {
  return addr === '127.0.0.1' || addr === '::1' || addr === '::ffff:127.0.0.1';
}
function looksLikeIp(s) {
  return /^[0-9a-fA-F:.]+$/.test(s) && s.length >= 3 && s.length <= 45;
}
function clientKey(req) {
  const remote = String(req.socket.remoteAddress || 'unknown');
  // XFF is only meaningful behind the local tunnel; anything else is untrusted.
  if (trustXff && isLoopback(remote)) {
    const fwd = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim();
    if (fwd && looksLikeIp(fwd)) return 'xff:' + fwd.slice(0, 64);
  }
  return 'peer:' + remote.slice(0, 64);
}
function dropOldSamples(arr, now) {
  const cutoff = now - HOUR;
  return arr.filter(t => t > cutoff);
}
function pruneKey(keyNow, entry, now) {
  entry.hops = dropOldSamples(entry.hops, now).slice(-MAX_SAMPLES);
  if (entry.until <= now && entry.hops.length === 0) failures.delete(keyNow);
  else failures.set(keyNow, entry);
}
function evictIfNeeded(now) {
  if (failures.size <= MAX_KEYS) return;
  // Drop the least recently active keys first; keeps memory strictly bounded.
  const ordered = [...failures.entries()].sort((a, b) => {
    const la = a[1].hops.length ? a[1].hops[a[1].hops.length - 1] : 0;
    const lb = b[1].hops.length ? b[1].hops[b[1].hops.length - 1] : 0;
    return la - lb;
  });
  const excess = failures.size - MAX_KEYS;
  for (let i = 0; i < excess; i++) failures.delete(ordered[i][0]);
}
function retryAfter(ckey) {
  const now = Date.now();
  const entry = failures.get(ckey);
  const globalRecent = globalHops.filter(t => now - t < MINUTE).length;
  if (entry) {
    if (entry.until > now) return Math.ceil((entry.until - now) / 1000);
    const hops = dropOldSamples(entry.hops, now);
    if (hops.length >= FAIL_PER_HOUR) {
      entry.hops = hops; entry.until = now + BLOCK_MS;
      failures.set(ckey, entry);
      return BLOCK_MS / 1000;
    }
    if (hops.filter(t => now - t < MINUTE).length >= FAIL_PER_MIN) return 60;
  }
  if (globalRecent >= GLOBAL_FAIL_PER_MIN) return 60;   // safety net against XFF rotation
  return 0;
}
function recordFailure(ckey) {
  const now = Date.now();
  const entry = failures.get(ckey) || { hops: [], until: 0 };
  entry.hops = dropOldSamples(entry.hops, now);
  entry.hops.push(now);
  if (entry.hops.length > MAX_SAMPLES) entry.hops = entry.hops.slice(-MAX_SAMPLES);
  failures.set(ckey, entry);
  globalHops.push(now);
  if (globalHops.length > MAX_GLOBAL_SAMPLES) globalHops = globalHops.slice(-MAX_GLOBAL_SAMPLES);
  evictIfNeeded(now);
  const secs = retryAfter(ckey);
  if (secs > 60) {
    const tag = crypto.createHash('sha256').update(ckey).digest('hex').slice(0, 10);
    console.error(`gateway: brute-force lockout key=${tag} samples=${entry.hops.length} for=${secs}s`);
  }
  return secs;
}
function clearFailures(ckey) { failures.delete(ckey); }

// ---------------------------------------------------------------- auth helpers
function basicValid(req) {
  const auth = String(req.headers.authorization || '');
  if (!auth.startsWith('Basic ')) return false;
  try {
    const decoded = Buffer.from(auth.slice(6), 'base64').toString('utf8');
    if (!decoded.includes(':')) return false;
    return equal(decoded, expectedCred);
  } catch { return false; }
}
function hasBasic(req) { return String(req.headers.authorization || '').startsWith('Basic '); }
function valid(req) {
  const matches = (req.headers.cookie || '').split(';').map(s => s.trim()).filter(s => s.startsWith(cookie + '='));
  if (matches.length !== 1) return false;
  const parts = matches[0].slice(cookie.length + 1).split('.');
  if (parts.length !== 2 || !/^\d{10}$/.test(parts[0])) return false;
  const now = Math.floor(Date.now() / 1000), expires = Number(parts[0]);
  return expires > now && expires <= now + age && equal(parts[1], sign(parts[0]));
}
// Fetch Metadata is browser-generated (forbidden to page JavaScript).
// The tunnel may rewrite Origin; same-origin fetch metadata is independent proof.
// Cookie-authenticated mutations never accept a missing/opaque origin alone.
function browserMutationAllowed(req) {
  const site = req.headers['sec-fetch-site'];
  if (site === 'cross-site' || site === 'same-site') return false;
  if (req.headers.origin === origin) return true;
  return site === 'same-origin';
}
const baseHeaders = { 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer' };
function send(res, status, body, type = 'text/plain; charset=utf-8', extra = {}) {
  res.writeHead(status, { 'Content-Type': type, ...baseHeaders, ...extra });
  res.end(body);
}
const loginCookie = '__Host-oc_login';
const loginChallenges = new Map();
function newLoginChallenge() {
  const now = Date.now();
  for (const [k, until] of loginChallenges) if (until <= now) loginChallenges.delete(k);
  while (loginChallenges.size >= 512) loginChallenges.delete(loginChallenges.keys().next().value);
  const nonce = crypto.randomBytes(32).toString('hex');
  loginChallenges.set(nonce, now + 300000);
  return nonce;
}
function consumeLoginChallenge(req, token) {
  if (!/^[0-9a-f]{64}$/.test(token || '')) return false;
  const matches = String(req.headers.cookie || '').split(';').map(s => s.trim()).filter(s => s.startsWith(loginCookie + '='));
  if (matches.length !== 1 || !equal(matches[0].slice(loginCookie.length + 1), token)) return false;
  const until = loginChallenges.get(token);
  loginChallenges.delete(token);
  return Number.isFinite(until) && until > Date.now();
}
function login(res, status = 200) {
  const nonce = newLoginChallenge();
  send(res, status, '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OpenCode</title><main style="max-width:360px;margin:12vh auto;padding:20px;font:18px system-ui"><h1>OpenCode</h1><p><a href="/__oc_browser_login">Вход через окно браузера (iPhone)</a></p><p>Или введите пароль шлюза.</p><form method="post" action="/__oc_login"><input type="hidden" name="csrf" value="' + nonce + '"><input name="password" type="password" autocomplete="current-password" required style="box-sizing:border-box;width:100%;padding:12px;font-size:18px"><button style="margin-top:12px;padding:12px;font-size:18px">Войти</button></form></main></html>',
    'text/html; charset=utf-8',
    { 'Set-Cookie': loginCookie + '=' + nonce + '; Path=/; Max-Age=300; HttpOnly; Secure; SameSite=Lax', 'Referrer-Policy': 'same-origin', 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'" });
}

// ---------------------------------------------------------------- live connections
// Everything that can outlive a single request is tracked, so closing the window also
// closes open SSE streams and in-flight proxied requests instead of waiting for them.
const live = new Set();
let sweeps = 0;
function track(entry) {
  live.add(entry);
  return entry;
}
function untrack(entry) { live.delete(entry); }
function sweep(reason) {
  if (live.size === 0) return 0;
  let closed = 0;
  for (const c of live) {
    try {
      if (!c.res.writableEnded && !c.res.destroyed) {
        if (!c.res.headersSent) {
          send(c.res, 503, 'Gateway public window closed. Reconnect after the owner re-opens it.',
            'text/plain; charset=utf-8', { 'X-Oc-Gateway-Expired': '1', 'Retry-After': '60' });
        } else if (c.sse) {
          // Tell the mobile client why the stream stops, then end it cleanly.
          try { c.res.end(': oc-window-closed\n\n'); } catch { c.res.destroy(); }
        } else {
          c.res.destroy();
        }
        closed++;
      }
    } catch { /* ignore */ }
    try { if (c.up) c.up.destroy(); } catch { /* ignore */ }
    try { if (c.socket) c.socket.destroy(); } catch { /* ignore */ }
    live.delete(c);
  }
  if (closed) console.error(`gateway: closed ${closed} live connection(s) at ${reason}`);
  sweeps++;
  return closed;
}
let expiryTimer = null, lastArmedDeadline = 0;
function armExpiry() {
  const deadline = publicDeadline();
  if (deadline === lastArmedDeadline && expiryTimer) return;
  lastArmedDeadline = deadline;
  if (expiryTimer) { clearTimeout(expiryTimer); expiryTimer = null; }
  if (deadline <= 0) return;
  const ms = deadline * 1000 - Date.now();
  if (ms <= 0) return;
  expiryTimer = setTimeout(() => {
    expiryTimer = null;
    lastArmedDeadline = 0;
    if (isExpired() || windowState() !== 'active') sweep('deadline');
    armExpiry();
  }, Math.min(ms + 50, 2 ** 31 - 1));
  if (expiryTimer.unref) expiryTimer.unref();
}
// Backstop: catches a marker edited to the past, or removed, while streams are open.
const expiryGuard = setInterval(() => {
  if (windowState() !== 'active' && live.size > 0) sweep('window-' + windowState());
  armExpiry();
}, 2000);
if (expiryGuard.unref) expiryGuard.unref();

// ---------------------------------------------------------------- proxy
const hop = new Set(['connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailer', 'transfer-encoding', 'upgrade', 'host', 'authorization', 'cookie', 'x-github-token', 'forwarded', 'referer']);
const ssePaths = new Set(['/event', '/global/event']);
const maxPromptBytes = 1024 * 1024;
const maxPromptUploads = 16;
const receiptTtl = 24 * HOUR;
const maxReceipts = 8192;
let receipts;
let promptUploads = 0;
let commandLookups = 0;

function reservePrompt(key, digest) {
  if (!receipts) {
    const { DatabaseSync } = require('node:sqlite');
    const dir = path.join(os.homedir(), '.local', 'state', 'opencode-browser-gateway');
    fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
    const file = path.join(dir, 'prompt-receipts.sqlite');
    fs.closeSync(fs.openSync(file, 'a', 0o600));
    const db = new DatabaseSync(file);
    try {
      db.exec(`PRAGMA busy_timeout=1000;
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS receipts (
          key TEXT PRIMARY KEY, digest TEXT NOT NULL, expires INTEGER NOT NULL,
          accepted INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS receipts_expiry ON receipts(expires);`);
      receipts = db;
    } catch (err) {
      db.close();
      throw err;
    }
  }
  receipts.exec('BEGIN IMMEDIATE');
  try {
    const now = Date.now();
    receipts.prepare('DELETE FROM receipts WHERE expires <= ?').run(now);
    const existing = receipts.prepare('SELECT digest, accepted FROM receipts WHERE key = ?').get(key);
    let result = 'reserved';
    if (existing) {
      result = existing.digest === digest && existing.accepted ? 'accepted' : 'conflict';
    } else if (receipts.prepare('SELECT count(*) AS total FROM receipts').get().total >= maxReceipts) {
      result = 'full';
    } else {
      receipts.prepare('INSERT INTO receipts (key, digest, expires) VALUES (?, ?, ?)').run(key, digest, now + receiptTtl);
    }
    receipts.exec('COMMIT');
    return result;
  } catch (err) {
    receipts.exec('ROLLBACK');
    throw err;
  }
}

async function proxy(req, res, pathname) {
  const isSSE = req.method === 'GET' && ssePaths.has(pathname);
  // OpenCode 1.19.6 can cache an interrupted command catalog initialization.
  // Let the read finish after a mobile or tunnel disconnect within the normal deadline.
  const commandLookup = req.method === 'GET' && pathname === '/command'
    && !req.headers['transfer-encoding'] && !Number(req.headers['content-length']);
  if (commandLookup && commandLookups >= 16)
    return send(res, 503, 'Too many command lookups', undefined, { 'Retry-After': '2' });
  const promptRoute = req.method === 'POST' && pathname.match(/^\/session\/([^/]+)\/prompt_async\/?$/);
  const explicitKey = promptRoute ? req.headers['idempotency-key'] : undefined;
  const length = req.headers['content-length'];
  let body;
  let receiptKey;
  if (explicitKey !== undefined && !/^[\w.:-]{1,128}$/.test(explicitKey))
    return send(res, 400, 'Invalid Idempotency-Key');
  if (explicitKey !== undefined && Number(length) > maxPromptBytes)
    return send(res, 413, 'Keyed prompt exceeds 1 MiB');
  const nativeJson = promptRoute && !req.headers['content-encoding']
    && /^application\/json(?:\s*;|$)/i.test(req.headers['content-type'] || '');
  if (explicitKey !== undefined || (nativeJson && length !== undefined && Number(length) <= maxPromptBytes)) {
    if (promptUploads >= maxPromptUploads) return send(res, 429, 'Too many prompt uploads', undefined, { 'Retry-After': '2' });
    promptUploads++;
    try {
      const chunks = [];
      let size = 0;
      for await (const chunk of req.iterator({ destroyOnReturn: false })) {
        size += chunk.length;
        if (size > maxPromptBytes) {
          res.setHeader('Connection', 'close');
          return send(res, 413, 'Keyed prompt exceeds 1 MiB');
        }
        chunks.push(chunk);
      }
      body = Buffer.concat(chunks, size);
    } finally {
      promptUploads--;
    }
    if (res.destroyed) return;
    if (windowState() !== 'active') return expiredResponse(res, windowState());
    let messageID;
    if (nativeJson) {
      try { messageID = JSON.parse(body)?.messageID; } catch { /* upstream validates JSON */ }
    }
    const nativeKey = typeof messageID === 'string' && /^msg_[\w-]{1,124}$/.test(messageID) ? messageID : '';
    if (nativeKey || explicitKey) {
      receiptKey = hash(JSON.stringify([decodeURIComponent(promptRoute[1]), nativeKey ? 'message' : 'header', nativeKey || explicitKey])).toString('hex');
      let state;
      try {
        state = reservePrompt(receiptKey, hash(body).toString('hex'));
      } catch {
        return send(res, 503, 'Prompt receipt storage unavailable; request was not submitted');
      }
      if (state === 'accepted') {
        res.writeHead(204, { 'Cache-Control': 'no-store', 'X-Oc-Prompt-Replay': '1' });
        return res.end();
      }
      if (state === 'conflict')
        return send(res, 409, 'Prompt already submitted or outcome unknown. Check the session before submitting again.');
      if (state === 'full') return send(res, 503, 'Prompt receipt storage full; request was not submitted');
    }
  }

  const headers = {};
  const connectionTokens = (req.headers.connection || '').toLowerCase().split(',').map(s => s.trim());
  for (const [k, v] of Object.entries(req.headers)) {
    if (!hop.has(k) && !connectionTokens.includes(k) && !k.startsWith('x-forwarded-') && !k.startsWith('x-github-')) headers[k] = v;
  }
  headers.host = upstreamHost;
  headers.authorization = basic;
  if (headers.origin) headers.origin = upstreamOrigin;
  if (isSSE) headers['accept-encoding'] = 'identity';
  if (body !== undefined) headers['content-length'] = body.length;

  const up = http.request({ hostname: '127.0.0.1', port: upstreamPort, path: req.url, method: req.method, headers }, r => {
    if (receiptKey && r.statusCode === 204) {
      try { receipts.prepare('UPDATE receipts SET accepted = 1 WHERE key = ?').run(receiptKey); }
      catch { console.error('gateway: could not record prompt acknowledgement'); }
    }
    if (res.destroyed) { r.resume(); return; }
    const h = { ...r.headers };
    for (const k of ['connection', 'keep-alive', 'transfer-encoding', 'upgrade', 'set-cookie', 'www-authenticate', 'proxy-authenticate', ...(h.connection || '').split(',').map(x => x.trim().toLowerCase())]) delete h[k];
    h['cache-control'] = 'no-store';
    h['x-content-type-options'] = 'nosniff';
    h['referrer-policy'] = 'same-origin';
    h['x-accel-buffering'] = 'no';
    // Set by this proxy, never used as an authentication credential.
    h['x-oc-upstream-response'] = '1';
    if (r.statusCode === 401) { r.resume(); send(res, 502, 'OpenCode upstream authorization failed'); return; }
    if (h.location && h.location.startsWith(upstreamOrigin + '/')) h.location = h.location.slice(upstreamOrigin.length);
    res.writeHead(r.statusCode, h);
    const stream = isSSE && r.statusCode === 200 && /^text\/event-stream(?:[\s;]|$)/i.test(h['content-type'] || '');
    if (isSSE) {
      // Retain transport liveness even when the downstream socket is kept alive by comments.
      r.setTimeout(sseTimeoutMs, () => r.destroy());
    }
    if (stream) {
      res.flushHeaders();
    }
    r.pipe(res);
    if (stream && !h['content-length'] && (!h['content-encoding'] || h['content-encoding'] === 'identity')) {
      let idle = Date.now();
      let trailing = '';
      const beat = setInterval(() => {
        if (res.writableEnded || res.destroyed) { clearInterval(beat); return; }
        // A TCP chunk can end inside a JSON string or between two UTF-8 bytes.
        if (!res.writableNeedDrain && (trailing === '' || /\n\r?\n$/.test(trailing))
            && Date.now() - idle >= keepaliveMs) {
          try { res.write(': oc-keepalive\n\n'); idle = Date.now(); } catch { clearInterval(beat); }
        }
      }, Math.min(5000, keepaliveMs));
      if (beat.unref) beat.unref();
      r.on('data', chunk => {
        trailing = (trailing + chunk.subarray(-4).toString('latin1')).slice(-4);
        idle = Date.now();
      });
      const stop = () => clearInterval(beat);
      r.on('end', stop); r.on('error', stop); res.on('close', stop);
    }
    r.on('error', () => res.destroy());
    r.on('aborted', () => res.destroy());
  });
  const headerDeadline = setTimeout(() => up.destroy(new Error('upstream response timeout')), 30000);
  up.on('response', () => clearTimeout(headerDeadline));
  if (!isSSE) up.setTimeout(30000, () => up.destroy(new Error('upstream timeout')));
  up.on('error', () => {
    if (res.destroyed) return;
    if (!res.headersSent) send(res, 502, receiptKey
      ? 'Prompt outcome unknown. Check the session before submitting again.'
      : 'OpenCode unavailable');
    else res.destroy();
  });
  if (!commandLookup) req.on('aborted', () => up.destroy());
  if (commandLookup) commandLookups++;
  res.on('close', () => { if (!receiptKey && !commandLookup) up.destroy(); });
  // Registered so that closing the public window also kills an open SSE stream or a
  // long-running proxied request instead of letting it live past the deadline.
  const entry = track({ res, up, socket: req.socket, sse: isSSE });
  const untrackEntry = () => untrack(entry);
  res.on('finish', untrackEntry);
  up.on('close', () => {
    if (commandLookup) commandLookups--;
    clearTimeout(headerDeadline);
    untrackEntry();
  });
  if (body !== undefined || commandLookup) up.end(body);
  else req.pipe(up);
}

// ---------------------------------------------------------------- server
function expiredResponse(res, reason = 'expired') {
  // reason 'expired'  -> the approval existed and ran out (deadline passed);
  // reason 'absent'   -> no usable approval marker at all (missing or corrupt): also closed.
  const extra = reason === 'absent'
    ? { 'X-Oc-Gateway-Closed': 'no-window', 'Retry-After': '60' }
    : { 'X-Oc-Gateway-Expired': '1', 'Retry-After': '60' };
  const body = reason === 'absent'
    ? 'Gateway has no valid public window. Access is denied until an owner opens it.'
    : 'Gateway public window expired. Access is denied until an owner re-opens it.';
  send(res, 503, body, 'text/plain; charset=utf-8', extra);
}

const server = http.createServer(async (req, res) => {
  try {
    if (!req.url.startsWith('/') || req.url.startsWith('//')) return send(res, 400, 'Invalid path');
    const pathname = new URL(req.url, origin).pathname;

    // Health is deliberately available even when the window is expired (CI/watchdog need it),
    // and it never leaks pid/uptime to non-loopback peers.
    if (pathname === '/__oc_gateway_health' && req.method === 'GET') {
      const loop = isLoopback(String(req.socket.remoteAddress || '')) && !forwardingHeaders(req);
      const state = windowState();
      const body = loop
        ? { gateway: true, pid: process.pid, uptime: Math.floor(process.uptime()), expired: state === 'expired', window: state, deadline: publicDeadline(), live: live.size }
        : { gateway: true, expired: state === 'expired', closed: state !== 'active' };
      return send(res, 200, JSON.stringify(body), 'application/json');
    }

    // HARD EXPIRY: every other path is refused once the public window closed, including
    // requests that carry a valid password or cookie. No external service is involved.
    const state = windowState();
    if (state === 'expired') return expiredResponse(res, 'expired');

    // FAIL CLOSED: a missing or corrupt approval marker is not an open window. Anything
    // that arrived through the tunnel is refused, even with a correct password. Only a
    // request from this machine without forwarding headers (start/verify/watchdog in
    // private mode) may proceed without a marker.
    if (state === 'absent') return expiredResponse(res, 'absent');
    armExpiry();

    // Browser-native Basic login avoids a form POST through the tunnel.
    // The password remains in the Authorization header, never in a URL.
    if (pathname === '/__oc_browser_login' && req.method === 'GET') {
      if (req.headers['sec-fetch-site'] === 'cross-site' ||
          (req.headers.origin !== undefined && req.headers.origin !== origin))
        return send(res, 403, 'Cross-site login refused');
      if (!basicValid(req)) {
        const secs = hasBasic(req) ? recordFailure(clientKey(req)) : 0;
        return send(res, secs ? 429 : 401, 'Enter gateway username and password',
          'text/plain; charset=utf-8', {
            'WWW-Authenticate': 'Basic realm="OpenCode Gateway"',
            ...(secs ? {'Retry-After': String(secs)} : {})
          });
      }
      clearFailures(clientKey(req));
      const exp = String(Math.floor(Date.now() / 1000) + age);
      return send(res, 303, '', 'text/plain', {
        Location: '/',
        'Set-Cookie': `${cookie}=${exp}.${sign(exp)}; Path=/; Max-Age=${age}; HttpOnly; Secure; SameSite=Strict`
      });
    }
    if (pathname === '/__oc_login' && req.method === 'GET') {
      if (valid(req)) return send(res, 303, '', 'text/plain', { Location: '/' });
      return login(res);
    }
    if (pathname === '/__oc_login' && req.method === 'POST') {
      const suppliedOrigin = req.headers.origin;
      if (req.headers['sec-fetch-site'] === 'cross-site' ||
          (suppliedOrigin !== undefined && suppliedOrigin !== 'null' && suppliedOrigin !== origin) ||
          !String(req.headers['content-type'] || '').toLowerCase().startsWith('application/x-www-form-urlencoded'))
        return send(res, 403, 'Invalid login origin');
      const ckey = clientKey(req);
      let data = '';
      for await (const chunk of req) { data += chunk.toString(); if (data.length > 4096) { req.destroy(); return; } }
      const params = new URLSearchParams(data);
      if (windowState() !== 'active') return expiredResponse(res, windowState());
      if (params.getAll('csrf').length !== 1 || !consumeLoginChallenge(req, params.get('csrf')))
        return send(res, 403, 'Login form expired or cookie unavailable. Reload the server page.');
      const pw = params.get('password') || '';
      if (!equal(pw, frontPassword)) {
        const secs = recordFailure(ckey);
        if (secs) return send(res, 429, 'Too many attempts', 'text/plain; charset=utf-8', { 'Retry-After': String(secs) });
        return login(res, 403);
      }
      clearFailures(ckey);
      const exp = String(Math.floor(Date.now() / 1000) + age);
      return send(res, 303, '', 'text/plain', { Location: '/', 'Set-Cookie': `${cookie}=${exp}.${sign(exp)}; Path=/; Max-Age=${age}; HttpOnly; Secure; SameSite=Strict` });
    }
    // Mobile app: Basic passthrough, no cookie.
    if (hasBasic(req)) {
      const ckey = clientKey(req);
      if (!basicValid(req)) {
        const secs = recordFailure(ckey);
        if (secs) return send(res, 429, 'Too many attempts', 'text/plain; charset=utf-8', { 'Retry-After': String(secs), 'WWW-Authenticate': 'Basic realm="OpenCode"' });
        return send(res, 401, 'Unauthorized', 'text/plain; charset=utf-8', { 'WWW-Authenticate': 'Basic realm="OpenCode"' });
      }
      clearFailures(ckey);
      if (req.headers['sec-fetch-site'] === 'cross-site') return send(res, 403, 'Cross-site request refused');
      if (!['GET', 'HEAD', 'OPTIONS'].includes(req.method)) {
        const o = req.headers.origin;
        if (valid(req)) {
          if (!browserMutationAllowed(req)) return send(res, 403, 'Invalid request origin');
        } else if (o !== undefined && o !== origin) {
          // Browser Basic credentials can accompany browser navigation. Only accept
          // the browser-generated same-origin proof, not an arbitrary missing origin.
          if (!browserMutationAllowed(req)) return send(res, 403, 'Invalid request origin');
        } else if (req.headers['sec-fetch-site'] === 'same-site') {
          return send(res, 403, 'Cross-site request refused');
        }
      }
      return await proxy(req, res, pathname);
    }
    if (!valid(req)) {
      if (req.method === 'GET' && String(req.headers.accept || '').includes('text/html')) return login(res);
      return send(res, 401, 'Gateway login required', 'text/plain; charset=utf-8', { 'WWW-Authenticate': 'Basic realm="OpenCode"' });
    }
    if (!['GET', 'HEAD', 'OPTIONS'].includes(req.method) && !browserMutationAllowed(req)) return send(res, 403, 'Invalid request origin');
    if (req.headers['sec-fetch-scheme'] === 'cross-site' || req.headers['sec-fetch-site'] === 'cross-site') return send(res, 403, 'Cross-site request refused');
    await proxy(req, res, pathname);
  } catch {
    if (res.destroyed) return;
    if (!res.headersSent) send(res, 400, 'Request failed'); else res.destroy();
  }
});
server.on('upgrade', (req, socket) => socket.end('HTTP/1.1 501 Not Implemented\r\nConnection: close\r\n\r\n'));
server.requestTimeout = 300000;
server.headersTimeout = 60000;
server.listen(port, bindHost);
