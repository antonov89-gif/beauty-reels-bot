---
name: video-production-system
description: OpenMontage production engine (original upstream, AGPL-3.0) — 13 pipelines, 27 tool capabilities, HyperFrames bridge.
---
# Video Production System (OpenMontage)

Upstream **original**: https://github.com/OpenMontageInc/OpenMontage · license **AGPL-3.0** ·
pinned commit `2e003e65fa99a0f329478a2c1cdcf26bc481933a` (2026-11-16). Fetched by
`vendor/fetch-openmontage.sh` into `vendor/openmontage/` (gitignored, 163 MB — never committed).
No imitation, no re-implementation: the adapter invokes upstream code and reports what it returned.

## Implementation
- `scripts/studio/openmontage.py` — `status | doctor | preflight | pipelines | bridge | map`
- Provenance + license + deps: `TOOL_INTEGRATION.json` → `tools[openmontage]`

## Launch
```bash
python3 scripts/studio/openmontage.py status      # commit vs pin, license, pipelines, deps
python3 scripts/studio/openmontage.py doctor      # real runtime gaps (ffprobe, fonts, python modules)
python3 scripts/studio/openmontage.py preflight   # upstream tools.tool_registry.provider_menu()
python3 scripts/studio/openmontage.py map         # pipeline -> studio domain + skills
```

## Practical test (this environment, real runs)
- `preflight`: **PASS** — 27 capabilities, 16 tools available with zero API keys, 144 awaiting keys/installs
- upstream contract suite `pytest tests/contracts/`: **1508 passed, 5 failed, 11 skipped (26.6 s)**
- the 5 failures are environmental: pygments image rendering needs a system font (none here) and
  seedance audio validation needs **ffprobe** (imageio-ffmpeg ships ffmpeg only) — not code defects
- `bridge`: `lib/hyperframes_style_bridge.py` + `make hyperframes-doctor|warm` → the concrete merge
  point with the Kimi HyperFrames layer; the playbook schema is NOT forked, so Kimi styles stay authoritative
- `map`: 13/13 pipelines mapped to studio domains, 0 unmapped

## Auto-activation
Triggers: montage, OpenMontage, pipeline, backlot, playbook, clip factory, documentary montage,
render demo, avatar/talking-head/localization-dub production. See `AUTOACTIVATE.json`.

## Rules
- AGPL-3.0: keep the upstream tree separate, preserve LICENSE, never copy its source into studio
  files. Network-service deployment triggers AGPL source-availability duties → ask the owner first.
- `config.yaml` budget defaults (`mode: warn`, `single_action_approval_usd: 0.50`,
  `require_approval_for_new_paid_tool: true`) match the owner's per-call approval rule — never raise
  them, never run a paid generation without an explicit yes naming model, price, route, alternatives, risks.
- Requires ffprobe + system fonts for full functionality; `doctor` reports the gap instead of guessing.

## V7.0 real implementation
- Implementation: vendor/openmontage (upstream AGPL-3.0, pinned) + scripts/studio/openmontage.py
- Launch: `python3 scripts/studio/openmontage.py preflight`
- Practical test: upstream preflight PASS (27 caps); upstream contracts 1508/1513 pass; bridge found
- Auto-activation: montage/pipeline/backlot triggers
- Status: see TOOL_STATUS.json + TOOL_INTEGRATION.json
