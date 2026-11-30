# V9.7 Professional Studio — partial implementation and Codex handoff

Status: PARTIAL, not professional-ready. This handoff records real work and unresolved requirements; no paid inference, Kimi, GPU, publishing or reinstallation. The user reports V9.6 transferred to `youtube-content-factory` branch `unified-content-factory-v95-overlay-review`, commit `9156d08525428ac7d28309cbc8eef1295ec2a07a`. GitHub API returned 403 here; the target and reported transfer were not independently verified.

## Implemented in the existing pipeline

- Expanded existing Three.js scene controls for approved primitives: bounded PBR metalness and roughness, rotation speed, orbit camera speed, directional key-light intensity and a deterministic bounded particle field. Existing Bokeh depth-of-field remains fixed; this is not a GLTF/GLB importer or a general scene graph. Cuts remain hard; motion blur and transitions are NOT implemented. No arbitrary agent code executes. Unsupported keys inside `visual` fail closed. Agent title, captions and primitive geometry are conceptual, not a semantic visualization.
- `production.py --reference-style` optionally consumes the existing V9.4 `analyze` output of original pinned simcraft/Reverse Engineer Video and the derived reference plan, checking both recorded hashes and the source reference hash. One agent scene per reference shot is required. Relative measured shot lengths drive scene pacing, average RGB drives primitive color, and a static/pan/track/dolly camera label selects a simple orbit-speed mapping; unknown labels preserve the agent setting. This does NOT recreate motion trajectories, composition, subject, lighting, transitions or semantic style. These estimates are approximations, not a similarity guarantee.
- `production.py --quality` creates `quality.json` and registers its hash in the V9.4 state. It samples first and last frames per scene for pixel differences and average color, checks voice RMS and counts timestamped SRT cues. Warnings are diagnostic, NOT professional visual, audio, semantic or reference verification. Frame-change measurements can reflect titles/camera/light, not just object motion. The report identifies scene ranges but does not perform targeted repair. The existing frame ledger verifies every frame before this adapter's QC; technical output remains PARTIAL.
- The earlier V9.5 overlay is unchanged. Modified V9.6 scene generation changes the frame fingerprint and compiled shot JSON, so existing jobs may reject reuse: keep their original version/checkpoint; run new jobs rather than overwrite. Chromium remains network-isolated but its OS sandbox is disabled and filesystem isolation is absent; only trusted local renderer dependencies may run. `--quality` uses Pillow; do not infer a clean-machine recovery from local tests.

## Actual tests and retained evidence

Two distinct English plans were supplied as JSON, with no source-code changes between themes. Both used local Kokoro, Whisper, Three.js/SwiftShader and FFmpeg on CPU; each file decoded with video/audio/subtitle streams. **180×320, 8 fps: deliberately low-resolution technical tests, not professional videos.** No human audiovisual, factual or semantic quality review was completed.

| topic | rendered frames | MP4 SHA-256 | integrity |
|---|---:|---|---|
| ocean currents | 54 | `69680b7a8855656053fb30e0e38344dc41e1c4466c55d38fbe13d3a6fa65c2de` | PASS |
| plant roots | 49 | `5c0b1b7507ddaaf7193c09f1df6fa1e197a9946fecfa37310064f5f3dc207793` | PASS |

Each ran optional technical QC and a subsequent invocation reused all frames, MP4 and QC. QC reports and input plans are saved under `v97_evidence/`. Test MP4s and checkpoints are temporary (`/tmp/v97-ocean`, `/tmp/v97-botany`), not committed and not portable evidence by themselves.

A third technical run copied the existing real V9.4 reference-analysis job, accepted a new six-scene agent plan and enabled `--reference-style`: 54 frames; MP4 SHA-256 `aaa4bac4b783577f7db642f9fcc83ee50e45b9b0175b76f28cdbef81488fd047`; status integrity PASS; repeat reused frames and QC. The original analysis had already been produced from our own earlier preview; this run reused that analysis rather than running a new external reference analysis. QC does not prove visual similarity. Earlier independent original-tool evidence is in V9.5/V9.6 reports.

Automated tests: V9.4 10/10 (including bounds and reference mapping), V9.2 4/4, V9.3 4/4. `node --check` and `git diff --check` passed. No full professional or clean-machine test was performed.

## Exact transfer files relative to V9.6 commit `66e9bf7557b1719a8464e1704d781cef082f63f4`

Runtime changes, review as a three-way patch against the recipient's already-transferred V9.6, backing up existing files first:

1. `updates/v9_2_engine/scene.mjs` — modified.
2. `updates/v9_4_integration/production.py` — modified.
3. `updates/v9_4_integration/quality.py` — new.

Tests and handoff, additive if absent:

4. `updates/v9_4_integration/tests/test_production.py` — modified.
5. `updates/v9_4_integration/V97_HANDOFF.md` — new.
6. `updates/v9_4_integration/v97_evidence/ocean-plan.json` — new.
7. `updates/v9_4_integration/v97_evidence/botany-plan.json` — new.
8. `updates/v9_4_integration/v97_evidence/reference-plan-input.json` — new.
9. `updates/v9_4_integration/v97_evidence/ocean-quality.json` — new.
10. `updates/v9_4_integration/v97_evidence/botany-quality.json` — new.
11. `updates/v9_4_integration/v97_evidence/reference-quality.json` — new.
12. `updates/v9_4_integration/V97_SHA256SUMS` — new; hashes the other 11 paths.

For Codex: verify the actual destination branch/HEAD and V9.6 file versions, inspect the exact diff from the V9.6 base to this handoff's commit, preserve all destination changes, existing jobs and memory, and perform a reviewed three-way application. Stop on conflicts. Check `V97_SHA256SUMS` only after adapting paths/content; if adapted, record new hashes rather than claiming byte-for-byte identity. Run tests and isolated local validation with the destination's actual dependencies. Do not copy local absolute paths, credentials, model weights, media, cache or node_modules. Do not overwrite the V9.5 manifest or presume this partial handoff is a complete production package.

## Still blocked or not implemented

GLTF/GLB assets and security controls, richer scene graph, editable DOF, real motion blur, scene transitions, and professional composition/animation remain open. Original HyperFrames, Remotion and OpenMontage remain independent probes/reference-cut only, not integrated into this production path. Graphify, Spec Kit and original Code Mode are not wired into production; the prior graph is stale. Automatic semantic, reference, editorial and full audio/visual QC and safe targeted scene repair remain open. RTK original release download remained blocked and cargo/rustc absent. FreeLLMAPI was unavailable locally and free-model inference plus a complete OpenCode agent loop remain unverified; no provider call was made. Real Arena ↔ ChatGPT Codex memory/resume and full clean-environment stack recovery are not verified; V9.5 copy-to-separate-local-process is not cross-agent verification. Next work must address those items without weakening sandboxing or billing safeguards.
