# OpenCode v1.19.6 SSE recovery candidate — NOT DEPLOYED

Upstream: https://github.com/anomalyco/opencode/tree/f4e363c8295fa90a03dddc451882fffe8fbce357 (MIT; upstream license included).
Exact original file: packages/app/src/context/server-sdk.tsx; Git blob 7dd2a6e59edff7f70e521eee2055db3ce5f3b9b4.

Live evidence: Actions run 46546751781 reported OpenCode 1.19.6, HTTP 200, four events including three heartbeats during 40 seconds, a successful local reconnect, no model inference. This is a healthy idle sample, not reproduction of the iPhone hang.

Source review: server-sdk.tsx has a retry loop on stream completion/error, but no per-attempt inactivity timer or foreground visibilitychange/online handler in this file. Its existing pageshow helper only starts after BFCache restoration. Both legacy global and current event server handlers emit 10-second heartbeats. The older PR #13973 addressed similar symptoms in an earlier client implementation. A stalled client stream remains a plausible failure mode, not the demonstrated root cause. Other transports or resync layers may affect behavior.

Candidate scope: abort one inactive SSE connection after 35 seconds without events; reset timer on each parsed event; on foreground/network return abort only an existing attempt; preserve existing reconnect loop, cleanup, generation guard, and BFCache behavior. This does not retry model requests, modify server settings, create sessions, or restart the server. It relies on the underlying reader respecting AbortSignal; delayed transport cancellation, resync, real Safari, and full application integration still require testing.

Files are REVIEW ONLY. The helper and its six deterministic Node 22 tests were executed locally (6 pass); the full upstream application was not built or browser-tested. edits.json defines exact old/new text anchors. To review/apply in a disposable original upstream checkout at the pinned commit, verify the original file blob, make a separate copy, apply each anchor once, add the helper at packages/app/src/context/event-stream-recovery.ts, run typechecking and the upstream app tests, then simulate a stalled stream, background/foreground and network changes in real WebKit/iPhone. Never patch the production OpenCode binary or UI assets in place. Do not deploy until end-to-end recovery and absence of duplicate model calls have been verified. No package installs or paid APIs were used.

Run helper regression locally: node --experimental-strip-types --test event-stream-recovery.test.mjs.

## Additional transport verification (2026-12-01)

Actual Node v22.16.0 local test execution: 9/9 passed (six deterministic timer tests, three new real HTTP loopback fixture tests). A silent SSE response was aborted; a new GET connection and explicit fixture snapshot read retrieved changed state; a partial frame did not reset the watchdog; normal heartbeat traffic did not reconnect. Fixture uses 250 ms timeout to accelerate tests, not the production 35 s. No POST requests or model calls. This is not an upstream OpenCode application or WebKit test.

Pinned upstream server-sync.tsx (blob 13a0b74bc6f3a3e1156787e9facc17ba3241d53a) handles global server.connected by refetching bootstrap and queuing active directories, subject to its recent-bootstrap guard. event-reducer.ts also invokes refresh on server.connected. Existing upstream resync is preserved; whether actual session messages catch up after backgrounding still requires a full app test.

Run both suites: node --experimental-strip-types --test *.test.mjs
