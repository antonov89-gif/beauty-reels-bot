# Codespace read-only diagnosis — 2026-11-30

Scope: existing `special-halibut-777qqxv64w662xqgv`, authorized by the user through the existing Actions secret. User confirmed $0 budgets and free Codespaces quota; the integration cannot independently read billing. No Codespace or repository was created, no port visibility changed, no inference or Gemini request sent. Run: https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/46471251218 .

## Observed through SSH, not a browser

- Port 4096 was `PRESENT private` before each SSH diagnostic.
- Installed OpenCode and `/global/health` both report `1.19.6`. Root returned HTTP 200, `text/html`, no Content-Disposition; its local JS asset returned 200 `text/javascript`, no Content-Disposition, and contains a `prompt_async` reference. This is not a Safari or forwarded-host test and does not prove matching frontend build versions.
- `/session` returned JSON 200, with 100 returned entries; a returned session's GET returned JSON 200 with no Content-Disposition. This is not a completeness or integrity audit. `/doc` documents POST `prompt_async`. A deliberately malformed JSON POST to an existing session returned 500, not 404; it was not a valid prompt and did not test inference. No real prompt was submitted. A browser/proxy/session-specific 404 remains undiagnosed.
- The running `opencode serve` process has HOME as its working directory; its configured factory directory `/workspaces/youtube-content-factory` does not exist. An existing session points to `/workspaces/codespaces-blank`, which exists and is a Git repository. This session directory has no root `AGENTS.md` or `memory` directory; that does not prove the factory or its data is absent elsewhere. Do not overwrite or recreate the factory without identifying the correct location and verifying backups.
- Port 3001 refused connections. FreeLLMAPI is not verified; `/workspaces/codespaces-blank/vendor/freellmapi` is absent. No conclusion about other install paths or preserved state.
- `GEMINI_API_KEY` was not present in the diagnostic SSH environment. This does not prove the secret is absent in all Codespace processes. Do not send it through Actions. Free billing/tier of Gemini is not independently confirmed.

## Safety change and remaining work

The branch version of `opencode-codespace.yml` incorporates the current main workflow's private-only forwarding and adds an SSH `diagnose` action. It never starts an unavailable Codespace and refuses SSH if port 4096 is not private or absent. The diagnostic emits metadata only; Actions job success means the probe ran, not that all services work. It tests HTML/JS locally, not through the GitHub proxy or iPhone Safari.

The branch guardian refuses a restart when the configured project directory is missing rather than silently starting in HOME. It checks this before stopping the running server. **This guard has not been deployed or tested in the Codespace**, and intentionally blocks restart until the correct factory path is identified. The existing guardian and startup remain unchanged on the Codespace. Syntax check only is not a restart test.

Still needed: locate the real factory and preserve its data; inspect forwarded browser requests and exact session/directory context without leaking data; establish actual frontend compatibility and cause of the 404; safely fix and test the frontend; inspect existing FreeLLMAPI installation/config and billing-safe model enforcement; confirm eligible provider free tier and credentials before live model/tool tests; verify durable autostart and recovery with a controlled restart; validate private forwarded link in Safari. A health response, a documented route and malformed-request 500 are not an end-to-end pass. Current branch changes do not alter main until separately integrated.
