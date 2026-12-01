import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { once } from 'node:events'
import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import { createEventStreamRecovery } from './event-stream-recovery.ts'

// Require an exact, independently supplied upstream SDK blob; no substitute implementation.
const source = process.env.OPENCODE_SSE_SDK
if (!source) throw new Error('Set OPENCODE_SSE_SDK to the pinned upstream serverSentEvents.gen.ts')
const bytes = await readFile(source)
assert.equal(createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex'), '056a812593223d1fed57b7b0bbaac58f4ab37c23')
const { createSseClient } = await import(pathToFileURL(resolve(source)).href)

async function fixture(t, mode) {
  const counts = { requests: 0, writes: 0 }
  const server = createServer((req, res) => {
    if (req.method !== 'GET') { counts.writes++; res.writeHead(405).end(); return }
    counts.requests++
    if (mode === 'headers' && counts.requests === 1) return
    res.writeHead(200, {'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache'})
    res.write('data: {"type":"server.connected"}\n\n')
    if (mode !== 'healthy' && counts.requests === 1) {
      if (mode === 'partial') res.write('data: {"type":"server.heartbeat"}')
      return
    }
    let n = 0
    const timer = setInterval(() => {
      res.write('data: {"type":"server.heartbeat"}\n\n')
      if (++n === 4) res.end()
    }, 30)
    res.on('close', () => clearInterval(timer))
  })
  server.listen(0,'127.0.0.1'); await once(server,'listening')
  t.after(async () => { server.closeAllConnections(); await new Promise(r => server.close(r)) })
  return { counts, url: `http://127.0.0.1:${server.address().port}/event` }
}
async function observe(url, attempts = 2) {
  const result = { cancelled: 0, connected: 0, heartbeat: 0 }
  for (let i = 0; i < attempts; i++) {
    const controller = new AbortController()
    const recovery = createEventStreamRecovery(() => controller.abort(), 250)
    recovery.refresh()
    try {
      const { stream } = createSseClient({ url, method: 'GET', signal: controller.signal, sseDefaultRetryDelay: 10 })
      for await (const event of stream) {
        if (controller.signal.aborted) break
        recovery.refresh()
        if (event.type === 'server.connected') result.connected++
        if (event.type === 'server.heartbeat') result.heartbeat++
      }
      if (!controller.signal.aborted) break
    } finally { recovery.dispose() }
    result.cancelled++
  }
  return result
}
for (const mode of ['silent','partial','headers','healthy']) {
  test(`original SDK: ${mode}`, { timeout: 5000 }, async t => {
    const f = await fixture(t, mode)
    const result = await observe(f.url)
    assert.equal(result.cancelled, mode === 'healthy' ? 0 : 1)
    assert.equal(result.connected, mode === 'healthy' || mode === 'headers' ? 1 : 2)
    assert.equal(result.heartbeat, 4)
    assert.equal(f.counts.requests, mode === 'healthy' ? 1 : 2)
    assert.equal(f.counts.writes, 0)
  })
}
