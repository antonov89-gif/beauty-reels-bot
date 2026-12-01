# Four skill smoke tasks (offline-safe)

Run from the repository root. No skill installation, paid API, login, browser, or Codespace is required for these tasks.

| Skill | Task prompt | Offline evidence / expected result | Not covered by offline test |
|---|---|---|---|
| Find Skills | “Find a skill for Blender animation.” | Router selects `find-skills`; pinned upstream CLI `skills@1.9.1` was unpacked under `/tmp` and its `--help`/`find --help` paths passed with `DO_NOT_TRACK=1`; no skill was installed. | Live search calls `skills.sh/api/search`, which is outside this sandbox's allowed egress hosts; no real search result was claimed. Never use unpinned `npx`.
| Ponytail | “Reduce this function to the smallest correct change; preserve its callers and add a regression test.” | Router selects `ponytail`; implementation is constrained to a minimal diff and regression test. The current repair also passes the local test suite. | Native model-driven skill invocation and any disposable repository exercise are not asserted by static routing tests.
| Unslop | “Improve the visual hierarchy of a disposable local HTML fixture without changing its behavior.” | Router selects `unslop`; canonical skill and CC BY 4.0 attribution are present; referenced local docs/assets resolve; its `.mjs` scripts pass `node --check`. | No browser rendering/screenshot comparison: Playwright/Chromium isolation has not been reviewed, so scripts are not run.
| Agent Reach | “Read the title and body of a public GitHub README, return its source URL, and do not modify anything.” | Pinned upstream commit was installed into a temporary `/tmp` venv; `agent-reach channels` and anonymous `agent-reach read https://github.com/Panniantong/Agent-Reach` both passed. Temp `HOME`, no GitHub token env, no `setup`, browser, or login; README title/URL/body were checked. | Only anonymous public GitHub read is verified; other channels, MCP, authenticated features and platform limits are not.

## Checks

- `python3 scripts/studio/verify_added_skills.py` — local registry, route, adapter, Graphify-edge, license-file and local-link checks; Node syntax checks.
- `python3 -m unittest discover -s tests -v` — risk-policy, fail-closed model planning and three-way merge tests. Synthetic fixtures only.

Passing these checks proves the local files and offline logic—not native agent discovery, external services, or production deployment.
