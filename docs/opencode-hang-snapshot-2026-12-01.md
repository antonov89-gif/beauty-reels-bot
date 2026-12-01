# OpenCode hang snapshot update — 2026-12-01

Verified Actions runs 46545619484 (Available) and 46545705391 (local API/SSE PASS, no model call). They describe a healthy point in time, not a reproduced hang.

The existing opencode-recovery-diagnostic action now observes server-reported version (if present), selected directory status counts before/after, open DB/WAL file metadata (not SQL or lock wait), 40-second local SSE window and an eight-second fresh connection, heartbeat/tool/retry event counts, and additional SQLite/MCP log-pattern counts. No test session is created. All output is bounded/sanitized metadata; neither real Safari nor provider inference is exercised. A timeout at the end of the observation window does not by itself imply a failure. HTTP 200 alone is not proof of heartbeat or UI recovery. SSE comment count is only a heartbeat candidate count. No process termination, authorization change, provider call or Codespace start is introduced.

Run the existing workflow only against an already Available Codespace on this branch. Use action opencode-recovery-diagnostic. If the Codespace is stopped or port privacy cannot be verified, existing guards remain in force. The billing action now queries the current UTC month; successful API access or returned usage still does not prove a hard cap.

Local regression: 6 tests passed using a fixture loopback server and fake proc metadata; Git blob verification required. Full workflow and production behavior not yet tested.
