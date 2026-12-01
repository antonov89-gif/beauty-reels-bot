import test from 'node:test'
import assert from 'node:assert/strict'
import { createEventStreamRecovery } from './event-stream-recovery.ts'

function fixture(t) {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const controller = new AbortController()
  let calls = 0
  const recovery = createEventStreamRecovery(() => { calls++; controller.abort() }, 35_000)
  return { recovery, controller, calls: () => calls, tick: n => t.mock.timers.tick(n) }
}
test('silent stream aborts at 35 seconds', t => {
  const x = fixture(t); x.recovery.refresh(); x.tick(34_999)
  assert.equal(x.controller.signal.aborted, false); x.tick(1)
  assert.equal(x.controller.signal.aborted, true); assert.equal(x.calls(), 1)
})
test('10-second heartbeats keep stream alive', t => {
  const x = fixture(t); x.recovery.refresh()
  for (let i = 0; i < 12; i++) { x.tick(10_000); x.recovery.refresh() }
  assert.equal(x.calls(), 0); x.recovery.dispose()
})
test('foreground recovery cancels only current attempt', t => {
  const x = fixture(t); x.recovery.refresh(); x.recovery.reconnect()
  assert.equal(x.calls(), 1); assert.equal(x.controller.signal.aborted, true)
  x.recovery.reconnect(); x.recovery.refresh(); x.tick(70_000); assert.equal(x.calls(), 1)
})
test('cleanup cancels watchdog', t => {
  const x = fixture(t); x.recovery.refresh(); x.recovery.dispose(); x.tick(70_000)
  assert.equal(x.calls(), 0)
})
test('old timer cannot abort new stream', t => {
  const x = fixture(t); x.recovery.refresh(); x.tick(20_000); x.recovery.dispose()
  let calls = 0; const next = createEventStreamRecovery(() => calls++, 35_000)
  next.refresh(); x.tick(15_000); assert.equal(x.calls(), 0); assert.equal(calls, 0)
  x.tick(20_000); assert.equal(calls, 1)
})
test('no timer before activation', t => {
  const x = fixture(t); x.tick(70_000); assert.equal(x.calls(), 0)
})
