# FAILED_APPROACHES — do not repeat

- Full `git fetch` of king branch in Arena (timeout) → use `gh api` trees/contents.
- Copying all king media binaries into arena branch (size cap) → reference by path.
- Installing heavy deps (ffmpeg, torch, three.js stack) in Arena sandbox → stdlib + docs.
- Assuming all platforms support hooks/MCP/plugins equally → check CAPABILITY_MATRIX.json.
- Auto-running paid generation without owner yes → hard gate in AGENTS.md.
