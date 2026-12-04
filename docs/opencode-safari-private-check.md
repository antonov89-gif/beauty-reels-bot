# Safe owner check on iPhone Safari — current installation only

The new provider-alias candidate is **not installed**. This check exercises the
existing signed package 46990012307. A future candidate needs a separate owner
installation approval before it can be tested on the phone.

No port, password, privacy/security setting or financial limit should change.
Do not use the expired 4097 public-gateway window. Use the existing private URL:

https://special-halibut-777qqxv64w662xqgv-4096.app.github.dev/

1. Check the existing Codespace's state in GitHub. If it is naturally stopped,
   record **pending normal host startup**; this build-only procedure does not
   start, stop or keep the Codespace alive.
2. In Safari open the exact HTTPS address above. Complete GitHub authentication
   and the existing OpenCode Basic authentication if requested. Never send a
   password, login code, cookie or authorization header to this chat or Actions.
   Do not reset credentials or make 4096/4097 public if access fails.
3. Verify that the OpenCode interface and session list load. Open an existing
   session read-only; preferably the retained diagnostic session titled
   `OpenCode native stability verification 47228210240`. Do not send a model
   prompt, rerun an old tool or change its history. The UI may show a paginated
   subset; that is not a session-deletion test.
4. Switch from Wi-Fi to mobile data, then return to the same page. Verify the
   list/history remains readable after reconnection. This is a browser/transport
   observation, not proof of model generation or a newly installed candidate.
5. Background Safari for about a minute and return. If a normal idle shutdown
   occurs, report the host state separately; do not alter Codespaces timeouts or
   add keepalive. Do not refresh/replay a request with unknown acceptance state.
6. Report only: **UI opened / session opened / reconnection worked**, or the
   visible HTTP/error classification and time. No screenshot is required.

Optional terminal check, only on the retained diagnostic context and with no
active work: open a new owned terminal, execute a single `printf` with a unique
marker, reconnect, confirm the same output and terminal rather than replaying the
command, then close only that test terminal. Never close another terminal or
press a button that repeats a model request. This is optional; it is not required
for the initial read-only Safari access check.

## Failure classification

* GitHub sign-in/access page: verify the existing owner's GitHub session. Do not
  bypass the private tunnel or request wider repository permissions.
* 401 with OpenCode login prompt: the existing application authentication still
  applies. No password reset is part of this test.
* 404/503 or a disconnected tunnel: compare host state and time with existing
  read-only server evidence before attributing the problem to OpenCode.
* UI loads but reconnect fails: record whether history still opens. Do not rerun
  an accepted tool call or clear sessions/site data as a first response.

Server-side health, simulated WebSocket clients, a desktop WebKit test and this
checklist are not an actual owner iPhone Safari result. Leave the device result
**unverified** until the owner reports it.
