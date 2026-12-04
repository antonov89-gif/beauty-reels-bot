import assert from 'node:assert/strict'
import { Cause, Deferred, Effect, Exit, ScopedCache } from 'effect'
import { HttpEffect, HttpServerResponse } from 'effect/unstable/http'

for (const repaired of [false, true]) {
  await Effect.runPromise(Effect.scoped(Effect.gen(function* () {
    const started = yield* Deferred.make()
    let lookups = 0
    const cache = yield* ScopedCache.makeWith({
      capacity: Infinity,
      lookup: () => Effect.gen(function* () {
        if (++lookups === 1) {
          yield* Deferred.succeed(started, undefined)
          yield* Effect.never
        }
        return 'catalog'
      }),
      ...(repaired ? { timeToLive: exit => Exit.isFailure(exit) && Cause.hasInterruptsOnly(exit.cause)
        ? 0 : Infinity } : {}),
    })
    const handler = HttpEffect.toWebHandler(ScopedCache.get(cache, 'project').pipe(Effect.interruptible, Effect.map(HttpServerResponse.text)))
    const signal = new AbortController()
    const url = 'http://127.0.0.1/command?directory=/home/codespace/youtube-factory'
    const first = handler(new Request(url, { signal: signal.signal }))
    yield* Deferred.await(started)
    signal.abort()
    const cancelled = yield* Effect.promise(() => first)
    assert.equal(cancelled.status, 499)
    const second = yield* Effect.promise(() => handler(new Request(url)))
    const third = yield* Effect.promise(() => handler(new Request(url)))
    const expected = repaired ? 200 : 499
    assert.equal(second.status, expected)
    assert.equal(third.status, expected)
    assert.equal(lookups, repaired ? 2 : 1)
    console.log(repaired ? 'patched' : 'stock', cancelled.status, second.status, third.status, 'lookups', lookups)
  })))
}
