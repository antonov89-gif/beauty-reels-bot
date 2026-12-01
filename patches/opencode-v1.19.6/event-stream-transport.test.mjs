import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { once } from 'node:events'
import { createEventStreamRecovery } from './event-stream-recovery.ts'

// Real loopback HTTP transport, synthetic SSE and state. Not the OpenCode UI.
async function fixture(t, { partial = false, healthy = false } = {}) {
  const counts = { streams: 0, snapshots: 0, writes: 0 }
  let revision = 0
  const server = createServer((req, res) => {
    if (req.method !== 'GET') { counts.writes++; res.writeHead(405).end(); return }
    if (req.url === '/snapshot') {
      counts.snapshots++
      res.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify({ revision }))
      return
    }
    if (req.url !== '/event') { res.writeHead(404).end(); return }
    counts.streams++
    res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' })
    res.write('data: {"type":"server.connected"}\n\n')
    if (counts.streams === 1 && !healthy) {
      revision = 1 // simulate a server-side change missed by the silent client
      if (partial) res.write('data: {"type":"server.heartbeat"}') // incomplete event
      return // intentionally never completes the stream
    }
    let pulses = 0
    const timer = setInterval(() => {
      res.write('data: {"type":"server.heartbeat"}\n\n')
      if (++pulses === 5) res.end()
    }, 30)
    res.on('close', () => clearInterval(timer))
  })
  server.listen(0, '127.0.0.1'); await once(server, 'listening')
  t.after(async () => { server.closeAllConnections(); await new Promise(resolve => server.close(resolve)) })
  return { counts, base: `http://127.0.0.1:${server.address().port}` }
}
async function observe(base, { maxAttempts = 2, stallMs = 250 } = {}) {
  let revision, heartbeats = 0, aborted = 0, ended = false
  for (let i = 0; i < maxAttempts; i++) {
    const controller = new AbortController()
    const recovery = createEventStreamRecovery(() => controller.abort(), stallMs)
    const decoder = new TextDecoder()
    let buffer = ''
    recovery.refresh()
    try {
      const response = await fetch(base + '/event', { signal: controller.signal })
      assert.equal(response.status, 200)
      for await (const bytes of response.body) {
        buffer += decoder.decode(bytes, { stream: true })
        let boundary
        while ((boundary = buffer.indexOf('\n\n')) >= 0) {
          const frame = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2)
          const event = JSON.parse(frame.slice('data: '.length))
          recovery.refresh()
          if (event.type === 'server.connected') {
            // Exercise an explicit read-only resync in the fixture; not upstream app logic.
            revision = (await (await fetch(base + '/snapshot', { signal: controller.signal })).json()).revision
          } else if (event.type === 'server.heartbeat') heartbeats++
        }
      }
      ended = true
      break
    } catch (error) {
      if (!controller.signal.aborted) throw error
      aborted++
    } finally { recovery.dispose() }
  }
  return { revision, heartbeats, aborted, ended }
}
test('silent HTTP stream aborts and reconnect catches missed state', { timeout: 5000 }, async t => {
  const f = await fixture(t)
  const r = await observe(f.base)
  assert.deepEqual(r, { revision: 1, heartbeats: 5, aborted: 1, ended: true })
  assert.deepEqual(f.counts, { streams: 2, snapshots: 2, writes: 0 })
})
test('incomplete SSE frame does not count as a heartbeat', { timeout: 5000 }, async t => {
  const f = await fixture(t, { partial: true })
  const r = await observe(f.base)
  assert.equal(r.aborted, 1); assert.equal(r.heartbeats, 5); assert.equal(f.counts.writes, 0)
})
test('regular real HTTP heartbeat does not cause false reconnect', { timeout: 5000 }, async t => {
  const f = await fixture(t, { healthy: true })
  const r = await observe(f.base)
  assert.equal(r.aborted, 0); assert.equal(r.heartbeats, 5); assert.equal(f.counts.streams, 1)
})
