# OpenCode hang diagnostic — 2026-11-30

## Summary

**No live Codespace diagnostics were collected.** The authenticated `gh codespace list` returned an empty list. A read-only lookup for the Codespace documented by this repository was denied with HTTP 403 (`Resource not accessible by integration`). Therefore its state cannot be confirmed as running or stopped, and no SSH/session/process/database/SSE observations are available. No server restart, Codespace start, or model/API request was made.

The requested workflow `opencode-recovery-diagnostic` is not present among the repository's registered GitHub Actions workflows. Registered workflows include `opencode-codespace` and `opencode-diagnose`; neither was run. The existing `opencode-codespace` workflow's status mode requires configured secrets and is separate from the requested diagnostic workflow. `opencode-diagnose` is not substituted because its purpose and safety for this request could not be verified, and model diagnostics could make provider requests.

## Requested checks and evidence

| Check | Result |
|---|---|
| Codespace state | **Unknown / blocked.** `gh codespace list` returned `[]`; exact read-only API lookup returned HTTP 403. |
| December free Codespaces allowance | **Not verified.** No usable billing/quota data was returned. GitHub user metadata reported no plan field; that does not establish free allowance or remaining usage. |
| Installed OpenCode version | **Not collected.** No SSH access to a running Codespace. Documentation's version is not evidence of the installed binary. |
| Stuck sessions | **Not collected.** No OpenCode session database or process access. No sessions were altered or deleted. |
| SSE heartbeat / Safari reconnect | **Not observed live.** No reachable server/event stream or client trace. Existing source review notes are not runtime evidence. |
| Kilo / FreeLLMAPI timeouts | **Not collected.** No request issued and no provider logs available. |
| Incomplete MCP calls | **Not collected.** No live process/session state available. |
| SQLite locks | **Not collected.** No database/log access; no database was opened or changed. |
| CPU, RAM, processes | **Not collected.** No SSH access. |
| Private tunnel on port 4096 | **Not confirmed.** Codespace port metadata was not accessible. No visibility or tunnel settings changed. |

## Safety and next step

No OpenCode installation, session, authorization, or Codespace state was changed. No paid API was called. The only attempted remote operations were GitHub read-only listing/metadata requests. To gather the requested runtime evidence, the owner must restore read access to the existing Codespace and make the requested diagnostic workflow available (or confirm a known read-only workflow). Re-run only against a confirmed-running instance; collect redacted logs and resource/session metadata without restarting the server. Check the December quota in GitHub Codespaces billing before any operation that could start or resume a Codespace.
